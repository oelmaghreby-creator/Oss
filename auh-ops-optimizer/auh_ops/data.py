"""Synthetic AUH morning bank and disruption scenarios.

Time is in minutes after 06:00 local. Flight numbers (made-up "SX" numbers), routes
and times are randomly generated and do not describe any real schedule.
"""

from __future__ import annotations

import copy
import json
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config
from .airport import AIRCRAFT, ARR_RUNWAY, SIZE_RANK, STANDS, SYNTHETIC, TAXI_IN, TAXI_OUT, Airport

HORIZON = 300       # plan window: 06:00 to 11:00
HORIZON_EXT = 480   # flights may spill past the window up to 14:00

# Minute 0 of every scenario as a UTC instant: 06:00 local at AUH (UTC+4) on a
# made-up date. Only used to read and write ISO-UTC times, e.g. a published plan.
DAY_START_UTC = datetime(2026, 1, 15, 2, 0, tzinfo=timezone.utc)

_EUROPE = ["LHR", "CDG", "FRA", "MUC", "FCO", "AMS", "MAN", "ZRH", "DUB", "MAD", "BCN", "VIE"]
_OTHER = ["JFK", "ORD", "BOM", "DEL", "BLR", "COK", "BKK", "SIN", "SYD", "MEL", "MNL", "KUL",
          "CAI", "RUH", "JED", "NBO", "ICN", "NRT", "PVG", "KTM", "CMB", "DAC", "KHI", "JNB"]
_MIX = [("A320", 15), ("A321", 15), ("B789", 25), ("B78X", 15), ("A35K", 10), ("B77W", 15), ("A388", 5)]


@dataclass
class Arrival:
    id: str
    flight: str
    ac: str
    origin: str
    sta: int            # scheduled on-block
    eta: int            # estimated landing (earliest possible touchdown)
    max_hold: int       # minutes of holding fuel beyond ETA
    planned_stand: str
    rotation: str | None = None   # id of the departure this aircraft operates next
    tail: str | None = None       # synthetic aircraft registration, e.g. "T07"


@dataclass
class Departure:
    id: str
    flight: str
    ac: str
    dest: str
    std: int                         # scheduled off-block
    planned_zone: str
    initial_stand: str | None = None  # aircraft already on stand at 06:00
    inbound: str | None = None        # arrival id when this is a turnaround
    ctot: int | None = None           # calculated take-off time (slot), Europe only
    tail: str | None = None           # synthetic aircraft registration, e.g. "T07"
    tobt: int | None = None           # target off-block time from a published plan; None = STD

    @property
    def earliest_off(self) -> int:
        """Earliest off-block: the published TOBT if there is one, else the STD."""
        return self.std if self.tobt is None else self.tobt


@dataclass
class Scenario:
    name: str
    arrivals: dict[str, Arrival]
    departures: dict[str, Departure]
    parked: list[str]                          # stands blocked all window
    runway_closures: list[tuple[str, int, int]] = field(default_factory=list)
    tug_outages: list[tuple[str, int, int, int]] = field(default_factory=list)  # zone, count, start, end
    events: list[str] = field(default_factory=list)
    critical: str | None = None   # id of the fuel-critical inbound, if any
    horizon: int = HORIZON
    horizon_ext: int = HORIZON_EXT
    plan: dict | None = None      # summary of the published plan applied, if any
    plan_actions: list[dict] = field(default_factory=list)   # every non-NONE plan line, as applied
    data_note: str = "Synthetic data: flights, stands and times are generated, not a real schedule."
    origin_utc: datetime = DAY_START_UTC   # minute 0 as a UTC instant (always 06:00 local)
    airport: Airport = field(default_factory=lambda: SYNTHETIC)   # stands, zones, tugs, taxi times

    def zone_of_planned(self, dep: Departure) -> str:
        return dep.planned_zone


def hhmm(t: int | None) -> str:
    if t is None:
        return "--:--"
    t += 6 * 60
    return f"{(t // 60) % 24:02d}:{t % 60:02d}"


