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


# Aircraft types outside the synthetic fleet, as a published plan may name them (ICAO or IATA
# codes). Each maps to the fleet type of the same stand size and wake class: narrowbodies to
# the A320 family (stand C, 2 min separation), widebodies to the nearest widebody (stand E),
# and the code-F types (A380, 747-8) to the A388 (stand F, 3 min separation).
TYPE_ALIASES = {
    # narrowbody -> stand C
    "A318": "A320", "A319": "A320", "A19N": "A320", "A20N": "A320", "A32N": "A320", "A32Q": "A320",
    "319": "A320", "320": "A320", "32N": "A320", "B737": "A320", "B738": "A320", "B739": "A320",
    "B37M": "A320", "B38M": "A320", "B39M": "A320", "738": "A320", "7M8": "A320", "E190": "A320",
    "E195": "A320", "BCS3": "A320",
    "A21N": "A321", "321": "A321", "32Q": "A321", "B3XM": "A321",
    # widebody -> stand E
    "B788": "B789", "788": "B789", "789": "B789", "A332": "B789", "A333": "B789", "A339": "B789",
    "332": "B789", "333": "B789", "339": "B789", "B763": "B789", "B764": "B789", "B767": "B789",
    "781": "B78X", "78X": "B78X",
    "A359": "A35K", "359": "A35K", "351": "A35K", "A350": "A35K",
    "B772": "B77W", "B773": "B77W", "B77L": "B77W", "B779": "B77W", "B744": "B77W",
    "77W": "B77W", "772": "B77W", "773": "B77W", "779": "B77W", "744": "B77W",
    # code F -> stand F, A380 wake separation
    "A380": "A388", "388": "A388", "B748": "A388", "748": "A388",
}

# Any other type is treated as a large widebody: stand E, 90 min turnaround, 8 min push,
# 2 min separation. Conservative for everything short of code F; an A380-class aircraft must
# be named by one of the codes above. Assumption, not data.
UNKNOWN_TYPE_FALLBACK = "B77W"


def map_type(code: str) -> tuple[str, str]:
    """A plan's aircraft type -> (fleet type, how): "fleet" (known), "alias" (TYPE_ALIASES)
    or "fallback" (UNKNOWN_TYPE_FALLBACK). Case, spaces and hyphens are ignored."""
    key = code.upper().replace(" ", "").replace("-", "")
    if key in AIRCRAFT:
        return key, "fleet"
    if key in TYPE_ALIASES:
        return TYPE_ALIASES[key], "alias"
    return UNKNOWN_TYPE_FALLBACK, "fallback"
