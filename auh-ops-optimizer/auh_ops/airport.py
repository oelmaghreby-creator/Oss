"""A synthetic, simplified AUH layout. Not the real airport: zone names, stand
counts, taxi times and tug numbers are made up to be plausible."""

from dataclasses import dataclass

ZONES = ["N", "C", "S", "R"]
ZONE_NAMES = {"N": "North pier", "C": "Central pier", "S": "South pier", "R": "Remote apron"}

# Stand size codes per zone: C = narrowbody, E = widebody, F = A380-capable.
_STAND_LAYOUT = {
    "N": "FFEEEECC",
    "C": "FEEEEECC",
    "S": "EEEECCCC",
    "R": "EEEECCCC",
}
SIZE_RANK = {"C": 1, "E": 2, "F": 3}

# Tugs based in each zone.
TUGS = {"N": 3, "C": 3, "S": 2, "R": 2}

# Minutes from each zone to the departure runway and from the arrival runway.
TAXI_OUT = {"N": 9, "C": 11, "S": 13, "R": 15}
TAXI_IN = {"N": 10, "C": 8, "S": 7, "R": 6}

# Minutes for a tug to drive between zones.
_TRANSIT = {("N", "C"): 4, ("N", "S"): 8, ("N", "R"): 10, ("C", "S"): 4, ("C", "R"): 7, ("S", "R"): 5}

DEP_RUNWAY = "31R"
ARR_RUNWAY = "31L"


def transit(a: str, b: str) -> int:
    if a == b:
        return 0
    return _TRANSIT.get((a, b)) or _TRANSIT[(b, a)]


@dataclass(frozen=True)
class Stand:
    id: str
    zone: str
    size: str

    def fits(self, ac_size: str) -> bool:
        return SIZE_RANK[self.size] >= SIZE_RANK[ac_size]


STANDS = {
    f"{z}{k + 1}": Stand(f"{z}{k + 1}", z, size)
    for z, layout in _STAND_LAYOUT.items()
    for k, size in enumerate(layout)
}


@dataclass(frozen=True)
class AircraftType:
    code: str
    size: str         # C, E or F
    push: int         # minutes the tug is attached
    mtt: int          # minimum turnaround time
    sep: int          # runway separation behind this aircraft, minutes
    hold_usd: int     # assumption: airborne holding fuel, USD per minute
    seats: int


AIRCRAFT = {
    "A320": AircraftType("A320", "C", 5, 45, 2, 30, 160),
    "A321": AircraftType("A321", "C", 5, 50, 2, 35, 190),
    "B789": AircraftType("B789", "E", 7, 75, 2, 60, 290),
    "B78X": AircraftType("B78X", "E", 7, 80, 2, 65, 320),
    "A35K": AircraftType("A35K", "E", 7, 85, 2, 65, 370),
    "B77W": AircraftType("B77W", "E", 8, 90, 2, 85, 330),
    "A388": AircraftType("A388", "F", 9, 110, 3, 120, 490),
}