def _pick_type(rng: random.Random) -> str:
    return rng.choices([c for c, _ in _MIX], weights=[w for _, w in _MIX])[0]


def _choose_stand(rng, free: list[str], ac: str) -> str | None:
    size = AIRCRAFT[ac].size
    ok = [s for s in free if STANDS[s].fits(size)]
    if not ok:
        return None
    best = min(SIZE_RANK[STANDS[s].size] for s in ok)   # don't waste big stands
    ok = [s for s in ok if SIZE_RANK[STANDS[s].size] == best]
    preferred = ("N", "C") if size != "C" else ("S", "R")
    pref = [s for s in ok if STANDS[s].zone in preferred]
    return rng.choice(pref or ok)


def generate(seed: int = 7, n_initial: int = 22, n_arrivals: int = 32, n_parked: int = 3) -> Scenario:
    """The planned morning bank: no disruption, every flight on time."""
    rng = random.Random(seed)
    numbers = iter(rng.sample(range(100, 1000), 200))
    buf = config.STAND_BUFFER_MIN
    release: dict[str, int] = {s: 0 for s in STANDS}   # planned time each stand becomes free
    deps: dict[str, Departure] = {}
    arrs: dict[str, Arrival] = {}

    def dest() -> str:
        return rng.choice(_EUROPE if rng.random() < 0.4 else _OTHER)

    # Aircraft already on stand at 06:00, leaving in the first two hours.
    for k, std in enumerate(sorted(rng.randint(10, 100) for _ in range(n_initial))):
        ac = _pick_type(rng)
        free = [s for s, r in release.items() if r == 0]
        stand = _choose_stand(rng, free, ac) or _choose_stand(rng, free, "A320")
        if stand is None:
            break
        if not STANDS[stand].fits(AIRCRAFT[ac].size):
            ac = "A320"
        dep = Departure(f"D{k + 1:02d}", f"SX{next(numbers)}", ac, dest(), std, STANDS[stand].zone, initial_stand=stand)
        deps[dep.id] = dep
        release[stand] = std + AIRCRAFT[ac].push + buf

    free = [s for s, r in release.items() if r == 0 and STANDS[s].size != "F"]
    parked = rng.sample(free, n_parked)
    for s in parked:
        release[s] = 10**9

    # Inbound wave. One fuel-critical A380 from London is always in it.
    stas = sorted(rng.randint(25, 165) for _ in range(n_arrivals - 1))
    specs = [(sta, _pick_type(rng), rng.choice(_EUROPE + _OTHER), False) for sta in stas]
    specs.append((86, "A388", "LHR", True))
    specs.sort()
    critical = None
    n_dep = len(deps)
    for k, (sta, ac, origin, special) in enumerate(specs):
        while True:
            free = [s for s, r in release.items() if r <= sta]
            stand = _choose_stand(rng, free, ac)
            if stand:
                break
            sta += 5
        zone = STANDS[stand].zone
        arr = Arrival(f"A{k + 1:02d}", f"SX{next(numbers)}", ac, origin, sta,
                      eta=sta - TAXI_IN[zone], max_hold=rng.randint(25, 40), planned_stand=stand)
        arrs[arr.id] = arr
        if special:
            critical = arr.id
        t = AIRCRAFT[ac]
        std = sta + t.mtt + rng.randint(5, 30)
        if (special or rng.random() < 0.6) and std <= HORIZON - 20:
            n_dep += 1
            dep = Departure(f"D{n_dep:02d}", f"SX{next(numbers)}", ac,
                            "LHR" if special else dest(), std, zone, inbound=arr.id)
            deps[dep.id] = dep
            arr.rotation = dep.id
            release[stand] = std + t.push + buf
        else:
            release[stand] = 10**9

    for dep in deps.values():
        if dep.dest in _EUROPE:
            dep.ctot = dep.std + AIRCRAFT[dep.ac].push + TAXI_OUT[dep.planned_zone] + rng.randint(0, 6)

    # Synthetic tails (no random draws, so the rest of the day is unchanged): one per
    # departure, shared with the inbound that brings it; then one per terminating arrival.
    n = 0
    for dep in deps.values():
        n += 1
        dep.tail = f"T{n:02d}"
        if dep.inbound:
            arrs[dep.inbound].tail = dep.tail
    for arr in arrs.values():
        if arr.tail is None:
            n += 1
            arr.tail = f"T{n:02d}"

    return Scenario("baseline", arrs, deps, parked,
                    events=["Planned morning bank, no disruption."], critical=critical)


