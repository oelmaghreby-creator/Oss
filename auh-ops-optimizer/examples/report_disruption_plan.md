# AUH operations optimizer: disruption_plan scenario

Synthetic data: flights, stands and times are generated, not a real schedule.

## What happened

- Arrival runway 31L closed 07:10-07:35 for a runway inspection.
- North pier: 2 of 3 tugs unserviceable 06:30-09:30.
- EY935 from LHR (A380) ETA 07:22 with only 14 min holding fuel: hold or divert?
- EY326 from SYD (B78X) is 25 min late (ETA 07:21).
- EY163 from MAD (B78X) is 21 min late (ETA 07:09).
- EY328 from MAD (A320) is 16 min late (ETA 06:56).
- EY670 from DAC (B78X) is 31 min late (ETA 07:27).
- Published network-recovery plan (2026-01-15T01:40:00Z) applied: 4 RETIME, 1 SWAP, 1 CANCEL.

32 arrivals and 37 departures between 06:00 and 11:00, 32 stands in 4 zones, 10 tugs.

## Results

| | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| **Total cost** | **$218,640** | **$160,980** | **$162,535** |
| Saving vs Greedy FCFS | - | $57,660 (26%) | $56,105 (26%) |
| Delay minutes (x $75) | 477 = $35,775 | 525 = $39,375 | 534 = $40,050 |
| Diversions | 2 = $163,250 | 1 = $103,750 | 1 = $103,750 |
| Airborne holding | 238 min = $14,340 | 242 min = $13,230 | 242 min = $13,310 |
| Runway queue, engines on | 14 min = $250 | 0 min = $0 | 0 min = $0 |
| CTOT slots missed | 1 = $3,375 | 1 = $3,375 | 1 = $3,375 |
| Stand changes | 4 = $1,600 | 3 = $1,200 | 5 = $2,000 |
| Tugs borrowed across zones | 1 = $50 | 1 = $50 | 1 = $50 |
| Departures within 15 min of STD | 94% | 94% | 92% |
| Worst flight delay | 51 min (EY670) | 49 min (EY326) | 47 min (EY326) |
| Worst zone, average delay | Central pier 9.5 min | South pier 12.4 min | North pier 7.8 min |
| Solver | heuristic, 0.0s | FEASIBLE, 30.0s | FEASIBLE, 90.1s |

## Delay by zone (is any area stripped to serve another?)

Average delay per flight planned in the zone (minutes), then worst flight, then flights over 30 minutes late.

| Zone | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| North pier | 3.8 avg / 47 max / 1 over 30 | 3.3 avg / 47 max / 1 over 30 | 7.8 avg / 47 max / 3 over 30 |
| Central pier | 9.5 avg / 51 max / 2 over 30 | 8.1 avg / 47 max / 2 over 30 | 7.7 avg / 31 max / 1 over 30 |
| South pier | 9.0 avg / 45 max / 2 over 30 | 12.4 avg / 49 max / 2 over 30 | 7.8 avg / 47 max / 2 over 30 |
| Remote apron | 5.5 avg / 20 max / 0 over 30 | 6.8 avg / 28 max / 0 over 30 | 7.7 avg / 24 max / 0 over 30 |

- Greedy FCFS tug loans: Central pier to North pier: 1
- OR: lowest cost tug loans: South pier to North pier: 1
- OR: balanced tug loans: South pier to North pier: 1

## Dispatch decisions for disrupted arrivals

