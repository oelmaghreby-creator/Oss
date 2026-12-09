"""Markdown report and CSV plans."""

from __future__ import annotations

import csv
from pathlib import Path

from . import config
from .airport import AIRCRAFT, STANDS, TUGS, ZONE_NAMES, ZONES
from .data import Scenario, hhmm
from .solution import Solution


def _usd(x: float) -> str:
    return f"${x:,.0f}"


def _pct_late(scn: Scenario, sol: Solution) -> str:
    ops = [(r, scn.departures[i]) for i, r in sol.deps.items() if not r.cancelled]
    ok = sum(r.offblock - d.std <= 15 for r, d in ops)
    return f"{100 * ok / len(ops):.0f}%" if ops else "-"


def render(scn: Scenario, results: list[tuple[Solution, dict]]) -> str:
    out: list[str] = []
    w = out.append
    base_sol, base = results[0]
    w(f"# AUH operations optimizer: {scn.name} scenario\n")
    w("Synthetic data: flights, stands and times are generated, not a real schedule.\n")
    w("## What happened\n")
    for e in scn.events:
        w(f"- {e}")
    n_dep, n_arr = len(scn.departures), len(scn.arrivals)
    w(f"\n{n_arr} arrivals and {n_dep} departures between {hhmm(0)} and {hhmm(scn.horizon)}, "
      f"{len(STANDS)} stands in 4 zones, {sum(TUGS.values())} tugs.\n")

    w("## Results\n")
    cols = [s.method for s, _ in results]
    w("| | " + " | ".join(cols) + " |")
    w("|---|" + "---:|" * len(cols))

    def row(label, f):
        w(f"| {label} | " + " | ".join(f(s, m) for s, m in results) + " |")

    row("**Total cost**", lambda s, m: f"**{_usd(m['total_usd'])}**")
    row(f"Saving vs {base_sol.method}", lambda s, m: "-" if s is base_sol else
        f"{_usd(base['total_usd'] - m['total_usd'])} ({100 * (base['total_usd'] - m['total_usd']) / base['total_usd']:.0f}%)")
    row(f"Delay minutes (x ${config.DELAY_COST_PER_MIN})", lambda s, m: f"{m['delay_min']:,} = {_usd(m['delay_usd'])}")
    row("Diversions", lambda s, m: f"{m.get('diversions', 0)} = {_usd(m.get('divert_usd', 0))}")
    row("Airborne holding", lambda s, m: f"{m['hold_min']} min = {_usd(m['hold_usd'])}")
    row("Runway queue, engines on", lambda s, m: f"{m['queue_min']} min = {_usd(m['queue_usd'])}")
    row("CTOT slots missed", lambda s, m: f"{m['ctot_miss']} = {_usd(m['ctot_usd'])}")
    row("Stand changes", lambda s, m: f"{m['stand_changes']} = {_usd(m['stand_usd'])}")
    row("Tugs borrowed across zones", lambda s, m: f"{m['tug_borrows']} = {_usd(m['tug_usd'])}")
    row("Departures within 15 min of STD", lambda s, m: _pct_late(scn, s))
    row("Worst flight delay", lambda s, m: f"{m['max_flight_delay']} min ({m['worst_flight']})")
    row("Worst zone, average delay", lambda s, m: "{} {} min".format(*max(
        ((ZONE_NAMES[z], v["avg_delay"]) for z, v in m["zones"].items()), key=lambda x: x[1])))
    row("Solver", lambda s, m: f"{s.status}, {s.seconds}s")
    w("")

    w("## Delay by zone (is any area stripped to serve another?)\n")
    w("Average delay per flight planned in the zone (minutes), then worst flight, then flights over 30 minutes late.\n")
    w("| Zone | " + " | ".join(cols) + " |")
    w("|---|" + "---:|" * len(cols))
    for z in ZONES:
        w(f"| {ZONE_NAMES[z]} | " + " | ".join(
            f"{m['zones'][z]['avg_delay']} avg / {m['zones'][z]['max_delay']} max / {m['zones'][z]['over_30']} over 30"
            for _, m in results) + " |")
    w("")
    for s, m in results:
        if m["borrow"]:
            moves = ", ".join(f"{ZONE_NAMES[a]} to {ZONE_NAMES[b]}: {n}" for (a, b), n in sorted(m["borrow"].items()))
            w(f"- {s.method} tug loans: {moves}")
    w("")

    w("## Dispatch decisions for disrupted arrivals\n")
    shown = [aid for aid, a in scn.arrivals.items()
             if aid == scn.critical or any(s.arrs[aid].diverted or s.arrs[aid].hold > 0 for s, _ in results)]
    w("| Flight | Type | ETA | Fuel to hold | " + " | ".join(cols) + " |")
    w("|---|---|---|---:|" + "---|" * len(cols))
    for aid in sorted(shown, key=lambda i: scn.arrivals[i].eta):
        a = scn.arrivals[aid]

        def cell(s):
            r = s.arrs[aid]
            if r.diverted:
                return "**DIVERT**"
            stand = r.stand if r.stand == a.planned_stand else f"{r.stand} (was {a.planned_stand})"
            return f"land {hhmm(r.landing)}, hold {r.hold}, stand {stand}"
        w(f"| {a.flight} {a.origin} | {a.ac} | {hhmm(a.eta)} | {a.max_hold} min | "
          + " | ".join(cell(s) for s, _ in results) + " |")
    w("")

    best, _ = results[-1]
    w(f"## Departure plan: {best.method}\n")
    w("TOBT is the earliest off-block (the published plan's target, else STD). TSAT is the off-block time the "
      "solver gives each flight, never before TOBT. Delay is take-off delay against the schedule.\n")
    w("| Flight | Dest | Type | Tail | Stand | STD | TOBT | TSAT | Tug from | Take-off | Delay | CTOT |")
    w("|---|---|---|---|---|---|---|---|---|---|---:|---|")
    for did, d in sorted(scn.departures.items(), key=lambda x: x[1].std):
        r = best.deps[did]
        if r.cancelled:
            w(f"| {d.flight} | {d.dest} | {d.ac} | {d.tail} | - | {hhmm(d.std)} | {hhmm(d.earliest_off)} | "
              "inbound diverted | - | - | - | - |")
            continue
        sched = d.std + AIRCRAFT[d.ac].push + _taxi(d.planned_zone)
        ctot = "-" if d.ctot is None else f"{hhmm(d.ctot)} {'MISSED' if r.ctot_miss else 'kept'}"
        tug = ZONE_NAMES[r.tug_pool] + (" (loan)" if r.tug_pool != r.zone else "")
        w(f"| {d.flight} | {d.dest} | {d.ac} | {d.tail} | {r.stand} | {hhmm(d.std)} | {hhmm(d.earliest_off)} | "
          f"{hhmm(r.offblock)} | {tug} | "
          f"{hhmm(r.takeoff)} | {max(0, r.takeoff - sched)} | {ctot} |")
    w("")

    w("## Cost assumptions\n")
    w(f"- Delay: **${config.DELAY_COST_PER_MIN} per minute** (given). Departures: take-off delay against "
      "schedule; arrivals: on-block delay.")
    w(f"- Diversion: ${config.DIVERT_FIXED_USD:,} + ${config.DIVERT_USD_PER_SEAT} per seat + {config.DIVERT_DELAY_EQUIV_MIN} delay minutes; "
      f"plus {config.DIVERT_ROTATION_DELAY_EQUIV_MIN} more if the aircraft had an onward rotation.")
    w(f"- Missed CTOT: {config.CTOT_MISS_DELAY_EQUIV_MIN} delay minutes. Stand change: ${config.STAND_CHANGE_USD}. "
      f"Tug loan: ${config.TUG_BORROW_USD}.")
    w("- Holding and runway-queue fuel per minute by aircraft type (see `auh_ops/airport.py` and `config.py`).")
    w(f"- Balanced mode: every zone keeps {config.TUG_RESERVE_PER_ZONE} tug for itself, and up to "
      f"{config.FAIRNESS_BUDGET:.0%} extra cost is accepted to lower the worst zone's average delay.\n")
    w("## Solver notes\n")
    for s, _ in results:
        for n in s.notes:
            w(f"- {s.method}: {n}")
    w("")
    return "\n".join(out)


