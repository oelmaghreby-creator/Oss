"""Cost assumptions. Every number the optimizer trades off lives here.

Only DELAY_COST_PER_MIN was given (75 USD per delay minute). The rest are
placeholder assumptions for the prototype: replace them with your own figures.
"""

# Given: every minute of flight delay costs 75 USD.
DELAY_COST_PER_MIN = 75

# Assumption: extra fuel while waiting in the runway queue with engines running,
# USD per minute, by aircraft size category (C = narrowbody, E = widebody, F = A380).
QUEUE_FUEL_USD_PER_MIN = {"C": 10, "E": 20, "F": 30}

# Assumption: a diversion costs alternate landing and handling fees, crew and the
# ferry back (fixed), passenger care per seat (meals, rebooking, compensation), and
# the delay itself, counted as 180 delay minutes.
DIVERT_FIXED_USD = 30_000
DIVERT_USD_PER_SEAT = 100
DIVERT_DELAY_EQUIV_MIN = 180

# Assumption: when an inbound diverts, its outbound rotation cannot leave AUH in
# this window. Counted as 150 delay minutes (tail swap or late departure).
DIVERT_ROTATION_DELAY_EQUIV_MIN = 150

# Assumption: missing a CTOT (Eurocontrol slot) means a new slot, counted as 45 minutes.
CTOT_MISS_DELAY_EQUIV_MIN = 45
CTOT_EARLY_TOL = 5    # may take off at most 5 min before CTOT
CTOT_LATE_TOL = 10    # and at most 10 min after

# Assumption: re-planning a stand (gate staff, buses, passenger information).
STAND_CHANGE_USD = 400

# Assumption: repositioning a tug from another zone (driver time, fuel).
TUG_BORROW_USD = 50

# Minutes a stand stays blocked after pushback (clearing, safety) before the next aircraft.
STAND_BUFFER_MIN = 5

# Balanced mode: tugs each zone always keeps for its own flights (no stripping),
# and how much more total cost (fraction) we accept to protect the worst-off flights.
TUG_RESERVE_PER_ZONE = 1
FAIRNESS_BUDGET = 0.03


def divert_cost(seats: int, has_rotation: bool) -> int:
    cost = DIVERT_FIXED_USD + DIVERT_USD_PER_SEAT * seats + DIVERT_DELAY_EQUIV_MIN * DELAY_COST_PER_MIN
    if has_rotation:
        cost += DIVERT_ROTATION_DELAY_EQUIV_MIN * DELAY_COST_PER_MIN
    return cost


CTOT_MISS_USD = CTOT_MISS_DELAY_EQUIV_MIN * DELAY_COST_PER_MIN