| Flight | Type | ETA | Fuel to hold | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---|---|---:|---|---|---|
| EY160 MNL | A320 | 06:24 | 32 min | land 06:24, hold 0, stand R5 | land 06:26, hold 2, stand R5 | land 06:24, hold 0, stand R5 |
| EY946 DAC | B77W | 06:24 | 40 min | land 06:26, hold 2, stand C3 | land 06:24, hold 0, stand C3 | land 06:26, hold 2, stand C3 |
| EY699 PVG | A321 | 06:54 | 33 min | land 06:54, hold 0, stand R6 | land 07:02, hold 8, stand R6 | land 07:00, hold 6, stand R6 |
| EY506 ZRH | B78X | 06:54 | 33 min | land 06:56, hold 2, stand C5 | land 06:54, hold 0, stand C5 | land 06:54, hold 0, stand C5 |
| EY328 MAD | A320 | 06:56 | 31 min | land 06:58, hold 2, stand R7 | land 06:56, hold 0, stand R7 | land 06:56, hold 0, stand R7 |
| EY396 MAN | B78X | 06:57 | 27 min | land 07:00, hold 3, stand C4 | land 07:00, hold 3, stand C4 | land 07:02, hold 5, stand C4 |
| EY529 MUC | B77W | 06:58 | 33 min | land 07:02, hold 4, stand N1 | land 06:58, hold 0, stand N1 | land 06:58, hold 0, stand N1 |
| EY163 MAD | B78X | 07:09 | 28 min | land 07:35, hold 26, stand N4 | land 07:35, hold 26, stand N4 | land 07:35, hold 26, stand N4 |
| EY220 JNB | B789 | 07:11 | 33 min | land 07:37, hold 26, stand C6 | land 07:39, hold 28, stand C6 | land 07:41, hold 30, stand C6 |
| EY653 MAN | A320 | 07:12 | 25 min | **DIVERT** | land 07:37, hold 25, stand S7 | land 07:37, hold 25, stand R8 (was S7) |
| EY415 FCO | A320 | 07:19 | 30 min | land 07:39, hold 20, stand S5 | land 07:47, hold 28, stand S5 | land 07:49, hold 30, stand C7 (was S5) |
| EY326 SYD | B78X | 07:21 | 37 min | land 07:41, hold 20, stand S2 | land 07:45, hold 24, stand S2 | land 07:43, hold 22, stand S2 |
| EY935 LHR | A388 | 07:22 | 14 min | **DIVERT** | **DIVERT** | **DIVERT** |
| EY285 CMB | B789 | 07:23 | 30 min | land 07:43, hold 20, stand R1 | land 07:41, hold 18, stand R1 | land 07:45, hold 22, stand R1 |
| EY695 JFK | B78X | 07:24 | 25 min | land 07:45, hold 21, stand S4 | land 07:49, hold 25, stand S4 | land 07:47, hold 23, stand S4 |
| EY670 DAC | B78X | 07:27 | 35 min | land 07:47, hold 20, stand C1 | land 07:43, hold 16, stand C1 | land 07:39, hold 12, stand N2 (was C1) |
| EY954 ICN | B78X | 07:33 | 40 min | land 07:49, hold 16, stand R2 | land 07:51, hold 18, stand R2 | land 07:53, hold 20, stand R2 |
| EY754 PVG | B789 | 07:41 | 38 min | land 07:51, hold 10, stand S1 | land 07:53, hold 12, stand S1 | land 07:51, hold 10, stand S1 |
| EY481 DEL | B789 | 07:48 | 34 min | land 07:53, hold 5, stand R4 | land 07:55, hold 7, stand R4 | land 07:55, hold 7, stand R4 |
| EY161 RUH | B789 | 08:39 | 32 min | land 08:39, hold 0, stand C5 (was S2) | land 08:41, hold 2, stand R1 (was S2) | land 08:41, hold 2, stand C6 (was S2) |
| EY644 SIN | A320 | 08:39 | 31 min | land 08:41, hold 2, stand R7 | land 08:39, hold 0, stand R7 | land 08:39, hold 0, stand R7 |

## Departure plan: OR: balanced

