"""One CP-SAT model for pushback, ground resources and dispatch recovery.

Decisions, all made together so no part of the operation is optimised alone:
- arrivals: land now, hold (within fuel) or divert; landing slot; stand;
- departures: off-block time (TSAT), tug pool, take-off slot, CTOT keep or miss;
- shared resources: both runways, every stand, every zone's tug pool.

Modes:
- "cost": cheapest plan overall. Tugs flow freely between zones.
- "balanced": each zone always keeps TUG_RESERVE_PER_ZONE tugs for its own flights;
  then, within FAIRNESS_BUDGET extra cost, minimise the average delay of the worst-off
  zone (then the worst single flight); then minimise cost again at that fairness level.
"""

from __future__ import annotations

import time
from types import SimpleNamespace

from ortools.sat.python import cp_model

from . import config
from .airport import AIRCRAFT, ARR_RUNWAY, DEP_RUNWAY
from .data import Scenario
from .solution import ArrResult, DepResult, Solution, planned_per_zone


def _build(scn: Scenario, reserve: bool) -> SimpleNamespace:
    m = cp_model.CpModel()
    A = scn.airport
    STANDS, ZONES, TUGS, TAXI_IN, TAXI_OUT, transit = A.stands, A.zones, A.tugs, A.taxi_in, A.taxi_out, A.transit
    H = scn.horizon_ext
    deps, arrs = scn.departures, scn.arrivals
    buf = config.STAND_BUFFER_MIN
    V = SimpleNamespace(m=m, div={}, land={}, onb={}, x={}, y={}, adel={}, end={},
                        off={}, tko={}, q={}, ddel={}, miss={}, u={}, present={}, chg={})
    cost_terms = []
    stand_ivs = {s: [] for s in STANDS}
    tug_ivs = {p: [] for p in ZONES}        # (interval, borrowed?)
    rwy_ivs = {DEP_RUNWAY: [], ARR_RUNWAY: []}
    max_delay = m.NewIntVar(0, H, "max_delay")
    zone_terms = {z: [] for z in ZONES}     # delay of each flight that ends up in zone z

    def track(delay, zone_lit, name):
        m.Add(max_delay >= delay)
        for z in ZONES:
            if isinstance(zone_lit[z], int):
                if zone_lit[z]:
                    zone_terms[z].append(delay)
                continue
            w = m.NewIntVar(0, H, f"w_{name}_{z}")
            m.Add(w == delay).OnlyEnforceIf(zone_lit[z])
            m.Add(w == 0).OnlyEnforceIf(zone_lit[z].Not())
            zone_terms[z].append(w)

    for s in scn.parked:
        stand_ivs[s].append(m.NewFixedSizeIntervalVar(0, H, f"park_{s}"))

    # ---------------------------------------------------------------- arrivals
    for aid, a in arrs.items():
        t = AIRCRAFT[a.ac]
        div = V.div[aid] = m.NewBoolVar(f"div_{aid}")
        land = V.land[aid] = m.NewIntVar(a.eta, a.eta + a.max_hold, f"land_{aid}")
        m.Add(land == a.eta).OnlyEnforceIf(div)        # divert decided early: no holding
        onb = V.onb[aid] = m.NewIntVar(a.eta, H, f"onb_{aid}")
        m.Add(onb == land).OnlyEnforceIf(div)
        rwy_ivs[ARR_RUNWAY].append(m.NewOptionalFixedSizeIntervalVar(land, t.sep, div.Not(), f"arwy_{aid}"))

        # Only stands whose size code and length limit take the type (stand capability).
        x = V.x[aid] = {s: m.NewBoolVar(f"x_{aid}_{s}") for s in A.stand_candidates(a.planned_stand, a.ac)}
        m.AddExactlyOne(list(x.values()) + [div])
        y = V.y[aid] = {}
        for z in ZONES:
            in_z = [v for s, v in x.items() if STANDS[s].zone == z]
            if not in_z:
                y[z] = 0          # no candidate stand in this zone
                continue
            y[z] = m.NewBoolVar(f"y_{aid}_{z}")
            m.Add(y[z] == sum(in_z))
        m.Add(onb >= land + sum(TAXI_IN[z] * y[z] for z in ZONES))

        end = V.end[aid] = m.NewIntVar(0, H, f"end_{aid}")
        if not a.rotation:
            m.Add(end == H)
        size = m.NewIntVar(0, H, f"occ_{aid}")
        for s, xs in x.items():
            stand_ivs[s].append(m.NewOptionalIntervalVar(onb, size, end, xs, f"st_{aid}_{s}"))

        adel = V.adel[aid] = m.NewIntVar(0, H, f"adel_{aid}")
        # Exact, not just a lower bound, so the objective equals evaluate() for any
        # feasible plan, also one the solver has not finished improving.
        late = m.NewIntVar(0, H, f"alate_{aid}")
        m.AddMaxEquality(late, [onb - a.sta, 0])
        m.Add(adel == late).OnlyEnforceIf(div.Not())
        m.Add(adel == 0).OnlyEnforceIf(div)
        track(adel, y, aid)

        chg = V.chg[aid] = m.NewBoolVar(f"chg_{aid}")
        # chg is true exactly when the aircraft lands and is not on its planned stand.
        m.AddImplication(chg, div.Not())
        if a.planned_stand in x:
            m.AddBoolOr([chg, x[a.planned_stand], div])
            m.AddImplication(chg, x[a.planned_stand].Not())
        else:   # e.g. a published SWAP to a larger type: the planned stand no longer fits
            m.AddBoolOr([chg, div])

        cost_terms += [
            config.DELAY_COST_PER_MIN * adel,
            t.hold_usd * (land - a.eta),
            config.divert_cost(t.seats, a.rotation is not None) * div,
            config.STAND_CHANGE_USD * chg,
        ]

    # ---------------------------------------------------------------- departures
    for did, d in deps.items():
        t = AIRCRAFT[d.ac]
        if d.inbound:
            present = V.div[d.inbound].Not()
            zone_lit = V.y[d.inbound]
        else:
            present = m.NewConstant(1)
            zone_lit = {z: int(z == STANDS[d.initial_stand].zone) for z in ZONES}
        V.present[did] = present
        off = V.off[did] = m.NewIntVar(d.earliest_off, H, f"off_{did}")   # TSAT >= TOBT (>= STD)
        tko = V.tko[did] = m.NewIntVar(d.std, H, f"tko_{did}")
        q = V.q[did] = m.NewIntVar(0, H, f"q_{did}")
        taxi = sum(TAXI_OUT[z] * zone_lit[z] for z in ZONES)
        m.Add(tko == off + t.push + taxi + q).OnlyEnforceIf(present)
        m.Add(q == 0).OnlyEnforceIf(present.Not())
        if d.inbound:
            m.Add(off >= V.onb[d.inbound] + t.mtt).OnlyEnforceIf(present)
            m.Add(V.end[d.inbound] == off + t.push + buf).OnlyEnforceIf(present)
        else:
            stand_ivs[d.initial_stand].append(
                m.NewIntervalVar(0, off + t.push + buf, off + t.push + buf, f"init_{did}"))

        rwy_ivs[DEP_RUNWAY].append(m.NewOptionalFixedSizeIntervalVar(tko, t.sep, present, f"drwy_{did}"))

        ddel = V.ddel[did] = m.NewIntVar(0, H, f"ddel_{did}")
        sched_tko = d.std + t.push + TAXI_OUT[d.planned_zone]
        late = m.NewIntVar(0, H, f"dlate_{did}")
        m.AddMaxEquality(late, [tko - sched_tko, 0])
        m.Add(ddel == late).OnlyEnforceIf(present)
        m.Add(ddel == 0).OnlyEnforceIf(present.Not())
        track(ddel, zone_lit, did)

        miss = V.miss[did] = m.NewBoolVar(f"miss_{did}")
        if d.ctot is not None:
            m.Add(tko >= d.ctot - config.CTOT_EARLY_TOL).OnlyEnforceIf(present)
            m.Add(tko <= d.ctot + config.CTOT_LATE_TOL).OnlyEnforceIf([present, miss.Not()])
            m.Add(tko >= d.ctot + config.CTOT_LATE_TOL + 1).OnlyEnforceIf(miss)
        else:
            m.Add(miss == 0)

        # Tug: for each zone the aircraft could be in, pick exactly one pool.
        V.u[did] = {}
        zones = [z for z in ZONES if not isinstance(zone_lit[z], int) or zone_lit[z]]
        for z in zones:
            lits = []
            for p in A.tug_pools(z):
                tr = transit(p, z)
                u = m.NewBoolVar(f"u_{did}_{z}_{p}")
                V.u[did][(z, p)] = u
                lits.append(u)
                iv = m.NewOptionalFixedSizeIntervalVar(off - tr, t.push + 2 * tr, u, f"tug_{did}_{z}_{p}")
                tug_ivs[p].append((iv, p != z))
                if p != z:
                    cost_terms.append(config.TUG_BORROW_USD * u)
            m.Add(sum(lits) == zone_lit[z])

        cost_terms += [
            config.DELAY_COST_PER_MIN * ddel,
            config.QUEUE_FUEL_USD_PER_MIN[t.size] * q,
            config.CTOT_MISS_USD * miss,
        ]

    # ---------------------------------------------------------------- shared resources
    for s, ivs in stand_ivs.items():
        if len(ivs) > 1:
            m.AddNoOverlap(ivs)
    for s1, s2, _ in A.conflict_pairs:   # MARS C vs L/R, 135 vs 134/136: never at the same time
        if stand_ivs[s1] and stand_ivs[s2]:
            m.AddNoOverlap(stand_ivs[s1] + stand_ivs[s2])
    for rwy, c0, c1 in scn.runway_closures:
        rwy_ivs[rwy].append(m.NewFixedSizeIntervalVar(c0, c1 - c0, f"closed_{rwy}_{c0}"))
    for ivs in rwy_ivs.values():
        m.AddNoOverlap(ivs)

    for p in ZONES:
        out = [(m.NewFixedSizeIntervalVar(t0, t1 - t0, f"out_{p}_{t0}"), n)
               for pp, n, t0, t1 in scn.tug_outages if pp == p]
        m.AddCumulative([iv for iv, _ in tug_ivs[p]] + [iv for iv, _ in out],
                        [1] * len(tug_ivs[p]) + [n for _, n in out], TUGS[p])
        if reserve:
            # Lent-out tugs plus broken tugs must leave the zone its reserve.
            cap = TUGS[p] - config.TUG_RESERVE_PER_ZONE
            lent = [iv for iv, borrowed in tug_ivs[p] if borrowed]
            m.AddCumulative(lent + [iv for iv, _ in out],
                            [1] * len(lent) + [min(n, cap) for _, n in out], cap)

    # Worst zone average delay, in tenths of a minute, normalised by the planned
    # number of flights in each zone.
    planned = planned_per_zone(scn)
    worst_zone_avg = m.NewIntVar(0, 10 * H, "worst_zone_avg")
    for z in ZONES:
        if planned[z]:
            m.Add(planned[z] * worst_zone_avg >= 10 * sum(zone_terms[z]))

    V.cost = sum(cost_terms)
    V.max_delay = max_delay
    V.worst_zone_avg = worst_zone_avg
    return V


