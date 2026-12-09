# AUH operations optimizer: baseline scenario

Synthetic data: flights, stands and times are generated, not a real schedule.

## What happened

- Planned morning bank, no disruption.

32 arrivals and 38 departures between 06:00 and 11:00, 32 stands in 4 zones, 10 tugs.

## Results

| | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| **Total cost** | **$5,460** | **$4,515** | **$4,635** |
| Saving vs Greedy FCFS | - | $945 (17%) | $825 (15%) |
| Delay minutes (x $75) | 45 = $3,375 | 44 = $3,300 | 44 = $3,300 |
| Diversions | 0 = $0 | 0 = $0 | 0 = $0 |
| Airborne holding | 26 min = $1,745 | 26 min = $1,215 | 26 min = $1,335 |
| Runway queue, engines on | 19 min = $340 | 0 min = $0 | 0 min = $0 |
| CTOT slots missed | 0 = $0 | 0 = $0 | 0 = $0 |
| Stand changes | 0 = $0 | 0 = $0 | 0 = $0 |
| Tugs borrowed across zones | 0 = $0 | 0 = $0 | 0 = $0 |
| Departures within 15 min of STD | 100% | 100% | 100% |
| Worst flight delay | 6 min (SX529) | 10 min (SX699) | 7 min (SX396) |
| Worst zone, average delay | Central pier 1.0 min | Remote apron 1.0 min | South pier 0.8 min |
| Solver | heuristic, 0.0s | OPTIMAL, 1.2s | OPTIMAL, 7.0s |

## Delay by zone (is any area stripped to serve another?)

Average delay per flight planned in the zone (minutes), then worst flight, then flights over 30 minutes late.

| Zone | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| North pier | 0.7 avg / 6 max / 0 over 30 | 0.4 avg / 3 max / 0 over 30 | 0.4 avg / 3 max / 0 over 30 |
| Central pier | 1.0 avg / 5 max / 0 over 30 | 0.6 avg / 6 max / 0 over 30 | 0.6 avg / 7 max / 0 over 30 |
| South pier | 0.5 avg / 2 max / 0 over 30 | 0.5 avg / 2 max / 0 over 30 | 0.8 avg / 6 max / 0 over 30 |
| Remote apron | 0.3 avg / 3 max / 0 over 30 | 1.0 avg / 10 max / 0 over 30 | 0.8 avg / 6 max / 0 over 30 |


## Dispatch decisions for disrupted arrivals

| Flight | Type | ETA | Fuel to hold | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---|---|---:|---|---|---|
| SX160 MNL | A320 | 06:24 | 32 min | land 06:24, hold 0, stand R5 | land 06:26, hold 2, stand R5 | land 06:26, hold 2, stand R5 |
| SX946 DAC | B77W | 06:24 | 40 min | land 06:26, hold 2, stand C3 | land 06:24, hold 0, stand C3 | land 06:24, hold 0, stand C3 |
| SX163 MAD | B78X | 06:48 | 28 min | land 06:49, hold 1, stand N4 | land 06:49, hold 1, stand N4 | land 06:49, hold 1, stand N4 |
| SX699 PVG | A321 | 06:54 | 33 min | land 06:54, hold 0, stand R6 | land 07:04, hold 10, stand R6 | land 07:00, hold 6, stand R6 |
| SX506 ZRH | B78X | 06:54 | 33 min | land 06:56, hold 2, stand C5 | land 06:54, hold 0, stand C5 | land 06:54, hold 0, stand C5 |
| SX326 SYD | B78X | 06:56 | 37 min | land 06:58, hold 2, stand S2 | land 06:56, hold 0, stand S2 | land 07:02, hold 6, stand S2 |
| SX670 DAC | B78X | 06:56 | 35 min | land 07:00, hold 4, stand C1 | land 07:02, hold 6, stand C1 | land 06:56, hold 0, stand C1 |
| SX396 MAN | B78X | 06:57 | 27 min | land 07:02, hold 5, stand C4 | land 07:00, hold 3, stand C4 | land 07:04, hold 7, stand C4 |
| SX529 MUC | B77W | 06:58 | 33 min | land 07:04, hold 6, stand N1 | land 06:58, hold 0, stand N1 | land 06:58, hold 0, stand N1 |
| SX653 MAN | A320 | 07:12 | 25 min | land 07:13, hold 1, stand S7 | land 07:13, hold 1, stand S7 | land 07:13, hold 1, stand S7 |
| SX935 LHR | A388 | 07:16 | 31 min | land 07:16, hold 0, stand N2 | land 07:16, hold 0, stand N2 | land 07:16, hold 0, stand N2 |
| SX695 JFK | B78X | 07:24 | 25 min | land 07:25, hold 1, stand S4 | land 07:25, hold 1, stand S4 | land 07:25, hold 1, stand S4 |
| SX644 SIN | A320 | 08:39 | 31 min | land 08:41, hold 2, stand R7 | land 08:41, hold 2, stand R7 | land 08:41, hold 2, stand R7 |

