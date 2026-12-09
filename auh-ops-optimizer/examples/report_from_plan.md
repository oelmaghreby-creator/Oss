# AUH operations optimizer: from_plan scenario

Departures (flight, route, STD, TOBT, tail, type) come from the published plan file. Inbound flights, stands, tugs, runways and the airport layout are synthetic.

## What happened

- Built from the published network-recovery plan (2026-03-02T01:15:00Z): 32 AUH departures, 2 cancelled (removed); 2 line(s) for other stations ignored.
- Plan actions: 28 NONE, 3 RETIME, 1 SWAP, 2 CANCEL.
- Arrivals are synthetic: each aircraft lands on a made-up inbound (flight -IN, origin SYN) due on-block its minimum turnaround + 15 min before its TOBT, with 30 min holding fuel (assumptions in config.py).
- Stands, tugs, runways and the airport layout are the synthetic AUH model. The plan carries no CTOTs.
- Aircraft type A20N is not in the fleet: modelled as A320 (stand C, alias table in airport.py).
- Aircraft type B788 is not in the fleet: modelled as B789 (stand E, alias table in airport.py).
- Aircraft type XK7 is not in the fleet: modelled as B77W (stand E, fallback for unknown types in airport.py).

32 arrivals and 32 departures between 06:00 and 13:30, 32 stands in 4 zones, 10 tugs.

## Results

| | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| **Total cost** | **$6,580** | **$5,950** | **$6,100** |
| Saving vs Greedy FCFS | - | $630 (10%) | $480 (7%) |
| Delay minutes (x $75) | 82 = $6,150 | 74 = $5,550 | 76 = $5,700 |
| Diversions | 0 = $0 | 0 = $0 | 0 = $0 |
| Airborne holding | 0 min = $0 | 0 min = $0 | 0 min = $0 |
| Runway queue, engines on | 19 min = $330 | 0 min = $0 | 0 min = $0 |
| CTOT slots missed | 0 = $0 | 0 = $0 | 0 = $0 |
| Stand changes | 0 = $0 | 1 = $400 | 1 = $400 |
| Tugs borrowed across zones | 2 = $100 | 0 = $0 | 0 = $0 |
| Departures within 15 min of STD | 94% | 94% | 94% |
| Worst flight delay | 27 min (SX2015) | 23 min (SX2015) | 21 min (SX2015) |
| Worst zone, average delay | South pier 1.9 min | Central pier 2.6 min | North pier 1.6 min |
| Solver | heuristic, 0.0s | OPTIMAL, 2.9s | OPTIMAL, 6.7s |

## Delay by zone (is any area stripped to serve another?)

Average delay per flight planned in the zone (minutes), then worst flight, then flights over 30 minutes late.

| Zone | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| North pier | 0.5 avg / 4 max / 0 over 30 | 0.6 avg / 7 max / 0 over 30 | 1.6 avg / 21 max / 0 over 30 |
| Central pier | 1.3 avg / 21 max / 0 over 30 | 2.6 avg / 23 max / 0 over 30 | 1.6 avg / 21 max / 0 over 30 |
| South pier | 1.9 avg / 27 max / 0 over 30 | 0.1 avg / 1 max / 0 over 30 | 0.1 avg / 1 max / 0 over 30 |
| Remote apron | 1.9 avg / 13 max / 0 over 30 | 1.6 avg / 13 max / 0 over 30 | 1.5 avg / 12 max / 0 over 30 |

- Greedy FCFS tug loans: Central pier to North pier: 1, Central pier to South pier: 1

## Dispatch decisions for disrupted arrivals

| Flight | Type | ETA | Fuel to hold | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---|---|---:|---|---|---|

## Departure plan: OR: balanced

