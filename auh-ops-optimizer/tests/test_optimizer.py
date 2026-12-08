import pytest

from auh_ops import config
from auh_ops.airport import TUGS, transit
from auh_ops.data import disruption, generate
from auh_ops.greedy import solve_greedy
from auh_ops.model import solve_cp
from auh_ops.solution import evaluate, tug_interval, validate

LIMIT = 8


@pytest.fixture(scope="module")
def scn():
    return disruption(7)


@pytest.fixture(scope="module")
def greedy(scn):
    return solve_greedy(scn)


@pytest.fixture(scope="module")
def cost_plan(scn):
    return solve_cp(scn, "cost", LIMIT, 4)


@pytest.fixture(scope="module")
def balanced_plan(scn):
    return solve_cp(scn, "balanced", LIMIT, 4)


def test_delay_cost_is_75_per_minute():
    assert config.DELAY_COST_PER_MIN == 75


@pytest.mark.parametrize("make", [generate, disruption])
def test_greedy_plans_are_valid(make):
    s = make(7)
    assert validate(s, solve_greedy(s)) == []


def test_baseline_or_plan_is_valid():
    s = generate(7)
    assert validate(s, solve_cp(s, "cost", LIMIT, 4)) == []


def test_or_plan_is_valid_and_costs_match(scn, cost_plan):
    assert validate(scn, cost_plan) == []
    m = evaluate(scn, cost_plan)
    # The solver's objective and the independent evaluator must agree to the dollar.
    assert m["total_usd"] == cost_plan.objective
    assert m["delay_usd"] == 75 * m["delay_min"]


def test_or_beats_greedy(scn, greedy, cost_plan):
    assert evaluate(scn, cost_plan)["total_usd"] < evaluate(scn, greedy)["total_usd"]


def test_balanced_keeps_a_tug_in_every_zone(scn, balanced_plan):
    """Lent-out tugs plus broken tugs never eat into a zone's reserve."""
    assert validate(scn, balanced_plan) == []
    for pool in TUGS:
        cap = TUGS[pool] - config.TUG_RESERVE_PER_ZONE
        lent, out = {}, {}
        for did, r in balanced_plan.deps.items():
            if not r.cancelled and r.tug_pool == pool and r.zone != pool:
                s, e = tug_interval(scn, did, r)
                for t in range(s, e):
                    lent[t] = lent.get(t, 0) + 1
        for p, n, t0, t1 in scn.tug_outages:
            if p == pool:
                for t in range(t0, t1):
                    out[t] = out.get(t, 0) + n
        for t, n in lent.items():
            assert n + min(out.get(t, 0), cap) <= cap, (pool, t)


def test_validator_catches_runway_conflict(scn, greedy):
    import copy
    bad = copy.deepcopy(greedy)
    ops = sorted((r.takeoff, i) for i, r in bad.deps.items() if not r.cancelled)
    (t1, _), (_, second) = ops[0], ops[1]
    bad.deps[second].takeoff = t1          # two take-offs in the same minute
    assert any("too close" in e for e in validate(scn, bad))


def test_tug_transit_is_symmetric():
    assert transit("N", "S") == transit("S", "N") > 0
    assert transit("C", "C") == 0