def disruption(seed: int = 7) -> Scenario:
    """The same bank with a bad morning: arrival runway closed, North tugs out,
    late inbounds, and a fuel-critical A380 that may have to divert."""
    scn = copy.deepcopy(generate(seed))
    scn.name = "disruption"
    rng = random.Random(seed * 31 + 1)

    closure = (ARR_RUNWAY, 70, 95)
    scn.runway_closures.append(closure)
    scn.tug_outages.append(("N", 2, 30, 210))

    a380 = scn.arrivals[scn.critical]
    a380.eta += 6
    a380.max_hold = 14

    late = [a for a in scn.arrivals.values() if a.rotation and a is not a380 and a.eta < 140]
    late_events = []
    for a in rng.sample(late, min(4, len(late))):
        d = rng.randint(15, 35)
        a.eta += d
        late_events.append(f"{a.flight} from {a.origin} ({a.ac}) is {d} min late (ETA {hhmm(a.eta)}).")

    scn.events = [
        f"Arrival runway {closure[0]} closed {hhmm(closure[1])}-{hhmm(closure[2])} for a runway inspection.",
        f"North pier: 2 of 3 tugs unserviceable {hhmm(30)}-{hhmm(210)}.",
        f"{a380.flight} from LHR (A380) ETA {hhmm(a380.eta)} with only {a380.max_hold} min holding fuel: "
        f"hold or divert?",
        *late_events,
    ]
    return scn


SCENARIOS = {"baseline": generate, "disruption": disruption}


# --------------------------------------------------------------------------- published day plan

PLAN_SOURCE = "network-recovery"
PLAN_ACTIONS = ("NONE", "RETIME", "SWAP", "CANCEL")
_PLAN_FIELDS = ("flight", "dep", "arr", "std_utc", "tobt_utc", "tail", "aircraft_type", "action")


class PlanError(ValueError):
    """A published plan that does not fit the scenario. The message lists every problem."""


def to_utc(t: int, origin: datetime = DAY_START_UTC) -> str:
    """Scenario minute -> ISO-8601 UTC, e.g. 0 -> '2026-01-15T02:00:00Z'."""
    return (origin + timedelta(minutes=t)).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: str) -> datetime:
    """ISO-8601 UTC string -> aware datetime. Must carry an explicit UTC offset and be a whole minute."""
    if not isinstance(value, str):
        raise ValueError(f"expected an ISO-8601 UTC string, got {value!r}")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() != timedelta(0):
        raise ValueError(f"{value!r} is not UTC (use a trailing Z or +00:00)")
    if dt.second or dt.microsecond:
        raise ValueError(f"{value!r} is not a whole minute")
    return dt


