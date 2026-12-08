"""Synthetic AUH morning bank and disruption scenarios.

Time is in minutes after 06:00 local. Flight numbers, routes and times are
randomly generated and do not describe any real schedule.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field

from . import config
from .airport import AIRCRAFT, ARR_RUNWAY, SIZE_RANK, STANDS, TAXI_IN, TAXI_OUT

HORIZON = 300       # plan window: 06:00 to 11:00
HORIZON_EXT = 480   # flights may spill past the window up to 14:00

_EUROPE = ["LHR", "CDG", "FRA", "MUC", "FCO", "AMS", "MAN", "ZRH", "DUB", "MAD", "BCN", "VIE"]
_OTHER = ["JFK", "ORD", "BOM", "DEL", "BLR", "COK", "BKK", "SIN", "SYD", "MEL", "MNL", "KUL",
          "CAI", "RUH", "JED", "NBO", "ICN", "NRT", "PVG", "KTM", "CMB", "DAC", "KHI", "JNB"]
_MIX = [("A320", 15), ("A321", 15), ("B789", 25), ("B78X", 15), ("A35K", 10), ("B77W", 15), ("A388", 5)]


@dataclass
class Arrival:
    id: str
    flight: str
    ac: str
    origin: str
    sta: int            # scheduled on-block
    eta: int            # estimated landing (earliest possible touchdown)
    max_hold: int       # minutes of holding fuel beyond ETA
    planned_stand: str
    rotation: str | None = None   # id of the departure this aircraft operates next


@dataclass
class Departure:
    id: str
    flight: str
    ac: str
    dest: str
    std: int                         # scheduled off-block
    planned_zone: str
    initial_stand: str | None = None  # aircraft already on stand at 06:00
    inbound: str | None = None        # arrival id when this is a turnaround
    ctot: int | None = None           # calculated take-off time (slot), Europe only


@dataclass
class Scenario:
    name: str
    arrivals: dict[str, Arrival]
    departures: dict[str, Departure]
    parked: list[str]                          # stands blocked all window
    runway_closures: list[tuple[str, int, int]] = field(default_factory=list)
    tug_outages: list[tuple[str, int, int, int]] = field(default_factory=list)  # zone, count, start, end
    events: list[str] = field(default_factory=list)
    critical: str | None = None   # id of the fuel-critical inbound, if any
    horizon: int = HORIZON
    horizon_ext: int = HORIZON_EXT

    def zone_of_planned(self, dep: Departure) -> str:
        return dep.planned_zone


def hhmm(t: int | None) -> str:
    if t is None:
        return "--:--"
    t += 6 * 60
    return f"{(t // 60) % 24:02d}:{t % 60:02d}"


def _pick_type(rng: random.Random) -> str:
    return rng.choices([c for c, _ in _MIX], weights=[w for _, w in _MIX])[0]


def _choose_stand(rng, free: list[str], ac: str) -> str | None:
    size = AIRCRAFT[ac].size
    ok = [s for s in free if STANDS[s].fits(size)]
    if not ok:
        return None
    best = min(SIZE_RANK[STANDS[s].size] for s in ok)   # don't waste big stands
    ok = [s for s in ok if SIZE_RANK[STANDS[s].size] == best]
    preferred = ("N", "C") if size != "C" else ("S", "R")
    pref = [s for s in ok if STANDS[s].zone in preferred]
    return rng.choice(pref or ok)


def generate(seed: int = 7, n_initial: int = 22, n_arrivals: int = 32, n_parked: int = 3) -> Scenario:
    """The planned morning bank: no disruption, every flight on time."""
    rng = random.Random(seed)
    numbers = iter(rng.sample(range(100, 1000), 200))
    buf = config.STAND_BUFFER_MIN
    release: dict[str, int] = {s: 0 for s in STANDS}   # planned time each stand becomes free
    deps: dict[str, Departure] = {}
    arrs: dict[str, Arrival] = {}

    def dest() -> str:
        return rng.choice(_EUROPE if rng.random() < 0.4 else _OTHER)

    # Aircraft already on stand at 06:00, leaving in the first two hours.
    for k, std in enumerate(sorted(rng.randint(10, 100) for _ in range(n_initial))):
        ac = _pick_type(rng)
        free = [s for s, r in release.items() if r == 0]
        stand = _choose_stand(rng, free, ac) or _choose_stand(rng, free, "A320")
        if stand is None:
            break
        if not STANDS[stand].fits(AIRCRAFT[ac].size):
            ac = "A320"
        dep = Departure(f"D{k + 1:02d}", f"EY{next(numbers)}", ac, dest(), std, STANDS[stand].zone, initial_stand=stand)
        deps[dep.id] = dep
        release[stand] = std + AIRCRAFT[ac].push + buf

    free = [s for s, r in release.items() if r == 0 and STANDS[s].size != "F"]
    parked = rng.sample(free, n_parked)
    for s in parked:
        release[s] = 10**9

    # Inbound wave. One fuel-critical A380 from London is always in it.
    stas = sorted(rng.randint(25, 165) for _ in range(n_arrivals - 1))
    specs = [(sta, _pick_type(rng), rng.choice(_EUROPE + _OTHER), False) for sta in stas]
    specs.append((86, "A388", "LHR", True))
    specs.sort()
    critical = None
    n_dep = len(deps)
    for k, (sta, ac, origin, special) in enumerate(specs):
        while True:
            free = [s for s, r in release.items() if r <= sta]
            stand = _choose_stand(rng, free, ac)
            if stand:
                break
            sta += 5
        zone = STANDS[stand].zone
        arr = Arrival(f"A{k + 1:02d}", f"EY{next(numbers)}", ac, origin, sta,
                      eta=sta - TAXI_IN[zone], max_hold=rng.randint(25, 40), planned_stand=stand)
        arrs[arr.id] = arr
        if special:
            critical = arr.id
        t = AIRCRAFT[ac]
        std = sta + t.mtt + rng.randint(5, 30)
        if (special or rng.random() < 0.6) and std <= HORIZON - 20:
            n_dep += 1
            dep = Departure(f"D{n_dep:02d}", f"EY{next(numbers)}", ac,
                            "LHR" if special else dest(), std, zone, inbound=arr.id)
            deps[dep.id] = dep
            arr.rotation = dep.id
            release[stand] = std + t.push + buf
        else:
            release[stand] = 10**9

    for dep in deps.values():
        if dep.dest in _EUROPE:
            dep.ctot = dep.std + AIRCRAFT[dep.ac].push + TAXI_OUT[dep.planned_zone] + rng.randint(0, 6)

    return Scenario("baseline", arrs, deps, parked,
                    events=["Planned morning bank, no disruption."], critical=critical)


def disruption(seed: int = 7) -> Scenario:
    """The same bank with a bad morning: arrival runway closed, North tugs out,
    late inbounds, and a fuel-critical A380 that may have to divert."""
    scn = copy.deepcopy(generate(seed))
    scn.name = "disruption"
    rng = random.Random(seed * 31 + 1)

    closure = (ARR_RUNWAY, 70, 95)
    scn.runway_closures.append(closure)
    scn.tug_outages.append(("N", 2, 30, 210))

    a380 = scn.arrivals[scn.critical]
    a380.eta += 6
    a380.max_hold = 14

    late = [a for a in scn.arrivals.values() if a.rotation and a is not a380 and a.eta < 140]
    late_events = []
    for a in rng.sample(late, min(4, len(late))):
        d = rng.randint(15, 35)
        a.eta += d
        late_events.append(f"{a.flight} from {a.origin} ({a.ac}) is {d} min late (ETA {hhmm(a.eta)}).")

    scn.events = [
        f"Arrival runway {closure[0]} closed {hhmm(closure[1])}-{hhmm(closure[2])} for a runway inspection.",
        f"North pier: 2 of 3 tugs unserviceable {hhmm(30)}-{hhmm(210)}.",
        f"{a380.flight} from LHR (A380) ETA {hhmm(a380.eta)} with only {a380.max_hold} min holding fuel: "
        f"hold or divert?",
        *late_events,
    ]
    return scn


SCENARIOS = {"baseline": generate, "disruption": disruption}