TOBT is the earliest off-block (the published plan's target, else STD). TSAT is the off-block time the solver gives each flight, never before TOBT. Delay is take-off delay against the schedule.

| Flight | Dest | Type | Tail | Stand | STD | TOBT | TSAT | Tug from | Take-off | Delay | CTOT |
|---|---|---|---|---|---|---|---|---|---|---:|---|
| SX2001 | BLR | B78X | Z01 | N3 | 09:06 | 09:06 | 09:06 | North pier | 09:22 | 0 | - |
| SX2002 | FCO | B789 | Z02 | N4 | 09:07 | 09:07 | 09:08 | North pier | 09:24 | 1 | - |
| SX2003 | CMB | A388 | Z03 | N1 | 09:14 | 09:14 | 09:14 | North pier | 09:32 | 0 | - |
| SX2004 | BLR | A35K | Z04 | C2 | 09:20 | 09:38 | 09:41 | Central pier | 09:59 | 21 | - |
| SX2005 | CMB | A320 | Z05 | N7 | 09:26 | 09:26 | 09:26 | North pier | 09:40 | 0 | - |
| SX2006 | KUL | B77W | Z06 | N5 | 09:32 | 09:32 | 09:32 | North pier | 09:49 | 0 | - |
| SX2007 | SYD | B789 | Z07 | C4 | 09:32 | 09:32 | 09:39 | Central pier | 09:57 | 7 | - |
| SX2009 | MUC | B78X | Z09 | C3 | 09:35 | 09:35 | 09:35 | Central pier | 09:53 | 0 | - |
| SX2010 | ORD | A320 | Z10 | N8 | 09:36 | 09:36 | 09:37 | North pier | 09:51 | 1 | - |
| SX2011 | ICN | B77W | Z11 | N6 | 09:38 | 09:38 | 09:38 | North pier | 09:55 | 0 | - |
| SX2012 | SYD | A388 | Z12 | N2 | 09:39 | 09:39 | 09:43 | North pier | 10:01 | 4 | - |
| SX2013 | DEL | A320 | Z13 | C7 | 10:20 | 10:20 | 10:20 | Central pier | 10:36 | 0 | - |
| SX2014 | NBO | B77W | Z14 | C5 | 10:20 | 10:20 | 10:20 | Central pier | 10:39 | 0 | - |
| SX2015 | CAI | A320 | Z15 | N8 | 10:25 | 10:50 | 10:50 | North pier | 11:04 | 21 | - |
| SX2016 | ORD | B789 | Z16 | S1 | 10:26 | 10:26 | 10:26 | South pier | 10:46 | 0 | - |
| SX2017 | BOM | A320 | Z17 | C8 | 10:27 | 10:27 | 10:27 | Central pier | 10:43 | 0 | - |
| SX2018 | CDG | B77W | Z18 | C6 | 10:35 | 10:35 | 10:35 | Central pier | 10:54 | 0 | - |
| SX2019 | RUH | B789 | Z19 | S2 | 10:38 | 10:38 | 10:38 | South pier | 10:58 | 0 | - |
| SX2020 | MUC | A388 | Z20 | C1 | 10:40 | 10:40 | 10:40 | Central pier | 11:00 | 0 | - |
| SX2021 | MNL | A35K | Z90 | S3 | 10:48 | 10:48 | 10:48 | South pier | 11:08 | 0 | - |
| SX2022 | CAI | B789 | Z22 | R1 | 10:48 | 10:48 | 10:48 | Remote apron | 11:10 | 0 | - |
| SX2024 | KUL | A35K | Z24 | S4 | 10:51 | 10:51 | 10:52 | South pier | 11:12 | 1 | - |
| SX2025 | CMB | A35K | Z25 | R2 | 11:49 | 11:49 | 11:49 | Remote apron | 12:11 | 0 | - |
| SX2026 | JED | A320 | Z26 | S6 | 11:51 | 11:51 | 11:51 | South pier | 12:09 | 0 | - |
| SX2027 | SYD | A321 | Z27 | S7 | 12:06 | 12:06 | 12:06 | South pier | 12:24 | 0 | - |
| SX2028 | BLR | A35K | Z28 | R3 | 12:12 | 12:24 | 12:24 | Remote apron | 12:46 | 12 | - |
| SX2029 | NRT | B78X | Z29 | N3 | 12:23 | 12:23 | 12:23 | North pier | 12:39 | 0 | - |
| SX2030 | CAI | B78X | Z30 | N4 | 12:24 | 12:24 | 12:25 | North pier | 12:41 | 1 | - |
| SX2031 | SYD | B789 | Z02 | C4 | 12:25 | 12:25 | 12:25 | Central pier | 12:43 | 0 | - |
| SX2032 | BLR | B789 | Z32 | N5 | 12:28 | 12:28 | 12:32 | North pier | 12:48 | 4 | - |
| SX2033 | LHR | B77W | Z33 | R4 | 12:30 | 12:30 | 12:30 | Remote apron | 12:53 | 0 | - |
| SX2034 | NRT | A320 | Z34 | S8 | 12:45 | 12:45 | 12:45 | South pier | 13:03 | 0 | - |

## Cost assumptions

- Delay: **$75 per minute** (given). Departures: take-off delay against schedule; arrivals: on-block delay.
- Diversion: $30,000 + $100 per seat + 180 delay minutes; plus 150 more if the aircraft had an onward rotation.
- Missed CTOT: 45 delay minutes. Stand change: $400. Tug loan: $50.
- Holding and runway-queue fuel per minute by aircraft type (see `auh_ops/airport.py` and `config.py`).
- Balanced mode: every zone keeps 1 tug for itself, and up to 3% extra cost is accepted to lower the worst zone's average delay.

## Solver notes

- OR: lowest cost: cost stage: OPTIMAL, 5,950 USD (lower bound 5,950)
- OR: balanced: cost stage: OPTIMAL, 5,950 USD (lower bound 5,950)
- OR: balanced: fairness stage: OPTIMAL, worst zone average 1.6 min, worst flight 21 min, cost budget 6,128 USD
- OR: balanced: final cost stage: OPTIMAL, 6,100 USD