def _run(V, time_limit: float, workers: int, seed: int, deterministic: bool) -> tuple[cp_model.CpSolver, int]:
    solver = cp_model.CpSolver()
    p = solver.parameters
    p.num_workers = workers
    p.random_seed = seed
    if deterministic:
        # Same answer on every run: interleaved search with a deterministic work budget.
        p.interleave_search = True
        p.max_deterministic_time = time_limit
    else:
        p.max_time_in_seconds = time_limit
    status = solver.Solve(V.m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"CP-SAT found no plan: {solver.StatusName(status)}")
    return solver, status


def _hint(V, solver) -> None:
    V.m.ClearHints()
    for group in (V.div, V.land, V.onb, V.off, V.tko, V.q, V.miss, V.end):
        for var in group.values():
            V.m.AddHint(var, solver.Value(var))
    for group in (V.x, V.u):
        for d in group.values():
            for var in d.values():
                V.m.AddHint(var, solver.Value(var))


def _extract(scn: Scenario, V, solver, method: str) -> Solution:
    dr, ar = {}, {}
    for aid, a in scn.arrivals.items():
        if solver.Value(V.div[aid]):
            ar[aid] = ArrResult(diverted=True)
            continue
        stand = next(s for s, v in V.x[aid].items() if solver.Value(v))
        land = solver.Value(V.land[aid])
        ar[aid] = ArrResult(land, solver.Value(V.onb[aid]), stand, False, land - a.eta)
    for did, d in scn.departures.items():
        if d.inbound and ar[d.inbound].diverted:
            dr[did] = DepResult(cancelled=True)
            continue
        stand = d.initial_stand or ar[d.inbound].stand
        pool = next(p for (z, p), v in V.u[did].items() if solver.Value(v))
        dr[did] = DepResult(solver.Value(V.off[did]), solver.Value(V.tko[did]), stand, pool,
                            False, bool(solver.Value(V.miss[did])))
    return Solution(method, dr, ar)