def _taxi(zone: str) -> int:
    from .airport import TAXI_OUT
    return TAXI_OUT[zone]


def write_csv(scn: Scenario, sol: Solution, path: Path) -> None:
    with path.open("w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["kind", "flight", "type", "route", "scheduled", "eta", "landing_or_tsat", "onblock_or_takeoff",
                     "stand", "planned_stand_or_zone", "tug_pool", "hold_min", "diverted_or_cancelled", "ctot", "ctot_missed",
                     "tail", "tobt"])
        for aid, a in scn.arrivals.items():
            r = sol.arrs[aid]
            wr.writerow(["ARR", a.flight, a.ac, a.origin, hhmm(a.sta), hhmm(a.eta), hhmm(r.landing), hhmm(r.onblock),
                         r.stand or "", a.planned_stand, "", r.hold, r.diverted, "", "", a.tail or "", ""])
        for did, d in scn.departures.items():
            r = sol.deps[did]
            wr.writerow(["DEP", d.flight, d.ac, d.dest, hhmm(d.std), "", hhmm(r.offblock), hhmm(r.takeoff),
                         r.stand or "", d.planned_zone, r.tug_pool or "", "", r.cancelled,
                         hhmm(d.ctot) if d.ctot is not None else "", r.ctot_miss,
                         d.tail or "", hhmm(d.earliest_off)])
