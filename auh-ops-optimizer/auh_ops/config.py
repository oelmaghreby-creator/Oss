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


def cost_assumptions() -> list[dict]:
    """Every cost the optimizer trades off, labelled "given" (from the owner) or
    "assumption" (a placeholder for the prototype). Used by the dashboard."""
    return [
        {"item": "Delay, per minute", "value": f"${DELAY_COST_PER_MIN}", "basis": "given"},
        {"item": "Runway queue fuel, per minute (narrowbody / widebody / A380)",
         "value": " / ".join(f"${QUEUE_FUEL_USD_PER_MIN[k]}" for k in "CEF"), "basis": "assumption"},
        {"item": "Airborne holding fuel, per minute by type", "value": "see airport.py (hold_usd)",
         "basis": "assumption"},
        {"item": "Diversion, fixed", "value": f"${DIVERT_FIXED_USD:,}", "basis": "assumption"},
        {"item": "Diversion, per seat", "value": f"${DIVERT_USD_PER_SEAT}", "basis": "assumption"},
        {"item": "Diversion, delay equivalent", "value": f"{DIVERT_DELAY_EQUIV_MIN} min", "basis": "assumption"},
        {"item": "Diversion with an onward rotation, extra delay equivalent",
         "value": f"{DIVERT_ROTATION_DELAY_EQUIV_MIN} min", "basis": "assumption"},
        {"item": "Missed CTOT, delay equivalent", "value": f"{CTOT_MISS_DELAY_EQUIV_MIN} min", "basis": "assumption"},
        {"item": "Stand change", "value": f"${STAND_CHANGE_USD}", "basis": "assumption"},
        {"item": "Tug loan between zones", "value": f"${TUG_BORROW_USD}", "basis": "assumption"},
        {"item": "Balanced mode: extra cost accepted for fairness", "value": f"{FAIRNESS_BUDGET:.0%}",
         "basis": "assumption"},
        {"item": "Balanced mode: tugs each zone keeps", "value": str(TUG_RESERVE_PER_ZONE), "basis": "assumption"},
    ]


# --from-plan mode (a scenario built straight from a published plan). A plan lists departures
# only, so every departure's aircraft arrives on a synthetic inbound. Assumptions, not data:
# - the inbound is scheduled on-block its type's minimum turnaround plus this buffer before
#   the TOBT, so an on-time inbound never delays the departure;
FROM_PLAN_TURN_BUFFER_MIN = 15
# - each synthetic inbound carries this many minutes of holding fuel beyond its ETA;
FROM_PLAN_INBOUND_HOLD_MIN = 30
# - the plan may span at most this many hours (from the first inbound to the last TOBT).
FROM_PLAN_MAX_SPAN_H = 36


# --airport aip: the real AUH stands from the UAE AIP (auh_ops/aip/). The layout is data; these
# are assumptions, not data (the AIP gives no tug fleet, taxi times or tug speeds):
# - tugs based in each zone (aprons A1-A8 by first stand digit; Terminal A piers TAW/TAS/TAE/TAN,
#   Terminal A remote TAR);
AIP_TUGS = {"A1": 2, "A2": 2, "A3": 2, "A4": 2, "A5": 2, "A7": 2, "A8": 2,
            "TAW": 3, "TAS": 4, "TAE": 4, "TAN": 3, "TAR": 3}
# - taxi minutes, the same for every zone (no runway geometry is modelled);
AIP_TAXI_OUT_MIN = 12
AIP_TAXI_IN_MIN = 9
# - tug transit between zones: centroid distance at this speed, never less than the minimum.
AIP_TUG_SPEED_M_PER_MIN = 250   # 15 km/h
AIP_TUG_TRANSIT_MIN = 2
# - home-carrier stand preference (--from-plan on --airport aip): flights whose number starts
#   with one of these prefixes are planned on Terminal A first. SX is the synthetic stand-in
#   for the hub carrier used throughout this repository.
HOME_CARRIER_PREFIXES = ("SX", "EY")
# Solver neighbourhood on the AIP airport (a search limit, not a rule; every hard constraint and
# validate() still apply in full): the CP model considers, per inbound, its planned stand and
# the nearest stands that take its type, up to this many; and per zone, tugs from the zone
# itself and its nearest zones, up to this many pools. The greedy baseline is not limited.
AIP_STAND_CANDIDATES = 12
AIP_TUG_POOLS = 4
