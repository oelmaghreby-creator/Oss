# AUH operations optimizer: from_plan_aip scenario

Departures (flight, route, STD, TOBT, tail, type) come from the published plan file. Stand ids, size codes, length limits and MARS/alternative-stand rules are the real AUH layout from the public UAE AIP (GCAA), OMAA AD 2-22A/B/C (AD 2-22A and 2-22B edition 2026-11, AD 2-22C edition 2026-08). Inbound flights, zones, tugs, taxi times and runways are synthetic assumptions.

## What happened

- Built from the published network-recovery plan (2026-03-02T01:15:00Z): 32 AUH departures, 2 cancelled (removed); 2 line(s) for other stations ignored.
- Plan actions: 28 NONE, 3 RETIME, 1 SWAP, 2 CANCEL.
- Arrivals are synthetic: each aircraft lands on a made-up inbound (flight -IN, origin SYN) due on-block its minimum turnaround + 15 min before its TOBT, with 30 min holding fuel (assumptions in config.py).
- Stands are the real AUH layout (173 stands, UAE AIP (GCAA), OMAA AD 2-22A/B/C (AD 2-22A and 2-22B edition 2026-11, AD 2-22C edition 2026-08)); zones, tugs, taxi times and runways are synthetic assumptions (config.py). Home-carrier flights (SX/EY) are planned on Terminal A first. The plan carries no CTOTs.
- Aircraft type A20N is not in the fleet: modelled as A320 (stand C, alias table in airport.py).
- Aircraft type B788 is not in the fleet: modelled as B789 (stand E, alias table in airport.py).
- Aircraft type XK7 is not in the fleet: modelled as B77W (stand E, fallback for unknown types in airport.py).

32 arrivals and 32 departures between 06:00 and 13:30, 173 stands in 12 zones, 31 tugs (aip airport: UAE AIP (GCAA), OMAA AD 2-22A/B/C (AD 2-22A and 2-22B edition 2026-11, AD 2-22C edition 2026-08)).

## Results

| | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| **Total cost** | **$8,225** | **$7,125** | **$7,200** |
| Saving vs Greedy FCFS | - | $1,100 (13%) | $1,025 (12%) |
| Delay minutes (x $75) | 99 = $7,425 | 95 = $7,125 | 96 = $7,200 |
| Diversions | 0 = $0 | 0 = $0 | 0 = $0 |
| Airborne holding | 0 min = $0 | 0 min = $0 | 0 min = $0 |
| Runway queue, engines on | 38 min = $700 | 0 min = $0 | 0 min = $0 |
| CTOT slots missed | 0 = $0 | 0 = $0 | 0 = $0 |
| Stand changes | 0 = $0 | 0 = $0 | 0 = $0 |
| Tugs borrowed across zones | 2 = $100 | 0 = $0 | 0 = $0 |
| Departures within 15 min of STD | 94% | 91% | 91% |
| Worst flight delay | 29 min (SX2015) | 31 min (SX2015) | 25 min (SX2015) |
| Worst zone, average delay | Terminal A south pier 1.8 min | Terminal A south pier 1.9 min | Terminal A south pier 1.6 min |
| Solver | heuristic, 0.0s | OPTIMAL, 1.1s | OPTIMAL, 8.0s |

## Delay by zone (is any area stripped to serve another?)

Average delay per flight planned in the zone (minutes), then worst flight, then flights over 30 minutes late.

| Zone | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| Apron 1 (1xx) | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 |
| Apron 2 (2xx) | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 |
| Apron 3 (3xx) | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 |
| Apron 4 (4xx) | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 |
| Apron 5 (5xx) | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 |
| Apron 7 (7xx) | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 |
| Apron 8 (8xx) | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 |
| Terminal A east pier | 0.8 avg / 3 max / 0 over 30 | 0.2 avg / 1 max / 0 over 30 | 1.2 avg / 5 max / 0 over 30 |
| Terminal A north pier | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 |
| Terminal A remote | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 | 0.0 avg / 0 max / 0 over 30 |
| Terminal A south pier | 1.8 avg / 29 max / 0 over 30 | 1.9 avg / 31 max / 1 over 30 | 1.6 avg / 25 max / 0 over 30 |
| Terminal A west pier | 1.3 avg / 21 max / 0 over 30 | 1.2 avg / 18 max / 0 over 30 | 1.3 avg / 18 max / 0 over 30 |

- Greedy FCFS tug loans: Terminal A remote to Terminal A west pier: 2

## Dispatch decisions for disrupted arrivals

| Flight | Type | ETA | Fuel to hold | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---|---|---:|---|---|---|

## Departure plan: OR: balanced