def solve_cp(scn: Scenario, mode: str = "cost", time_limit: float = 20, workers: int = 8,
             seed: int = 1, deterministic: bool = False) -> Solution:
    t0 = time.time()
    V = _build(scn, reserve=(mode == "balanced"))
    V.m.Minimize(V.cost)
    solver, status = _run(V, time_limit, workers, seed, deterministic)
    notes = [f"cost stage: {solver.StatusName(status)}, {solver.ObjectiveValue():,.0f} USD "
             f"(lower bound {solver.BestObjectiveBound():,.0f})"]

    if mode == "balanced":
        budget = int(solver.ObjectiveValue() * (1 + config.FAIRNESS_BUDGET))
        _hint(V, solver)
        V.m.Add(V.cost <= budget)
        V.m.Minimize((scn.horizon_ext + 1) * V.worst_zone_avg + V.max_delay)
        solver, status = _run(V, time_limit, workers, seed, deterministic)
        zavg = solver.Value(V.worst_zone_avg)
        worst = solver.Value(V.max_delay)
        notes.append(f"fairness stage: {solver.StatusName(status)}, worst zone average {zavg / 10:.1f} min, "
                     f"worst flight {worst} min, cost budget {budget:,} USD")
        _hint(V, solver)
        V.m.Add(V.worst_zone_avg <= zavg)
        V.m.Add(V.max_delay <= worst)
        V.m.Minimize(V.cost)
        solver, status = _run(V, time_limit, workers, seed, deterministic)
        notes.append(f"final cost stage: {solver.StatusName(status)}, {solver.ObjectiveValue():,.0f} USD")

    name = {"cost": "OR: lowest cost", "balanced": "OR: balanced"}[mode]
    sol = _extract(scn, V, solver, name)
    sol.status = solver.StatusName(status)
    sol.seconds = round(time.time() - t0, 1)
    sol.notes = notes
    sol.objective = int(round(solver.ObjectiveValue()))
    return sol
