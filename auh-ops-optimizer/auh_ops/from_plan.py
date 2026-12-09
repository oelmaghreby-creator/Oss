"""Build a scenario straight from a published day plan (``--from-plan``).

``load_plan`` in data.py maps a plan onto a built-in synthetic scenario and refuses any
flight that is not in it. This module instead builds the day from the plan itself, so
the model can run whatever day the plan describes:

- Departures come from the plan's AUH lines: flight, destination, STD, TOBT, tail and
  aircraft type. CANCEL lines are removed (listed, never given a TSAT). Lines that do
  not depart AUH are ignored.
- Hub resources come from the synthetic airport (airport.py): 32 stands, 4 zones,
  10 tugs, one arrival and one departure runway.
- A plan carries no arrivals. Every departure's aircraft lands on a **synthetic inbound**
  scheduled on-block its type's minimum turnaround plus FROM_PLAN_TURN_BUFFER_MIN before
  the TOBT (an assumption in config.py). Where inbounds would reach the arrival runway inside
  each other's wake separation, the earlier ones are brought forward until they fit, so the
  synthetic arrivals never need holding fuel by themselves. The solver still lands it, picks its stand and
  turns it round, so validate() checks runway separation, stand conflicts, turnaround
  times and tug capacity exactly as in the built-in scenarios.
- Types outside the fleet map to a fleet type by airport.map_type (stand size and wake class).
- The plan carries no CTOTs, so no departure has one here.

Minute 0 is 06:00 local (02:00 UTC) on the latest day that still leaves room for the first
synthetic inbound, so every time in reports and the dashboard reads as AUH local time.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from . import config
from .airport import AIRCRAFT, SIZE_RANK, SYNTHETIC, Airport, map_type
from .data import (DAY_START_UTC, PLAN_ACTIONS, Arrival, Departure, PlanError, Scenario,
                   parse_utc, plan_rejected, read_plan_doc)

HUB = "AUH"
_FIELDS = ("flight", "dep", "arr", "std_utc", "tobt_utc", "tail", "aircraft_type", "action")
_TEXT = ("flight", "arr", "tail", "aircraft_type", "action")
_YEARS = (2000, 2100)   # sanity range for plan times


def _origin(earliest: datetime) -> datetime:
    """The latest 02:00 UTC (06:00 local) at or before ``earliest``."""
    day = DAY_START_UTC.replace(year=earliest.year, month=earliest.month, day=earliest.day)
    return day if day <= earliest else day - timedelta(days=1)


def _plan_stands(airport: Airport, visits: list[tuple[int, int, str, str, bool]]) -> dict[str, str]:
    """Planned stand per departure id: first-fit in on-block order. ``visits`` is
    (on-block, stand release, type, dep id, home carrier?). Among the stands that take the type
    and are free (their conflicting stands too): a home-carrier flight tries the airport's
    preferred zones first; then the smallest size code, then the stand free longest. When no
    stand is free, the one freed soonest is planned and the solver resolves it."""
    S = airport.stands
    order = {s: k for k, s in enumerate(S)}
    conflicts = {s: airport.conflicts(s) for s in S}
    release = {s: -10**9 for s in S}
    out: dict[str, str] = {}
    for onb, rel, ac, did, home in sorted(visits):
        fits = [s for s in S if airport.takes(s, ac)]
        free = [s for s in fits if release[s] <= onb and all(release[c] <= onb for c in conflicts[s])]
        pool = free or fits
        if free and home and airport.preferred_zones:
            pool = [s for s in pool if S[s].zone in airport.preferred_zones] or pool
        if free:
            best = min(SIZE_RANK[S[s].size] for s in pool)
            pool = [s for s in pool if SIZE_RANK[S[s].size] == best]
        stand = min(pool, key=lambda s: (release[s], order[s]))
        out[did] = stand
        release[stand] = max(release[stand], rel)
    return out


def build_from_plan(plan: str | Path | dict, airport: Airport = SYNTHETIC) -> Scenario:
    """A scenario whose departures are the plan's AUH departures, on ``airport`` (the synthetic
    layout by default, or the AIP one). Raises PlanError listing every problem, or when the file
    has no AUH departure left to plan."""
    TAXI_IN = airport.taxi_in
    doc, errs, lines = read_plan_doc(plan)
    rows: list[dict] = []
    other = 0
    seen: set[tuple[str, datetime]] = set()
    for k, line in enumerate(lines):
        where = f"flights[{k}]"
        if not isinstance(line, dict):
            errs.append(f"{where}: not an object")
            continue
        if "dep" not in line:
            errs.append(f"{where}: missing dep")
            continue
        if not isinstance(line["dep"], str):
            errs.append(f"{where}: dep must be text")
            continue
        if line["dep"].strip().upper() != HUB:
            other += 1          # another station's departure: not this hub's to plan
            continue
        missing = [f for f in _FIELDS if f not in line]
        if missing:
            errs.append(f"{where}: missing {', '.join(missing)}")
            continue
        bad = [f for f in _TEXT if not isinstance(line[f], str) or not line[f].strip()]
        if bad:
            errs.append(f"{where}: {', '.join(bad)} must be non-empty text")
            continue
        fl, action = line["flight"], line["action"]
        where = f"{where} {fl}"
        if line.get("note") is not None and not isinstance(line["note"], str):
            errs.append(f"{where}: note must be text")
        if action not in PLAN_ACTIONS:
            errs.append(f"{where}: action {action!r} is not one of {', '.join(PLAN_ACTIONS)}")
            continue
        try:
            std, tobt = parse_utc(line["std_utc"]), parse_utc(line["tobt_utc"])
        except ValueError as e:
            errs.append(f"{where}: {e}")
            continue
        if not all(_YEARS[0] <= t.year <= _YEARS[1] for t in (std, tobt)):
            errs.append(f"{where}: std_utc or tobt_utc is outside the years {_YEARS[0]}-{_YEARS[1]}")
            continue
        if (fl, std) in seen:
            errs.append(f"{where}: listed twice")
            continue
        seen.add((fl, std))
        if action == "CANCEL":
            rows.append({"line": line, "std": std, "tobt": tobt, "cancel": True})
            continue
        if tobt < std:
            errs.append(f"{where}: TOBT {line['tobt_utc']} is before STD; a plan may not bring a departure forward")
        if action == "NONE" and tobt != std:
            errs.append(f"{where}: action NONE but TOBT differs from STD")
        if action == "RETIME" and tobt == std:
            errs.append(f"{where}: action RETIME but TOBT equals STD")
        ac, how = map_type(line["aircraft_type"])
        rows.append({"line": line, "std": std, "tobt": tobt, "cancel": False, "ac": ac, "how": how})

    live = [r for r in rows if not r["cancel"]]
    if not errs and not live:
        n_hub = len(rows)
        raise PlanError(
            f"published plan has no {HUB} departures to plan: {len(lines)} flight line(s), "
            + (f"all {n_hub} {HUB} departure(s) cancelled" if n_hub else f"none departing {HUB}"))

    # Synthetic inbound timing, and tails that would have to be in two places at once.
    buf = timedelta(minutes=config.FROM_PLAN_TURN_BUFFER_MIN)
    for r in live:
        t = AIRCRAFT[r["ac"]]
        r["sta"] = r["tobt"] - timedelta(minutes=t.mtt) - buf
    by_tail: dict[str, list[dict]] = {}
    for r in live:
        by_tail.setdefault(r["line"]["tail"], []).append(r)
    for tail, rs in by_tail.items():
        rs.sort(key=lambda r: r["tobt"])
        types = sorted({r["ac"] for r in rs})
        if len(types) > 1:
            errs.append(f"tail {tail}: listed as {' and '.join(types)}; one aircraft has one type")
        for a, b in zip(rs, rs[1:]):
            if b["sta"] - timedelta(minutes=max(TAXI_IN.values())) < a["tobt"] + timedelta(minutes=AIRCRAFT[a["ac"]].push):
                errs.append(f"tail {tail}: operates {a['line']['flight']} (TOBT {a['line']['tobt_utc']}) and "
                            f"{b['line']['flight']} (TOBT {b['line']['tobt_utc']}), too close for it to leave "
                            f"and come back after a {AIRCRAFT[b['ac']].mtt} + {config.FROM_PLAN_TURN_BUFFER_MIN} min turn")
    if errs:
        raise plan_rejected(errs)

    # Minutes are first counted from a provisional reference (the first TOBT), then shifted.
    ref = min(r["tobt"] for r in live)

    def rel(dt: datetime) -> int:
        return int((dt - ref).total_seconds() // 60)

    live.sort(key=lambda r: (r["tobt"], r["line"]["flight"]))
    for k, r in enumerate(live):
        r["id"] = f"D{k + 1:02d}"
    stands = _plan_stands(airport, [
        (rel(r["sta"]), rel(r["tobt"]) + AIRCRAFT[r["ac"]].push + config.STAND_BUFFER_MIN, r["ac"], r["id"],
         r["line"]["flight"].upper().startswith(config.HOME_CARRIER_PREFIXES)) for r in live])
    # ETAs on the arrival runway: where two inbounds would need it within their wake separation,
    # the earlier one is brought forward (latest first), so the synthetic arrivals alone never
    # need holding fuel and cannot force a diversion that would cancel a planned departure.
    for r in live:
        r["zone"] = airport.stands[stands[r["id"]]].zone
        r["eta"] = rel(r["sta"]) - TAXI_IN[r["zone"]]
    nxt = None
    for r in sorted(live, key=lambda r: (r["eta"], r["id"]), reverse=True):
        if nxt is not None:
            r["eta"] = min(r["eta"], nxt - AIRCRAFT[r["ac"]].sep)
        nxt = r["eta"]
    first = min([r["eta"] for r in live] + [rel(r["std"]) for r in rows])
    last = max(rel(r["tobt"]) for r in rows)
    if last - first > 60 * config.FROM_PLAN_MAX_SPAN_H:
        raise plan_rejected([f"plan spans {(last - first) / 60:.0f} h from the first inbound to the last "
                             f"TOBT; at most {config.FROM_PLAN_MAX_SPAN_H} h is supported"])
    origin = _origin(ref + timedelta(minutes=first))
    shift = -rel(origin)

    def minute(dt: datetime) -> int:
        return rel(dt) + shift

    deps: dict[str, Departure] = {}
    arrs: dict[str, Arrival] = {}
    for k, r in enumerate(live):
        line, ac, stand, zone = r["line"], r["ac"], stands[r["id"]], r["zone"]
        eta = r["eta"] + shift
        aid = f"A{k + 1:02d}"
        arrs[aid] = Arrival(aid, f"{line['flight']}-IN", ac, "SYN", eta + TAXI_IN[zone], eta=eta,
                            max_hold=config.FROM_PLAN_INBOUND_HOLD_MIN, planned_stand=stand,
                            rotation=r["id"], tail=line["tail"])
        tobt = minute(r["tobt"])
        deps[r["id"]] = Departure(r["id"], line["flight"], ac, line["arr"], minute(r["std"]), zone,
                                  inbound=aid, tail=line["tail"], tobt=tobt)

    counts = {a: 0 for a in PLAN_ACTIONS}
    actions: list[dict] = []
    cancelled = sorted((r for r in rows if r["cancel"]), key=lambda r: (r["std"], r["line"]["flight"]))
    for k, r in enumerate(cancelled):
        line = r["line"]
        counts["CANCEL"] += 1
        actions.append({"flight": line["flight"], "dest": line["arr"], "action": "CANCEL", "std": minute(r["std"]),
                        "note": line.get("note") or "", "old_tail": line["tail"],
                        "old_ac": map_type(line["aircraft_type"])[0], "zone": "", "id": f"X{k + 1:02d}"})
    for r in live:
        line, d = r["line"], deps[r["id"]]
        counts[line["action"]] += 1
        if line["action"] != "NONE":
            actions.append({"flight": d.flight, "dest": d.dest, "action": line["action"], "std": d.std,
                            "note": line.get("note") or "", "old_tail": d.tail, "old_ac": d.ac,
                            "zone": d.planned_zone, "id": d.id, "tobt": d.tobt, "tail": d.tail, "ac": d.ac})

    mapped = sorted({(r["line"]["aircraft_type"], r["ac"], r["how"]) for r in rows if not r["cancel"]
                     and r["how"] != "fleet"})
    events = [
        f"Built from the published {doc['source']} plan ({doc['generated_at']}): {len(live)} {HUB} departures"
        + (f", {counts['CANCEL']} cancelled (removed)" if counts["CANCEL"] else "")
        + (f"; {other} line(s) for other stations ignored" if other else "") + ".",
        "Plan actions: " + (", ".join(f"{n} {a}" for a, n in counts.items() if n) or "none") + ".",
        f"Arrivals are synthetic: each aircraft lands on a made-up inbound (flight -IN, origin SYN) due on-block "
        f"its minimum turnaround + {config.FROM_PLAN_TURN_BUFFER_MIN} min before its TOBT, with "
        f"{config.FROM_PLAN_INBOUND_HOLD_MIN} min holding fuel (assumptions in config.py).",
        ("Stands, tugs, runways and the airport layout are the synthetic AUH model." if airport is SYNTHETIC else
         f"Stands are the real AUH layout ({len(airport.stands)} stands, {airport.source}); zones, tugs, taxi times "
         f"and runways are synthetic assumptions (config.py). Home-carrier flights "
         f"({'/'.join(config.HOME_CARRIER_PREFIXES)}) are planned on Terminal A first.")
        + " The plan carries no CTOTs.",
    ]
    for raw, ac, how in mapped:
        rule = "alias table" if how == "alias" else "fallback for unknown types"
        events.append(f"Aircraft type {raw} is not in the fleet: modelled as {ac} "
                      f"(stand {AIRCRAFT[ac].size}, {rule} in airport.py).")

    last_tobt = max(d.tobt for d in deps.values())
    horizon = -(-(last_tobt + 30) // 30) * 30
    return Scenario(
        "from_plan" if airport is SYNTHETIC else f"from_plan_{airport.name}", arrs, deps, parked=[], events=events, horizon=horizon, horizon_ext=horizon + 240,
        plan={"source": doc["source"], "generated_at": doc["generated_at"], "counts": counts,
              "ignored_other_stations": other, "types_mapped": [{"type": raw, "as": ac, "rule": how}
                                                                for raw, ac, how in mapped]},
        plan_actions=actions, origin_utc=origin, airport=airport,
        data_note=("Departures (flight, route, STD, TOBT, tail, type) come from the published plan file. "
                   + ("Inbound flights, stands, tugs, runways and the airport layout are synthetic."
                      if airport is SYNTHETIC else
                      "Stand ids, size codes, length limits and MARS/alternative-stand rules are the real AUH "
                      f"layout from the public {airport.source}. Inbound flights, zones, tugs, taxi times and "
                      "runways are synthetic assumptions.")),
    )