TOBT is the earliest off-block (the published plan's target, else STD). TSAT is the off-block time the solver gives each flight, never before TOBT. Delay is take-off delay against the schedule.

| Flight | Dest | Type | Tail | Stand | STD | TOBT | TSAT | Tug from | Take-off | Delay | CTOT |
|---|---|---|---|---|---|---|---|---|---|---:|---|
| SX2001 | BLR | B78X | Z01 | 602C | 09:06 | 09:06 | 09:06 | Terminal A west pier | 09:25 | 0 | - |
| SX2002 | FCO | B789 | Z02 | 603 | 09:07 | 09:07 | 09:08 | Terminal A west pier | 09:27 | 1 | - |
| SX2003 | CMB | A388 | Z03 | 609 | 09:14 | 09:14 | 09:14 | Terminal A west pier | 09:35 | 0 | - |
| SX2004 | BLR | A35K | Z04 | 606 | 09:20 | 09:38 | 09:38 | Terminal A west pier | 09:57 | 18 | - |
| SX2005 | CMB | A320 | Z05 | 601 | 09:26 | 09:26 | 09:26 | Terminal A west pier | 09:43 | 0 | - |
| SX2006 | KUL | B77W | Z06 | 604 | 09:32 | 09:32 | 09:35 | Terminal A west pier | 09:55 | 3 | - |
| SX2007 | SYD | B789 | Z07 | 608 | 09:32 | 09:32 | 09:32 | Terminal A west pier | 09:51 | 0 | - |
| SX2009 | MUC | B78X | Z09 | 607 | 09:35 | 09:35 | 09:45 | Terminal A west pier | 10:04 | 10 | - |
| SX2010 | ORD | A320 | Z10 | 616L | 09:36 | 09:36 | 09:36 | Terminal A south pier | 09:53 | 0 | - |
| SX2011 | ICN | B77W | Z11 | 605C | 09:38 | 09:38 | 09:39 | Terminal A west pier | 09:59 | 1 | - |
| SX2012 | SYD | A388 | Z12 | 610 | 09:39 | 09:39 | 09:40 | Terminal A south pier | 10:01 | 1 | - |
| SX2013 | DEL | A320 | Z13 | 602L | 10:20 | 10:20 | 10:20 | Terminal A west pier | 10:37 | 0 | - |
| SX2014 | NBO | B77W | Z14 | 611 | 10:20 | 10:20 | 10:20 | Terminal A south pier | 10:40 | 0 | - |
| SX2015 | CAI | A320 | Z15 | 616R | 10:25 | 10:50 | 10:50 | Terminal A south pier | 11:07 | 25 | - |
| SX2016 | ORD | B789 | Z16 | 613 | 10:26 | 10:26 | 10:27 | Terminal A south pier | 10:46 | 1 | - |
| SX2017 | BOM | A320 | Z17 | 602R | 10:27 | 10:27 | 10:27 | Terminal A west pier | 10:44 | 0 | - |
| SX2018 | CDG | B77W | Z18 | 612 | 10:35 | 10:35 | 10:35 | Terminal A south pier | 10:55 | 0 | - |
| SX2019 | RUH | B789 | Z19 | 614 | 10:38 | 10:38 | 10:38 | Terminal A south pier | 10:57 | 0 | - |
| SX2020 | MUC | A388 | Z20 | 632C | 10:40 | 10:40 | 10:40 | Terminal A east pier | 11:01 | 0 | - |
| SX2021 | MNL | A35K | Z90 | 618C | 10:48 | 10:48 | 10:54 | Terminal A south pier | 11:13 | 6 | - |
| SX2022 | CAI | B789 | Z22 | 615 | 10:48 | 10:48 | 10:50 | Terminal A south pier | 11:09 | 2 | - |
| SX2024 | KUL | A35K | Z24 | 619C | 10:51 | 10:51 | 10:52 | Terminal A south pier | 11:11 | 1 | - |
| SX2025 | CMB | A35K | Z25 | 620 | 11:49 | 11:49 | 11:49 | Terminal A south pier | 12:08 | 0 | - |
| SX2026 | JED | A320 | Z26 | 605L | 11:51 | 11:51 | 11:53 | Terminal A west pier | 12:10 | 2 | - |
| SX2027 | SYD | A321 | Z27 | 605R | 12:06 | 12:06 | 12:06 | Terminal A west pier | 12:23 | 0 | - |
| SX2028 | BLR | A35K | Z28 | 621 | 12:12 | 12:24 | 12:29 | Terminal A south pier | 12:48 | 17 | - |
| SX2029 | NRT | B78X | Z29 | 623 | 12:23 | 12:23 | 12:23 | Terminal A south pier | 12:42 | 0 | - |
| SX2030 | CAI | B78X | Z30 | 624 | 12:24 | 12:24 | 12:25 | Terminal A south pier | 12:44 | 1 | - |
| SX2031 | SYD | B789 | Z02 | 625 | 12:25 | 12:25 | 12:27 | Terminal A south pier | 12:46 | 2 | - |
| SX2032 | BLR | B789 | Z32 | 626 | 12:28 | 12:28 | 12:33 | Terminal A east pier | 12:52 | 5 | - |
| SX2033 | LHR | B77W | Z33 | 622 | 12:30 | 12:30 | 12:30 | Terminal A south pier | 12:50 | 0 | - |
| SX2034 | NRT | A320 | Z34 | 617L | 12:45 | 12:45 | 12:45 | Terminal A south pier | 13:02 | 0 | - |

## Cost assumptions

- Delay: **$75 per minute** (given). Departures: take-off delay against schedule; arrivals: on-block delay.
- Diversion: $30,000 + $100 per seat + 180 delay minutes; plus 150 more if the aircraft had an onward rotation.
- Missed CTOT: 45 delay minutes. Stand change: $400. Tug loan: $50.
- Holding and runway-queue fuel per minute by aircraft type (see `auh_ops/airport.py` and `config.py`).
- Balanced mode: every zone keeps 1 tug for itself, and up to 3% extra cost is accepted to lower the worst zone's average delay.

## Solver notes

- OR: lowest cost: cost stage: OPTIMAL, 7,125 USD (lower bound 7,125)
- OR: balanced: cost stage: OPTIMAL, 7,125 USD (lower bound 7,125)
- OR: balanced: fairness stage: OPTIMAL, worst zone average 1.7 min, worst flight 25 min, cost budget 7,338 USD
- OR: balanced: final cost stage: OPTIMAL, 7,200 USD
