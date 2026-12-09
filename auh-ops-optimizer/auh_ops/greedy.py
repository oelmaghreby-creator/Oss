"""First-come-first-served baseline: how a siloed operation behaves without a solver.

Minute by minute:
- arrivals land in ETA order; one that runs out of holding fuel diverts;
- an aircraft takes its planned stand, or any free stand that fits if that one is blocked;
- a ready departure grabs the nearest free tug, from any zone (this is what strips other areas);
- departures take off in order of reaching the runway; nobody is held at the gate.
"""

from __future__ import annotations

from collections import defaultdict

from . import config
from .airport import AIRCRAFT, ARR_RUNWAY, DEP_RUNWAY, SIZE_RANK
from .data import Scenario
from .solution import ArrResult, DepResult, Solution

INF = 10**9


def solve_greedy(scn: Scenario) -> Solution:
    deps, arrs, A = scn.departures, scn.arrivals, scn.airport
    STANDS, ZONES, TUGS, TAXI_IN, TAXI_OUT, transit = A.stands, A.zones, A.tugs, A.taxi_in, A.taxi_out, A.transit
    conflicts = {s: A.conflicts(s) for s in STANDS}
    dr = {i: DepResult() for i in deps}
    ar = {i: ArrResult() for i in arrs}

    release = {s: 0 for s in STANDS}          # minute each stand is free from
    for s in scn.parked:
        release[s] = INF
    for did, d in deps.items():
        if d.initial_stand:
            release[d.initial_stand] = INF
            dr[did].stand = d.initial_stand

    tug_use = {p: defaultdict(int) for p in ZONES}
    for p, n, t0, t1 in scn.tug_outages:
        for t in range(t0, t1):
            tug_use[p][t] += n

    def closed(rwy: str, t: int, sep: int) -> bool:
        return any(r == rwy and t < c1 and t + sep > c0 for r, c0, c1 in scn.runway_closures)

    arr_free = dep_free = 0
    taxiing: list[str] = []            # landed, looking for a stand
    on_stand_ready: dict[str, int] = {did: d.earliest_off for did, d in deps.items() if d.initial_stand}
    runway_queue: list[tuple[int, str]] = []   # (ready to take off, dep id)
    pending_dep = set(deps)
    pending_arr = set(arrs)

    for t in range(0, 4 * scn.horizon_ext):
        # 1. Landing: FCFS by ETA, divert when holding fuel runs out.
        waiting = sorted((a.eta, aid) for aid, a in arrs.items() if aid in pending_arr and a.eta <= t)
        for _, aid in waiting:
            a = arrs[aid]
            if t - a.eta > a.max_hold:
                ar[aid].diverted, ar[aid].hold = True, a.max_hold
                pending_arr.discard(aid)
                if a.rotation:
                    dr[a.rotation].cancelled = True
                    dr[a.rotation].stand = None
                    pending_dep.discard(a.rotation)
        waiting = [x for x in waiting if x[1] in pending_arr]
        if waiting and t >= arr_free:
            aid = waiting[0][1]
            sep = AIRCRAFT[arrs[aid].ac].sep
            if not closed(ARR_RUNWAY, t, sep):
                ar[aid].landing, ar[aid].hold = t, t - arrs[aid].eta
                arr_free = t + sep
                pending_arr.discard(aid)
                taxiing.append(aid)

        # 2. Stands: planned stand if free, else first free stand that fits.
        for aid in list(taxiing):
            a, r = arrs[aid], ar[aid]
            if t < r.landing + TAXI_IN[STANDS[a.planned_stand].zone]:
                continue    # still taxiing to the planned zone
            planned = [a.planned_stand] if A.takes(a.planned_stand, a.ac) else []
            candidates = planned + sorted(
                (s for s in STANDS if s != a.planned_stand and A.takes(s, a.ac)),
                key=lambda s: (STANDS[s].zone != STANDS[a.planned_stand].zone, SIZE_RANK[STANDS[s].size]),
            )
            for s in candidates:
                at_stand = max(t, r.landing + TAXI_IN[STANDS[s].zone])
                if release[s] <= at_stand and all(release[c] <= at_stand for c in conflicts[s]):
                    r.stand, r.onblock = s, at_stand
                    release[s] = INF
                    taxiing.remove(aid)
                    if a.rotation:
                        dr[a.rotation].stand = s
                        on_stand_ready[a.rotation] = max(deps[a.rotation].earliest_off, at_stand + AIRCRAFT[a.ac].mtt)
                    break

        # 3. Pushback: ready departures in STD order grab the nearest free tug.
        ready = sorted((deps[d].std, d) for d, rt in on_stand_ready.items() if d in pending_dep and rt <= t and dr[d].offblock is None)
        for _, did in ready:
            d, r = deps[did], dr[did]
            zone = STANDS[r.stand].zone
            push = AIRCRAFT[d.ac].push
            for p in sorted(ZONES, key=lambda p: transit(p, zone)):
                tr = transit(p, zone)
                span = range(t, t + push + 2 * tr)
                if all(tug_use[p][x] < TUGS[p] for x in span):
                    for x in span:
                        tug_use[p][x] += 1
                    r.tug_pool, r.offblock = p, t + tr
                    release[r.stand] = r.offblock + push + config.STAND_BUFFER_MIN
                    at_runway = r.offblock + push + TAXI_OUT[zone]
                    if d.ctot is not None:
                        at_runway = max(at_runway, d.ctot - config.CTOT_EARLY_TOL)
                    runway_queue.append((at_runway, did))
                    break

        # 4. Take-off: FCFS at the runway holding point.
        runway_queue.sort()
        if runway_queue and runway_queue[0][0] <= t and t >= dep_free:
            _, did = runway_queue[0]
            sep = AIRCRAFT[deps[did].ac].sep
            if not closed(DEP_RUNWAY, t, sep):
                runway_queue.pop(0)
                r, d = dr[did], deps[did]
                r.takeoff = t
                r.ctot_miss = d.ctot is not None and t > d.ctot + config.CTOT_LATE_TOL
                dep_free = t + sep
                pending_dep.discard(did)

        if not pending_dep and not pending_arr and not taxiing:
            break

    return Solution("Greedy FCFS", dr, ar, status="heuristic")