## Departure plan: OR: balanced

TOBT is the earliest off-block (the published plan's target, else STD). TSAT is the off-block time the solver gives each flight, never before TOBT. Delay is take-off delay against the schedule.

| Flight | Dest | Type | Tail | Stand | STD | TOBT | TSAT | Tug from | Take-off | Delay | CTOT |
|---|---|---|---|---|---|---|---|---|---|---:|---|
| SX431 | MUC | B77W | T01 | N3 | 06:10 | 06:10 | 06:10 | North pier | 06:27 | 0 | 06:28 kept |
| SX254 | KUL | B78X | T02 | N6 | 06:16 | 06:16 | 06:16 | North pier | 06:32 | 0 | - |
| SX504 | ZRH | B78X | T03 | C3 | 06:17 | 06:17 | 06:17 | Central pier | 06:35 | 0 | 06:39 kept |
| SX766 | MEL | A388 | T04 | N2 | 06:18 | 06:18 | 06:19 | North pier | 06:37 | 1 | - |
| SX149 | JNB | A320 | T05 | S6 | 06:22 | 06:22 | 06:22 | South pier | 06:40 | 0 | - |
| SX174 | ICN | A321 | T06 | R8 | 06:23 | 06:23 | 06:24 | Remote apron | 06:44 | 1 | - |
| SX940 | VIE | A320 | T07 | R6 | 06:23 | 06:23 | 06:26 | Remote apron | 06:46 | 3 | 06:49 kept |
| SX648 | MEL | B789 | T08 | N4 | 06:24 | 06:24 | 06:26 | North pier | 06:42 | 2 | - |
| SX196 | SYD | A388 | T09 | N1 | 06:29 | 06:29 | 06:32 | North pier | 06:50 | 3 | - |
| SX474 | MUC | B789 | T10 | C2 | 06:30 | 06:30 | 06:30 | Central pier | 06:48 | 0 | 06:48 kept |
| SX696 | KTM | B789 | T11 | C5 | 06:34 | 06:34 | 06:37 | Central pier | 06:55 | 3 | - |
| SX159 | CAI | B77W | T12 | N5 | 06:36 | 06:36 | 06:36 | North pier | 06:53 | 0 | - |
| SX619 | ZRH | A35K | T13 | C4 | 06:53 | 06:53 | 06:53 | Central pier | 07:11 | 0 | 07:11 kept |
| SX319 | SYD | B789 | T14 | C6 | 07:00 | 07:00 | 07:00 | Central pier | 07:18 | 0 | - |
| SX138 | KUL | B789 | T15 | S4 | 07:01 | 07:01 | 07:01 | South pier | 07:21 | 0 | - |
| SX188 | KUL | B789 | T16 | R3 | 07:01 | 07:01 | 07:01 | Remote apron | 07:23 | 0 | - |
| SX544 | MUC | A320 | T17 | S5 | 07:06 | 07:06 | 07:07 | South pier | 07:25 | 1 | 07:26 kept |
| SX528 | KTM | B789 | T18 | R1 | 07:11 | 07:11 | 07:11 | Remote apron | 07:33 | 0 | - |
| SX171 | KUL | B77W | T19 | R2 | 07:18 | 07:18 | 07:18 | Remote apron | 07:41 | 0 | - |
| SX346 | DEL | A35K | T20 | S1 | 07:22 | 07:22 | 07:23 | South pier | 07:43 | 1 | - |
| SX192 | NBO | B77W | T21 | R4 | 07:26 | 07:26 | 07:26 | Remote apron | 07:49 | 0 | - |
| SX664 | MNL | B77W | T22 | S3 | 07:31 | 07:31 | 07:31 | South pier | 07:52 | 0 | - |
| SX745 | JFK | A320 | T24 | R7 | 07:47 | 07:47 | 07:47 | Remote apron | 08:07 | 0 | - |
| SX226 | MNL | B789 | T23 | N3 | 08:14 | 08:14 | 08:14 | North pier | 08:30 | 0 | - |
| SX673 | FCO | A320 | T30 | S5 | 08:24 | 08:24 | 08:25 | South pier | 08:43 | 1 | 08:48 kept |
| SX236 | COK | B78X | T28 | C1 | 08:31 | 08:31 | 08:31 | Central pier | 08:49 | 0 | - |
| SX147 | NBO | B78X | T27 | S2 | 08:32 | 08:32 | 08:32 | South pier | 08:52 | 0 | - |
| SX690 | BOM | B78X | T25 | N4 | 08:48 | 08:48 | 08:48 | North pier | 09:04 | 0 | - |
| SX150 | DAC | B78X | T26 | C5 | 08:51 | 08:51 | 08:51 | Central pier | 09:09 | 0 | - |
| SX205 | FCO | B789 | T32 | R1 | 08:57 | 08:57 | 08:57 | Remote apron | 09:19 | 0 | 09:20 kept |
| SX684 | SIN | B789 | T29 | C6 | 08:58 | 08:58 | 08:58 | Central pier | 09:16 | 0 | - |
| SX292 | CAI | B789 | T33 | S1 | 09:29 | 09:29 | 09:31 | South pier | 09:51 | 2 | - |
| SX798 | LHR | A388 | T31 | N2 | 09:30 | 09:30 | 09:30 | North pier | 09:48 | 0 | 09:48 kept |
| SX199 | MUC | B789 | T34 | R4 | 09:36 | 09:36 | 09:36 | Remote apron | 09:58 | 0 | 10:01 kept |
| SX537 | CDG | A320 | T38 | R7 | 09:46 | 09:46 | 09:46 | Remote apron | 10:06 | 0 | 10:10 kept |
| SX608 | NRT | B789 | T37 | C1 | 10:03 | 10:03 | 10:03 | Central pier | 10:21 | 0 | - |
| SX677 | CAI | B77W | T35 | N3 | 10:09 | 10:09 | 10:09 | North pier | 10:26 | 0 | - |
| SX733 | COK | B789 | T36 | S2 | 10:28 | 10:28 | 10:28 | South pier | 10:48 | 0 | - |

## Cost assumptions

- Delay: **$75 per minute** (given). Departures: take-off delay against schedule; arrivals: on-block delay.
- Diversion: $30,000 + $100 per seat + 180 delay minutes; plus 150 more if the aircraft had an onward rotation.
- Missed CTOT: 45 delay minutes. Stand change: $400. Tug loan: $50.
- Holding and runway-queue fuel per minute by aircraft type (see `auh_ops/airport.py` and `config.py`).
- Balanced mode: every zone keeps 1 tug for itself, and up to 3% extra cost is accepted to lower the worst zone's average delay.

## Solver notes

- OR: lowest cost: cost stage: OPTIMAL, 4,515 USD (lower bound 4,515)
- OR: balanced: cost stage: OPTIMAL, 4,515 USD (lower bound 4,515)
- OR: balanced: fairness stage: OPTIMAL, worst zone average 0.8 min, worst flight 7 min, cost budget 4,650 USD
- OR: balanced: final cost stage: OPTIMAL, 4,635 USD
