"""Shared result types, an independent constraint checker, and one cost function
used for every method, so the comparison between methods is like for like."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from . import config
from .airport import AIRCRAFT, ARR_RUNWAY, DEP_RUNWAY, stand_zone
from .data import Scenario


@dataclass
class DepResult:
    offblock: int | None = None
    takeoff: int | None = None
    stand: str | None = None
    tug_pool: str | None = None
    cancelled: bool = False     # inbound diverted, aircraft not at AUH
    ctot_miss: bool = False

    @property
    def zone(self) -> str | None:
        return stand_zone(self.stand) if self.stand else None


@dataclass
class ArrResult:
    landing: int | None = None
    onblock: int | None = None
    stand: str | None = None
    diverted: bool = False
    hold: int = 0               # airborne holding minutes beyond ETA

    @property
    def zone(self) -> str | None:
        return stand_zone(self.stand) if self.stand else None


@dataclass
class Solution:
    method: str
    deps: dict[str, DepResult]
    arrs: dict[str, ArrResult]
    status: str = ""
    seconds: float = 0.0
    notes: list[str] = field(default_factory=list)


def tug_interval(scn: Scenario, dep_id: str, r: DepResult) -> tuple[int, int]:
    """Minutes the tug is away from its pool: drive over, push, drive back."""
    dep = scn.departures[dep_id]
    tr = scn.airport.transit(r.tug_pool, r.zone)
    return r.offblock - tr, r.offblock + AIRCRAFT[dep.ac].push + tr


def stand_release(scn: Scenario, dep_id: str, r: DepResult) -> int:
    return r.offblock + AIRCRAFT[scn.departures[dep_id].ac].push + config.STAND_BUFFER_MIN


def stand_occupancy(scn: Scenario, sol: Solution) -> dict[str, list[tuple[int, int, str]]]:
    """Per stand, the sorted (start, end, flight) blocks of every aircraft on it,
    including the clearing buffer after pushback. "parked" marks a stand blocked all window."""
    occ: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    for s in scn.parked:
        occ[s].append((0, scn.horizon_ext, "parked"))
    for did, d in scn.departures.items():
        if d.initial_stand:
            occ[d.initial_stand].append((0, stand_release(scn, did, sol.deps[did]), d.flight))
    for aid, a in scn.arrivals.items():
        r = sol.arrs[aid]
        if r.diverted:
            continue
        end = stand_release(scn, a.rotation, sol.deps[a.rotation]) if a.rotation else scn.horizon_ext
        occ[r.stand].append((r.onblock, end, a.flight))
    for ivs in occ.values():
        ivs.sort()
    return dict(occ)


# --------------------------------------------------------------------------- checks

def validate(scn: Scenario, sol: Solution) -> list[str]:
    """Return every hard-constraint violation. An empty list means the plan is flyable."""
    errs: list[str] = []
    deps, arrs, A = scn.departures, scn.arrivals, scn.airport

    for aid, a in arrs.items():
        r = sol.arrs[aid]
        if r.diverted:
            if a.rotation and not sol.deps[a.rotation].cancelled:
                errs.append(f"{a.flight}: diverted but its rotation still departs")
            continue
        if r.landing is None or r.onblock is None or r.stand is None:
            errs.append(f"{a.flight}: not landed")
            continue
        if r.landing < a.eta:
            errs.append(f"{a.flight}: lands before ETA")
        if r.landing - a.eta > a.max_hold:
            errs.append(f"{a.flight}: holds {r.landing - a.eta} min with {a.max_hold} min fuel")
        if r.stand not in A.stands:
            errs.append(f"{a.flight}: stand {r.stand} is not on the {A.name} airport")
            continue
        if not A.takes(r.stand, a.ac):
            errs.append(f"{a.flight}: {a.ac} does not fit stand {r.stand}")
        if r.onblock < r.landing + A.taxi_in[r.zone]:
            errs.append(f"{a.flight}: on-block faster than taxi-in")

    for did, d in deps.items():
        r = sol.deps[did]
        if r.cancelled:
            if not (d.inbound and sol.arrs[d.inbound].diverted):
                errs.append(f"{d.flight}: cancelled without a diverted inbound")
            continue
        t = AIRCRAFT[d.ac]
        if r.offblock is None or r.takeoff is None:
            errs.append(f"{d.flight}: never departs")
            continue
        if r.offblock < d.std:
            errs.append(f"{d.flight}: pushes before STD")
        if r.offblock < d.earliest_off:
            errs.append(f"{d.flight}: TSAT before its TOBT")
        expected_stand = d.initial_stand or sol.arrs[d.inbound].stand
        if r.stand != expected_stand:
            errs.append(f"{d.flight}: departs from {r.stand}, aircraft is on {expected_stand}")
        elif r.stand and not A.takes(r.stand, d.ac):
            errs.append(f"{d.flight}: {d.ac} does not fit stand {r.stand}")
        if d.inbound:
            ib = sol.arrs[d.inbound]
            if r.offblock < ib.onblock + t.mtt:
                errs.append(f"{d.flight}: turnaround shorter than {t.mtt} min")
        if r.takeoff < r.offblock + t.push + A.taxi_out[r.zone]:
            errs.append(f"{d.flight}: takes off faster than push and taxi")
        if d.ctot is not None:
            if r.takeoff < d.ctot - config.CTOT_EARLY_TOL:
                errs.append(f"{d.flight}: takes off before its CTOT window")
            if (r.takeoff > d.ctot + config.CTOT_LATE_TOL) != r.ctot_miss:
                errs.append(f"{d.flight}: CTOT miss flag wrong")

    # Runways: each movement blocks the runway for its separation time.
    for rwy, items in (
        (DEP_RUNWAY, [(r.takeoff, AIRCRAFT[deps[i].ac].sep, deps[i].flight) for i, r in sol.deps.items() if not r.cancelled]),
        (ARR_RUNWAY, [(r.landing, AIRCRAFT[arrs[i].ac].sep, arrs[i].flight) for i, r in sol.arrs.items() if not r.diverted]),
    ):
        items = sorted(x for x in items if x[0] is not None)
        for (t1, s1, f1), (t2, _, f2) in zip(items, items[1:]):
            if t2 < t1 + s1:
                errs.append(f"runway {rwy}: {f2} too close behind {f1}")
        for cr, c0, c1 in scn.runway_closures:
            if cr == rwy:
                for t, s, f in items:
                    if t < c1 and t + s > c0:
                        errs.append(f"runway {rwy}: {f} uses it while closed")

    # Stands: one aircraft at a time, with the clearing buffer after pushback.
    occ = stand_occupancy(scn, sol)
    for s, ivs in occ.items():
        for (a0, a1, f1), (b0, _, f2) in zip(ivs, ivs[1:]):
            if b0 < a1:
                errs.append(f"stand {s}: {f2} arrives before {f1} has cleared")
    # Stands that may not be used together (MARS C vs L/R, 135 vs 134/136).
    for s1, s2, rule in A.conflict_pairs:
        for a0, a1, f1 in occ.get(s1, []):
            for b0, b1, f2 in occ.get(s2, []):
                if a0 < b1 and b0 < a1:
                    errs.append(f"stands {s1} and {s2} ({rule}): {f1} and {f2} at the same time")

    # Tugs: per pool, busy tugs plus broken tugs never exceed the fleet.
    use: dict[str, dict[int, int]] = {p: defaultdict(int) for p in A.zones}
    for p, n, t0, t1 in scn.tug_outages:
        for t in range(t0, t1):
            use[p][t] += n
    for did, r in sol.deps.items():
        if r.cancelled:
            continue
        s, e = tug_interval(scn, did, r)
        for t in range(s, e):
            use[r.tug_pool][t] += 1
    for p, row in use.items():
        over = [t for t, n in row.items() if n > A.tugs[p]]
        if over:
            errs.append(f"tug pool {p}: over capacity at {len(over)} minutes")
    return errs


# --------------------------------------------------------------------------- costs

def planned_per_zone(scn: Scenario) -> dict[str, int]:
    n = {z: 0 for z in scn.airport.zones}
    for a in scn.arrivals.values():
        n[scn.airport.stands[a.planned_stand].zone] += 1
    for d in scn.departures.values():
        n[d.planned_zone] += 1
    return n


def evaluate(scn: Scenario, sol: Solution) -> dict:
    """Price a plan. Every method, report and dashboard uses this one function.

    Returns totals plus ``flights``: one row per flight with its delay and its own
    cost, so that the per-flight costs add up exactly to ``total_usd``."""
    deps, arrs, A = scn.departures, scn.arrivals, scn.airport
    m = defaultdict(int)
    zone_delays: dict[str, list[int]] = {z: [] for z in A.zones}
    borrow: dict[tuple[str, str], int] = defaultdict(int)
    flight_delays: list[tuple[int, str]] = []
    flights: list[dict] = []

    for did, d in deps.items():
        r = sol.deps[did]
        if r.cancelled:
            # Its cost is carried by the diverted inbound (rotation delay equivalent).
            flights.append({"id": did, "kind": "DEP", "flight": d.flight, "zone": d.planned_zone,
                            "delay_min": 0, "cost_usd": 0, "cancelled": True})
            continue
        t = AIRCRAFT[d.ac]
        sched_takeoff = d.std + t.push + A.taxi_out[d.planned_zone]
        delay = max(0, r.takeoff - sched_takeoff)
        queue = r.takeoff - (r.offblock + t.push + A.taxi_out[r.zone])
        queue_usd = queue * config.QUEUE_FUEL_USD_PER_MIN[t.size]
        borrowed = r.tug_pool != r.zone
        m["dep_delay_min"] += delay
        m["offblock_delay_min"] += r.offblock - d.std
        m["tsat_after_tobt_min"] += r.offblock - d.earliest_off   # gate hold the hub adds beyond the TOBT
        m["departures_operated"] += 1
        m["late_15"] += (r.offblock - d.std) > 15
        m["queue_min"] += queue
        m["queue_usd"] += queue_usd
        m["ctot_miss"] += r.ctot_miss
        if borrowed:
            m["tug_borrows"] += 1
            borrow[(r.tug_pool, r.zone)] += 1
        zone_delays[r.zone].append(delay)
        flight_delays.append((delay, d.flight))
        flights.append({
            "id": did, "kind": "DEP", "flight": d.flight, "zone": r.zone, "delay_min": delay,
            "queue_min": queue, "ctot_miss": r.ctot_miss, "tug_loan": borrowed,
            "cost_usd": (delay * config.DELAY_COST_PER_MIN + queue_usd + r.ctot_miss * config.CTOT_MISS_USD
                         + borrowed * config.TUG_BORROW_USD),
        })

    for aid, a in arrs.items():
        r = sol.arrs[aid]
        hold_usd = r.hold * AIRCRAFT[a.ac].hold_usd
        m["hold_min"] += r.hold
        m["hold_usd"] += hold_usd
        if r.diverted:
            divert_usd = config.divert_cost(AIRCRAFT[a.ac].seats, a.rotation is not None)
            m["diversions"] += 1
            m["divert_usd"] += divert_usd
            flights.append({"id": aid, "kind": "ARR", "flight": a.flight, "zone": A.stands[a.planned_stand].zone,
                            "delay_min": 0, "hold_min": r.hold, "diverted": True, "cost_usd": hold_usd + divert_usd})
            continue
        delay = max(0, r.onblock - a.sta)
        changed = r.stand != a.planned_stand
        m["arr_delay_min"] += delay
        m["stand_changes"] += changed
        zone_delays[r.zone].append(delay)
        flight_delays.append((delay, a.flight))
        flights.append({
            "id": aid, "kind": "ARR", "flight": a.flight, "zone": r.zone, "delay_min": delay,
            "hold_min": r.hold, "stand_change": changed,
            "cost_usd": delay * config.DELAY_COST_PER_MIN + hold_usd + changed * config.STAND_CHANGE_USD,
        })

    m["delay_min"] = m["dep_delay_min"] + m["arr_delay_min"]
    m["delay_usd"] = m["delay_min"] * config.DELAY_COST_PER_MIN
    m["ctot_usd"] = m["ctot_miss"] * config.CTOT_MISS_USD
    m["stand_usd"] = m["stand_changes"] * config.STAND_CHANGE_USD
    m["tug_usd"] = m["tug_borrows"] * config.TUG_BORROW_USD
    m["total_usd"] = sum(m[k] for k in ("delay_usd", "queue_usd", "hold_usd", "divert_usd", "ctot_usd", "stand_usd", "tug_usd"))
    m["max_flight_delay"] = max((d for d, _ in flight_delays), default=0)
    m["worst_flight"] = max(flight_delays, default=(0, "-"))[1]
    # Average per flight planned in the zone, the same measure the balanced solver uses.
    planned = planned_per_zone(scn)
    m["zones"] = {
        z: {
            "flights": len(v),
            "avg_delay": round(sum(v) / planned[z], 1) if planned[z] else 0.0,
            "max_delay": max(v, default=0),
            "over_30": sum(x > 30 for x in v),
        }
        for z, v in zone_delays.items()
    }
    m["worst_zone"] = max(A.zones, key=lambda z: m["zones"][z]["avg_delay"])
    m["worst_zone_avg_delay"] = m["zones"][m["worst_zone"]]["avg_delay"]
    m["borrow"] = dict(borrow)
    m["flights"] = flights
    return dict(m)
