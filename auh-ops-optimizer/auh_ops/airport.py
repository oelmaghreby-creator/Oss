"""Airports the model can plan on, and the aircraft fleet.

- ``SYNTHETIC`` (the default): a simplified, made-up AUH layout. Zone names, stand counts,
  taxi times and tug numbers are invented to be plausible.
- ``aip`` (opt-in, ``load_aip()``): the 173 real AUH stands from the public UAE AIP (GCAA),
  OMAA AD 2-22A/B (edition 2026-11) and AD 2-22C (edition 2026-08), as stored in
  ``auh_ops/aip/``. Stand ids, size codes, length limits, MARS stands and the 135 rule come
  from the AIP. Zones follow a documented rule; tug counts, taxi times, tug speed and the
  runways stay synthetic assumptions (config.py).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import config

ZONES = ["N", "C", "S", "R"]
ZONE_NAMES = {"N": "North pier", "C": "Central pier", "S": "South pier", "R": "Remote apron"}

# Stand size codes per zone (ICAO code letter): C = narrowbody, E = widebody, F = A380-capable.
_STAND_LAYOUT = {
    "N": "FFEEEECC",
    "C": "FEEEEECC",
    "S": "EEEECCCC",
    "R": "EEEECCCC",
}
SIZE_RANK = {"C": 1, "D": 2, "E": 3, "F": 4}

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
    max_length: float | None = None   # metres, when the AIP limits it
    note: str = ""

    def fits(self, ac_size: str) -> bool:
        return SIZE_RANK[self.size] >= SIZE_RANK[ac_size]

    def takes(self, ac: str) -> bool:
        """Size code and length limit for one fleet type: the stand capability rule."""
        t = AIRCRAFT[ac]
        return self.fits(t.size) and (self.max_length is None or t.length_m <= self.max_length)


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
    length_m: float   # overall length (manufacturer data), checked against AIP stand length limits


AIRCRAFT = {
    "A320": AircraftType("A320", "C", 5, 45, 2, 30, 160, 37.6),
    "A321": AircraftType("A321", "C", 5, 50, 2, 35, 190, 44.5),
    "B789": AircraftType("B789", "E", 7, 75, 2, 60, 290, 62.8),
    "B78X": AircraftType("B78X", "E", 7, 80, 2, 65, 320, 68.3),
    "A35K": AircraftType("A35K", "E", 7, 85, 2, 65, 370, 73.8),
    "B77W": AircraftType("B77W", "E", 8, 90, 2, 85, 330, 73.9),
    "A388": AircraftType("A388", "F", 9, 110, 3, 120, 490, 72.7),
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


# --------------------------------------------------------------------------- airports

@dataclass(frozen=True)
class Airport:
    """Everything the model needs to know about the ground: stands, zones, tugs, taxi times,
    tug transit between zones, and stands that may not be occupied at the same time."""
    name: str
    stands: dict[str, Stand]
    zones: list[str]
    zone_names: dict[str, str]
    tugs: dict[str, int]
    taxi_out: dict[str, int]
    taxi_in: dict[str, int]
    transit_min: dict[tuple[str, str], int]
    # Pairs of stands that may never hold aircraft at the same time (MARS, alternative stands).
    conflict_pairs: tuple[tuple[str, str, str], ...] = ()   # (stand, stand, rule)
    source: str = "synthetic"
    preferred_zones: tuple[str, ...] = ()   # home-carrier stand preference (from_plan), if any
    # Solver neighbourhood on a large airport (None = everything): each stand's other stands,
    # nearest first, and how many the CP model considers per inbound; and how many tug pools
    # (the zone's own plus the nearest) may push in each zone.
    neighbours: dict[str, tuple[str, ...]] | None = None
    max_stand_candidates: int | None = None
    max_tug_pools: int | None = None

    def transit(self, a: str, b: str) -> int:
        return 0 if a == b else self.transit_min[(a, b)]

    def __deepcopy__(self, memo):   # immutable: scenarios copied with deepcopy share it
        return self

    def takes(self, stand: str, ac: str) -> bool:
        return self.stands[stand].takes(ac)

    def stand_candidates(self, planned: str, ac: str) -> list[str]:
        """Stands the CP model may give an inbound of type ``ac`` planned on ``planned``: all that
        take the type, or on a large airport the planned stand and its nearest ones that do."""
        if self.max_candidates_off():
            return [s for s in self.stands if self.takes(s, ac)]
        out = [planned] if self.takes(planned, ac) else []
        for s in self.neighbours[planned]:
            if len(out) >= self.max_stand_candidates:
                break
            if self.takes(s, ac):
                out.append(s)
        return out

    def max_candidates_off(self) -> bool:
        return self.max_stand_candidates is None or self.neighbours is None

    def tug_pools(self, zone: str) -> list[str]:
        """Tug pools that may push in ``zone``: all, or the zone's own and its nearest ones."""
        if self.max_tug_pools is None:
            return list(self.zones)
        return sorted(self.zones, key=lambda p: (self.transit(p, zone), self.zones.index(p)))[:self.max_tug_pools]

    def conflicts(self, stand: str) -> list[str]:
        return [b if a == stand else a for a, b, _ in self.conflict_pairs if stand in (a, b)]


SYNTHETIC = Airport(
    "synthetic", STANDS, ZONES, ZONE_NAMES, TUGS, TAXI_OUT, TAXI_IN,
    {(a, b): transit(a, b) for a in ZONES for b in ZONES if a != b},
)