def from_utc(value: str, origin: datetime = DAY_START_UTC) -> int:
    """ISO-8601 UTC -> scenario minute. Must carry an explicit UTC offset and be a whole minute."""
    return int((parse_utc(value) - origin).total_seconds() // 60)


def read_plan_doc(plan: str | Path | dict) -> tuple[dict, list[str], list]:
    """Read a published plan and check its header. Returns (document, header problems, flight lines).
    Raises PlanError at once when there is nothing to check further."""
    if isinstance(plan, (str, Path)):
        try:
            doc = json.loads(Path(plan).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise PlanError(f"cannot read published plan {plan}: {e}") from e
    else:
        doc = plan
    errs: list[str] = []
    if not isinstance(doc, dict):
        raise PlanError("published plan must be a JSON object with generated_at, source and flights")
    if doc.get("source") != PLAN_SOURCE:
        errs.append(f"source must be {PLAN_SOURCE!r}, got {doc.get('source')!r}")
    try:
        gen = datetime.fromisoformat(str(doc.get("generated_at")).replace("Z", "+00:00"))
        if gen.utcoffset() != timedelta(0):
            raise ValueError
    except (ValueError, TypeError):
        errs.append(f"generated_at must be an ISO-8601 UTC time, got {doc.get('generated_at')!r}")
    lines = doc.get("flights")
    if not isinstance(lines, list) or not lines:
        raise PlanError("; ".join(errs + ["flights must be a non-empty list"]))
    return doc, errs, lines


def plan_rejected(errs: list[str]) -> PlanError:
    return PlanError(f"published plan rejected ({len(errs)} problem{'s' * (len(errs) > 1)}):\n  - "
                     + "\n  - ".join(errs))


def load_plan(scn: Scenario, plan: str | Path | dict) -> Scenario:
    """Start from a network-recovery tool's published day plan instead of the raw schedule.

    Returns a copy of ``scn`` in which, per departure:
    - ``tobt_utc`` becomes its TOBT, the earliest it may leave the stand;
    - ``tail`` and ``aircraft_type`` replace the scheduled ones (on a turnaround the
      inbound leg is flown by the same tail, so it changes too);
    - ``CANCEL`` removes the departure; its aircraft stays on its stand.

    Raises PlanError, listing every problem, when the file is malformed or its
    flights do not match the scenario's departures one for one.
    """
    doc, errs, lines = read_plan_doc(plan)

    out = copy.deepcopy(scn)
    by_flight = {d.flight: d for d in out.departures.values()}
    seen: dict[str, dict] = {}
    for k, line in enumerate(lines):
        where = f"flights[{k}]"
        if not isinstance(line, dict):
            errs.append(f"{where}: not an object")
            continue
        missing = [f for f in _PLAN_FIELDS if f not in line]
        if missing:
            errs.append(f"{where}: missing {', '.join(missing)}")
            continue
        bad_types = [f for f in ("flight", "dep", "arr", "tail", "aircraft_type", "action")
                     if not isinstance(line[f], str)]
        if bad_types:
            errs.append(f"{where}: {', '.join(bad_types)} must be text")
            continue
        fl = line["flight"]
        where = f"{where} {fl}"
        if fl in seen:
            errs.append(f"{where}: listed twice")
            continue
        d = by_flight.get(fl)
        if d is None:
            errs.append(f"{where}: not a departure in scenario '{scn.name}'")
            continue
        seen[fl] = line
        if line["dep"] != "AUH":
            errs.append(f"{where}: dep is {line['dep']!r}, this model plans AUH departures only")
        if line["arr"] != d.dest:
            errs.append(f"{where}: arr {line['arr']!r} does not match the scheduled {d.dest!r}")
        action = line["action"]
        if action not in PLAN_ACTIONS:
            errs.append(f"{where}: action {action!r} is not one of {', '.join(PLAN_ACTIONS)}")
            continue
        if line.get("note") is not None and not isinstance(line["note"], str):
            errs.append(f"{where}: note must be text")
        try:
            std = from_utc(line["std_utc"])
            tobt = from_utc(line["tobt_utc"])
        except ValueError as e:
            errs.append(f"{where}: {e}")
            continue
        if std != d.std:
            errs.append(f"{where}: std_utc {line['std_utc']} does not match the scheduled {to_utc(d.std)}")
        if action == "CANCEL":
            continue
        ac, tail = line["aircraft_type"], line["tail"]
        if ac not in AIRCRAFT:
            errs.append(f"{where}: unknown aircraft_type {ac!r} (known: {', '.join(AIRCRAFT)})")
            continue
        if not isinstance(tail, str) or not tail:
            errs.append(f"{where}: tail must be a non-empty string")
        if tobt < d.std:
            errs.append(f"{where}: TOBT {line['tobt_utc']} is before STD; a plan may not bring a departure forward")
        if tobt > out.horizon_ext - 60:
            errs.append(f"{where}: TOBT {line['tobt_utc']} is beyond the planning horizon")
        if action == "NONE" and (tobt != d.std or tail != d.tail or ac != d.ac):
            errs.append(f"{where}: action NONE but TOBT, tail or type differ from the schedule")
        if action == "RETIME" and tobt == d.std:
            errs.append(f"{where}: action RETIME but TOBT equals STD")
        if action == "RETIME" and (tail != d.tail or ac != d.ac):
            errs.append(f"{where}: action RETIME may not change the tail or type (use SWAP)")
        if action == "SWAP" and tail == d.tail:
            errs.append(f"{where}: action SWAP but the tail is unchanged")
        if action == "SWAP" and d.initial_stand and not STANDS[d.initial_stand].fits(AIRCRAFT[ac].size):
            errs.append(f"{where}: {ac} does not fit stand {d.initial_stand}, where the aircraft is parked")

    for fl in sorted(set(by_flight) - set(seen)):
        errs.append(f"{fl}: scheduled departure missing from the plan")
    flying = [(ln["tail"], fl) for fl, ln in seen.items() if ln.get("action") in PLAN_ACTIONS[:3]]
    tails: dict[str, str] = {}
    for tail, fl in flying:
        if tail in tails:
            errs.append(f"{fl}: tail {tail} also operates {tails[tail]}")
        tails.setdefault(tail, fl)
    # Aircraft that stay on the ground at AUH in this window cannot also fly a swapped departure:
    # terminating inbounds, and the aircraft of departures the plan cancels.
    grounded = {a.tail: f"{a.flight} terminates at AUH" for a in out.arrivals.values() if a.rotation is None}
    grounded.update({by_flight[fl].tail: f"{fl} is cancelled and its aircraft stays on stand"
                     for fl, ln in seen.items() if ln.get("action") == "CANCEL"})
    for fl, ln in seen.items():
        if ln.get("action") == "SWAP" and ln["tail"] in grounded:
            errs.append(f"{fl}: SWAP to tail {ln['tail']}, but {grounded[ln['tail']]}")
    if errs:
        raise plan_rejected(errs)

    counts = {a: 0 for a in PLAN_ACTIONS}
    for fl, line in seen.items():
        d, action = by_flight[fl], line["action"]
        counts[action] += 1
        record = {"flight": fl, "dest": d.dest, "action": action, "std": d.std, "note": line.get("note") or "",
                  "old_tail": d.tail, "old_ac": d.ac, "zone": d.planned_zone, "id": d.id}
        if action == "CANCEL":
            del out.departures[d.id]
            if d.inbound:
                out.arrivals[d.inbound].rotation = None   # inbound terminates, stays on its stand
            else:
                out.parked.append(d.initial_stand)         # aircraft stays where it is
            out.plan_actions.append(record)
            continue
        d.tobt = from_utc(line["tobt_utc"])
        d.tail, d.ac = line["tail"], line["aircraft_type"]
        if d.inbound:
            a = out.arrivals[d.inbound]
            a.tail, a.ac = d.tail, d.ac
        if action != "NONE":
            record.update(tobt=d.tobt, tail=d.tail, ac=d.ac)
            out.plan_actions.append(record)
    out.name = f"{scn.name}_plan"
    out.plan = {"source": doc["source"], "generated_at": doc["generated_at"], "counts": counts}
    out.events = out.events + [
        f"Published {doc['source']} plan ({doc['generated_at']}) applied: "
        + ", ".join(f"{n} {a}" for a, n in counts.items() if a != "NONE" and n) + "."
    ]
    return out