TOBT is the earliest off-block (the published plan's target, else STD). TSAT is the off-block time the solver gives each flight, never before TOBT. Delay is take-off delay against the schedule.

| Flight | Dest | Type | Tail | Stand | STD | TOBT | TSAT | Tug from | Take-off | Delay | CTOT |
|---|---|---|---|---|---|---|---|---|---|---:|---|
| EY431 | MUC | B77W | T01 | N3 | 06:10 | 06:10 | 06:10 | North pier | 06:27 | 0 | 06:28 kept |
| EY254 | KUL | B78X | T02 | N6 | 06:16 | 06:16 | 06:16 | North pier | 06:32 | 0 | - |
| EY504 | ZRH | B78X | T03 | C3 | 06:17 | 06:17 | 06:17 | Central pier | 06:35 | 0 | 06:39 kept |
| EY766 | MEL | A388 | T04 | N2 | 06:18 | 06:18 | 06:19 | North pier | 06:37 | 1 | - |
| EY149 | JNB | A320 | T05 | S6 | 06:22 | 06:22 | 06:22 | South pier | 06:40 | 0 | - |
| EY174 | ICN | A321 | T06 | R8 | 06:23 | 06:23 | 06:26 | Remote apron | 06:46 | 3 | - |
| EY940 | VIE | A320 | T07 | R6 | 06:23 | 06:23 | 06:24 | Remote apron | 06:44 | 1 | 06:49 kept |
| EY648 | MEL | B789 | T08 | N4 | 06:24 | 06:24 | 06:26 | North pier | 06:42 | 2 | - |
| EY196 | SYD | A388 | T09 | N1 | 06:29 | 06:29 | 06:30 | South pier (loan) | 06:48 | 1 | - |
| EY474 | MUC | B789 | T10 | C2 | 06:30 | 06:30 | 06:36 | Central pier | 06:54 | 6 | 06:48 kept |
| EY696 | KTM | B789 | T11 | C5 | 06:34 | 06:34 | 06:38 | Central pier | 06:56 | 4 | - |
| EY159 | CAI | B789 | T90 | N5 | 06:36 | 06:36 | 06:36 | North pier | 06:52 | 0 | - |
| EY619 | ZRH | A35K | T13 | C4 | 06:53 | 06:53 | 06:53 | Central pier | 07:11 | 0 | 07:11 kept |
| EY319 | SYD | B789 | T14 | C6 | 07:00 | 07:00 | 07:00 | Central pier | 07:18 | 0 | - |
| EY138 | KUL | B789 | T15 | S4 | 07:01 | 07:01 | 07:01 | South pier | 07:21 | 0 | - |
| EY188 | KUL | B789 | T16 | R3 | 07:01 | 07:01 | 07:01 | Remote apron | 07:23 | 0 | - |
| EY544 | MUC | A320 | T17 | S5 | 07:06 | 07:20 | 07:20 | South pier | 07:38 | 14 | 07:26 MISSED |
| EY528 | KTM | B789 | T18 | R1 | 07:11 | 07:11 | 07:11 | Remote apron | 07:33 | 0 | - |
| EY171 | KUL | B77W | T19 | R2 | 07:18 | 07:30 | 07:31 | Remote apron | 07:54 | 13 | - |
| EY346 | DEL | A35K | T20 | S1 | 07:22 | 07:22 | 07:22 | South pier | 07:42 | 0 | - |
| EY192 | NBO | B77W | T21 | R4 | 07:26 | 07:26 | 07:26 | Remote apron | 07:49 | 0 | - |
| EY664 | MNL | B77W | T22 | S3 | 07:31 | 07:31 | 07:31 | South pier | 07:52 | 0 | - |
| EY745 | JFK | A320 | T24 | R7 | 07:47 | 07:47 | 07:47 | Remote apron | 08:07 | 0 | - |
| EY226 | MNL | B789 | T23 | N3 | 08:14 | 08:14 | 08:14 | North pier | 08:30 | 0 | - |
| EY673 | FCO | A320 | T30 | C7 | 08:24 | 08:24 | 08:42 | Central pier | 08:58 | 16 | 08:48 kept |
| EY236 | COK | B78X | T28 | N2 | 08:31 | 09:00 | 09:09 | North pier | 09:25 | 36 | - |
| EY147 | NBO | B78X | T27 | S2 | 08:32 | 08:50 | 09:10 | South pier | 09:30 | 38 | - |
| EY150 | DAC | B78X | T26 | C5 | 08:51 | 08:51 | 08:51 | Central pier | 09:09 | 0 | - |
| EY205 | FCO | B789 | T32 | R1 | 08:57 | 08:57 | 09:06 | Remote apron | 09:28 | 9 | 09:20 kept |
| EY684 | SIN | B789 | T29 | C6 | 08:58 | 08:58 | 09:04 | Central pier | 09:22 | 6 | - |
| EY292 | CAI | B789 | T33 | S1 | 09:29 | 09:29 | 09:29 | South pier | 09:49 | 0 | - |
| EY798 | LHR | A388 | T31 | - | 09:30 | 09:30 | inbound diverted | - | - | - | - |
| EY199 | MUC | B789 | T34 | R4 | 09:36 | 09:36 | 09:36 | Remote apron | 09:58 | 0 | 10:01 kept |
| EY537 | CDG | A320 | T38 | R7 | 09:46 | 09:46 | 09:46 | Remote apron | 10:06 | 0 | 10:10 kept |
| EY608 | NRT | B789 | T37 | C1 | 10:03 | 10:03 | 10:03 | Central pier | 10:21 | 0 | - |
| EY677 | CAI | B77W | T35 | N3 | 10:09 | 10:09 | 10:09 | North pier | 10:26 | 0 | - |
| EY733 | COK | B789 | T36 | C6 | 10:28 | 10:28 | 10:31 | Central pier | 10:49 | 1 | - |

## Cost assumptions

- Delay: **$75 per minute** (given). Departures: take-off delay against schedule; arrivals: on-block delay.
- Diversion: $30,000 + $100 per seat + 180 delay minutes; plus 150 more if the aircraft had an onward rotation.
- Missed CTOT: 45 delay minutes. Stand change: $400. Tug loan: $50.
- Holding and runway-queue fuel per minute by aircraft type (see `auh_ops/airport.py` and `config.py`).
- Balanced mode: every zone keeps 1 tug for itself, and up to 3% extra cost is accepted to lower the worst zone's average delay.

## Solver notes

- OR: lowest cost: cost stage: FEASIBLE, 160,980 USD (lower bound 144,155)
- OR: balanced: cost stage: FEASIBLE, 161,290 USD (lower bound 143,705)
- OR: balanced: fairness stage: FEASIBLE, worst zone average 7.8 min, worst flight 51 min, cost budget 166,128 USD
- OR: balanced: final cost stage: FEASIBLE, 162,535 USD