AIP_DIR = Path(__file__).resolve().parent / "aip"

# Terminal A (6xx) piers by stand number. The ranges follow the AIP coordinates: 601-609 run
# west of the terminal, 610-625 south, 626-640 east and 641-649 north; 670-692 are remote.
_TERMINAL_A = [(601, 609, "TAW", "Terminal A west pier"), (610, 625, "TAS", "Terminal A south pier"),
               (626, 640, "TAE", "Terminal A east pier"), (641, 649, "TAN", "Terminal A north pier"),
               (670, 692, "TAR", "Terminal A remote")]
# Stands that may not be used together, besides MARS: 135 is an alternative to 134 and 136.
_ALTERNATIVE_STANDS = [("135", "134"), ("135", "136")]


def aip_zone(stand: str) -> tuple[str, str]:
    """Zone code and name for an AIP stand. Apron = the stand number's first digit (A1-A8),
    except Terminal A (6xx), which is split into its four piers and its remote stands."""
    n = int(stand[:3])
    if stand[0] == "6":
        for lo, hi, code, name in _TERMINAL_A:
            if lo <= n <= hi:
                return code, name
        raise ValueError(f"6xx stand {stand} is not in a known Terminal A range")
    return f"A{stand[0]}", f"Apron {stand[0]} ({stand[0]}xx)"


def _dms(value: str) -> float:
    """'242544.34N' / '0543847.57E' -> decimal degrees."""
    hemi, digits = value[-1], value[:-1]
    deg = 2 if hemi in "NS" else 3
    out = int(digits[:deg]) + int(digits[deg:deg + 2]) / 60 + float(digits[deg + 2:]) / 3600
    return -out if hemi in "SW" else out


@lru_cache(maxsize=1)
def load_aip() -> Airport:
    """The real AUH stand layout from the UAE AIP (see auh_ops/aip/README.md)."""
    coords = json.loads((AIP_DIR / "stand-coordinates.json").read_text(encoding="utf-8"))
    cap_doc = json.loads((AIP_DIR / "stand-capability.json").read_text(encoding="utf-8"))
    caps = cap_doc["stands"]
    pos = {sid: (_dms(lat), _dms(lon)) for sid, lat, lon in coords}
    if set(pos) != set(caps):
        raise ValueError(f"AIP files disagree on stands: {sorted(set(pos) ^ set(caps))}")

    zone_names: dict[str, str] = {}
    stands: dict[str, Stand] = {}
    for sid in sorted(caps, key=lambda s: (s[:3], s[3:])):
        z, zname = aip_zone(sid)
        zone_names[z] = zname
        c = caps[sid]
        stands[sid] = Stand(sid, z, c["code"], c.get("maxLengthM"), c.get("note", ""))
    zones = sorted(zone_names, key=lambda z: (z.startswith("T"), z))

    # MARS: a stand nnnC with nnnL and nnnR beside it; the C stand or the L/R pair, never both.
    pairs = [(base + "C", base + side, "MARS") for base in sorted({s[:3] for s in stands if s.endswith("C")})
             for side in "LR" if base + side in stands]
    pairs += [(a, b, "alternative stand") for a, b in _ALTERNATIVE_STANDS]

    # Tug transit between zones: straight-line distance between zone centroids at an assumed
    # tug speed, rounded up, at least the configured minimum.
    cent = {}
    for z in zones:
        pts = [pos[s] for s in stands if stands[s].zone == z]
        cent[z] = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    lat0 = math.radians(sum(c[0] for c in cent.values()) / len(cent))

    def metres(a, b):
        dy = (a[0] - b[0]) * 110_574
        dx = (a[1] - b[1]) * 111_320 * math.cos(lat0)
        return math.hypot(dx, dy)

    neighbours = {s: tuple(sorted((o for o in stands if o != s), key=lambda o: (metres(pos[s], pos[o]), o)))
                  for s in stands}

    transit_min = {(a, b): max(config.AIP_TUG_TRANSIT_MIN,
                               math.ceil(metres(cent[a], cent[b]) / config.AIP_TUG_SPEED_M_PER_MIN))
                   for a in zones for b in zones if a != b}
    missing = set(zones) - set(config.AIP_TUGS)
    if missing:
        raise ValueError(f"config.AIP_TUGS has no tug count for zones {sorted(missing)}")
    return Airport(
        "aip", stands, zones, zone_names, {z: config.AIP_TUGS[z] for z in zones},
        {z: config.AIP_TAXI_OUT_MIN for z in zones}, {z: config.AIP_TAXI_IN_MIN for z in zones},
        transit_min, tuple(pairs), source=cap_doc["meta"]["source"],
        preferred_zones=("TAW", "TAS", "TAE", "TAN", "TAR"),
        neighbours=neighbours, max_stand_candidates=config.AIP_STAND_CANDIDATES,
        max_tug_pools=config.AIP_TUG_POOLS,
    )


AIRPORTS = {"synthetic": lambda: SYNTHETIC, "aip": load_aip}


def get_airport(name: str) -> Airport:
    return AIRPORTS[name]()


def stand_zone(stand: str) -> str:
    """Zone of a stand on any airport. Stand ids are unique across airports (asserted below),
    so a plan's result can name its zone without carrying the airport."""
    if stand in STANDS:
        return STANDS[stand].zone
    return load_aip().stands[stand].zone


assert not set(STANDS) & {sid for sid, _, _ in json.loads((AIP_DIR / "stand-coordinates.json").read_text())}, \
    "synthetic and AIP stand ids must not overlap"
