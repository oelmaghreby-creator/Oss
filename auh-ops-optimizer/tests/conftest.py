"""Shared fixtures: the disruption scenario solved once by every method per test session."""

import pytest

from auh_ops.data import disruption
from auh_ops.greedy import solve_greedy
from auh_ops.model import solve_cp

LIMIT = 8


@pytest.fixture(scope="session")
def scn():
    return disruption(7)


@pytest.fixture(scope="session")
def greedy(scn):
    return solve_greedy(scn)


@pytest.fixture(scope="session")
def cost_plan(scn):
    return solve_cp(scn, "cost", LIMIT, 4)


@pytest.fixture(scope="session")
def balanced_plan(scn):
    return solve_cp(scn, "balanced", LIMIT, 4)
