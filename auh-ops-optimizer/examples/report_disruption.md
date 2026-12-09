# AUH operations optimizer: disruption scenario

Synthetic data: flights, stands and times are generated, not a real schedule.

## What happened

- Arrival runway 31L closed 07:10-07:35 for a runway inspection.
- North pier: 2 of 3 tugs unserviceable 06:30-09:30.
- EY935 from LHR (A380) ETA 07:22 with only 14 min holding fuel: hold or divert?
- EY326 from SYD (B78X) is 25 min late (ETA 07:21).
- EY163 from MAD (B78X) is 21 min late (ETA 07:09).
- EY328 from MAD (A320) is 16 min late (ETA 06:56).
- EY670 from DAC (B78X) is 31 min late (ETA 07:27).

32 arrivals and 38 departures between 06:00 and 11:00, 32 stands in 4 zones, 10 tugs.

## Results

| | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| **Total cost** | **$214,580** | **$157,235** | **$160,035** |
| Saving vs Greedy FCFS | - | $57,345 (27%) | $54,545 (25%) |
| Delay minutes (x $75) | 468 = $35,100 | 519 = $38,925 | 513 = $38,475 |
| Diversions | 2 = $163,250 | 1 = $103,750 | 1 = $103,750 |
| Airborne holding | 238 min = $14,340 | 242 min = $13,290 | 242 min = $13,760 |
| Runway queue, engines on | 14 min = $240 | 1 min = $20 | 0 min = $0 |
| CTOT slots missed | 0 = $0 | 0 = $0 | 0 = $0 |
| Stand changes | 4 = $1,600 | 3 = $1,200 | 10 = $4,000 |
| Tugs borrowed across zones | 1 = $50 | 1 = $50 | 1 = $50 |
| Departures within 15 min of STD | 92% | 92% | 95% |
| Worst flight delay | 51 min (EY670) | 47 min (EY670) | 52 min (EY326) |
| Worst zone, average delay | Central pier 9.5 min | South pier 11.2 min | South pier 7.4 min |
| Solver | heuristic, 0.0s | FEASIBLE, 30.0s | FEASIBLE, 90.1s |

## Delay by zone (is any area stripped to serve another?)

Average delay per flight planned in the zone (minutes), then worst flight, then flights over 30 minutes late.

| Zone | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| North pier | 4.4 avg / 47 max / 1 over 30 | 5.3 avg / 47 max / 1 over 30 | 7.3 avg / 51 max / 2 over 30 |
| Central pier | 9.5 avg / 51 max / 2 over 30 | 4.0 avg / 28 max / 0 over 30 | 7.3 avg / 52 max / 2 over 30 |
| South pier | 8.3 avg / 45 max / 2 over 30 | 11.2 avg / 45 max / 2 over 30 | 7.4 avg / 27 max / 0 over 30 |
| Remote apron | 4.8 avg / 20 max / 0 over 30 | 9.2 avg / 47 max / 2 over 30 | 7.4 avg / 43 max / 1 over 30 |

- Greedy FCFS tug loans: Central pier to North pier: 1
- OR: lowest cost tug loans: Central pier to North pier: 1
- OR: balanced tug loans: Central pier to North pier: 1

## Dispatch decisions for disrupted arrivals

| Flight | Type | ETA | Fuel to hold | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---|---|---:|---|---|---|
| EY160 MNL | A320 | 06:24 | 32 min | land 06:24, hold 0, stand R5 | land 06:26, hold 2, stand R5 | land 06:24, hold 0, stand R5 |
| EY946 DAC | B77W | 06:24 | 40 min | land 06:26, hold 2, stand C3 | land 06:24, hold 0, stand C3 | land 06:26, hold 2, stand C3 |
| EY699 PVG | A321 | 06:54 | 33 min | land 06:54, hold 0, stand R6 | land 07:00, hold 6, stand R6 | land 06:54, hold 0, stand R6 |
| EY506 ZRH | B78X | 06:54 | 33 min | land 06:56, hold 2, stand C5 | land 06:54, hold 0, stand C5 | land 06:58, hold 4, stand C5 |
| EY328 MAD | A320 | 06:56 | 31 min | land 06:58, hold 2, stand R7 | land 06:56, hold 0, stand R7 | land 06:56, hold 0, stand R7 |
| EY396 MAN | B78X | 06:57 | 27 min | land 07:00, hold 3, stand C4 | land 07:02, hold 5, stand C4 | land 07:02, hold 5, stand S2 (was C4) |
| EY529 MUC | B77W | 06:58 | 33 min | land 07:02, hold 4, stand N1 | land 06:58, hold 0, stand N1 | land 07:00, hold 2, stand N1 |
| EY163 MAD | B78X | 07:09 | 28 min | land 07:35, hold 26, stand N4 | land 07:35, hold 26, stand N4 | land 07:35, hold 26, stand R4 (was N4) |
| EY220 JNB | B789 | 07:11 | 33 min | land 07:37, hold 26, stand C6 | land 07:39, hold 28, stand C6 | land 07:39, hold 28, stand S4 (was C6) |
| EY653 MAN | A320 | 07:12 | 25 min | **DIVERT** | land 07:37, hold 25, stand S7 | land 07:37, hold 25, stand S7 |
| EY415 FCO | A320 | 07:19 | 30 min | land 07:39, hold 20, stand S5 | land 07:47, hold 28, stand S5 | land 07:43, hold 24, stand S5 |
| EY326 SYD | B78X | 07:21 | 37 min | land 07:41, hold 20, stand S2 | land 07:41, hold 20, stand S2 | land 07:47, hold 26, stand C6 (was S2) |
| EY935 LHR | A388 | 07:22 | 14 min | **DIVERT** | **DIVERT** | **DIVERT** |
| EY285 CMB | B789 | 07:23 | 30 min | land 07:43, hold 20, stand R1 | land 07:43, hold 20, stand R1 | land 07:41, hold 18, stand R1 |
| EY695 JFK | B78X | 07:24 | 25 min | land 07:45, hold 21, stand S4 | land 07:49, hold 25, stand S4 | land 07:49, hold 25, stand N4 (was S4) |
| EY670 DAC | B78X | 07:27 | 35 min | land 07:47, hold 20, stand C1 | land 07:45, hold 18, stand R4 (was C1) | land 07:45, hold 18, stand N2 (was C1) |
| EY954 ICN | B78X | 07:33 | 40 min | land 07:49, hold 16, stand R2 | land 07:53, hold 20, stand R2 | land 07:51, hold 18, stand R2 |
| EY754 PVG | B789 | 07:41 | 38 min | land 07:51, hold 10, stand S1 | land 07:55, hold 14, stand S1 | land 07:55, hold 14, stand S1 |
| EY481 DEL | B789 | 07:48 | 34 min | land 07:53, hold 5, stand R4 | land 07:51, hold 3, stand N2 (was R4) | land 07:53, hold 5, stand C4 (was R4) |
| EY161 RUH | B789 | 08:39 | 32 min | land 08:39, hold 0, stand C5 (was S2) | land 08:41, hold 2, stand C6 (was S2) | land 08:41, hold 2, stand C5 (was S2) |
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
| EY174 | ICN | A321 | T06 | R8 | 06:23 | 06:23 | 06:24 | Remote apron | 06:44 | 1 | - |
| EY940 | VIE | A320 | T07 | R6 | 06:23 | 06:23 | 06:26 | Remote apron | 06:46 | 3 | 06:49 kept |
| EY648 | MEL | B789 | T08 | N4 | 06:24 | 06:24 | 06:26 | North pier | 06:42 | 2 | - |
| EY196 | SYD | A388 | T09 | N1 | 06:29 | 06:29 | 06:32 | Central pier (loan) | 06:50 | 3 | - |
| EY474 | MUC | B789 | T10 | C2 | 06:30 | 06:30 | 06:30 | Central pier | 06:48 | 0 | 06:48 kept |
| EY696 | KTM | B789 | T11 | C5 | 06:34 | 06:34 | 06:35 | Central pier | 06:53 | 1 | - |
| EY159 | CAI | B77W | T12 | N5 | 06:36 | 06:36 | 06:38 | North pier | 06:55 | 2 | - |
| EY619 | ZRH | A35K | T13 | C4 | 06:53 | 06:53 | 06:53 | Central pier | 07:11 | 0 | 07:11 kept |
| EY319 | SYD | B789 | T14 | C6 | 07:00 | 07:00 | 07:00 | Central pier | 07:18 | 0 | - |
| EY138 | KUL | B789 | T15 | S4 | 07:01 | 07:01 | 07:01 | South pier | 07:21 | 0 | - |
| EY188 | KUL | B789 | T16 | R3 | 07:01 | 07:01 | 07:01 | Remote apron | 07:23 | 0 | - |
| EY544 | MUC | A320 | T17 | S5 | 07:06 | 07:06 | 07:07 | South pier | 07:25 | 1 | 07:26 kept |
| EY528 | KTM | B789 | T18 | R1 | 07:11 | 07:11 | 07:11 | Remote apron | 07:33 | 0 | - |
| EY171 | KUL | B77W | T19 | R2 | 07:18 | 07:18 | 07:18 | Remote apron | 07:41 | 0 | - |
| EY346 | DEL | A35K | T20 | S1 | 07:22 | 07:22 | 07:23 | South pier | 07:43 | 1 | - |
| EY192 | NBO | B77W | T21 | R4 | 07:26 | 07:26 | 07:26 | Remote apron | 07:49 | 0 | - |
| EY664 | MNL | B77W | T22 | S3 | 07:31 | 07:31 | 07:31 | South pier | 07:52 | 0 | - |
| EY745 | JFK | A320 | T24 | R7 | 07:47 | 07:47 | 07:47 | Remote apron | 08:07 | 0 | - |
| EY226 | MNL | B789 | T23 | N3 | 08:14 | 08:14 | 08:14 | North pier | 08:30 | 0 | - |
| EY673 | FCO | A320 | T30 | S5 | 08:24 | 08:24 | 08:35 | South pier | 08:53 | 11 | 08:48 kept |
| EY236 | COK | B78X | T28 | N2 | 08:31 | 08:31 | 09:15 | North pier | 09:31 | 42 | - |
| EY147 | NBO | B78X | T27 | C6 | 08:32 | 08:32 | 09:15 | Central pier | 09:33 | 41 | - |
| EY690 | BOM | B78X | T25 | R4 | 08:48 | 08:48 | 09:01 | Remote apron | 09:23 | 19 | - |
| EY150 | DAC | B78X | T26 | C5 | 08:51 | 08:51 | 08:51 | Central pier | 09:09 | 0 | - |
| EY205 | FCO | B789 | T32 | R1 | 08:57 | 08:57 | 09:03 | Remote apron | 09:25 | 6 | 09:20 kept |
| EY684 | SIN | B789 | T29 | S4 | 08:58 | 08:58 | 09:01 | South pier | 09:21 | 5 | - |
| EY292 | CAI | B789 | T33 | S1 | 09:29 | 09:29 | 09:29 | South pier | 09:49 | 0 | - |
| EY798 | LHR | A388 | T31 | - | 09:30 | 09:30 | inbound diverted | - | - | - | - |
| EY199 | MUC | B789 | T34 | C4 | 09:36 | 09:36 | 09:38 | Central pier | 09:56 | 0 | 10:01 kept |
| EY537 | CDG | A320 | T38 | R7 | 09:46 | 09:46 | 09:46 | Remote apron | 10:06 | 0 | 10:10 kept |
| EY608 | NRT | B789 | T37 | C1 | 10:03 | 10:03 | 10:03 | Central pier | 10:21 | 0 | - |
| EY677 | CAI | B77W | T35 | N3 | 10:09 | 10:09 | 10:09 | North pier | 10:26 | 0 | - |
| EY733 | COK | B789 | T36 | C5 | 10:28 | 10:28 | 10:28 | Central pier | 10:46 | 0 | - |

## Cost assumptions

- Delay: **$75 per minute** (given). Departures: take-off delay against schedule; arrivals: on-block delay.
- Diversion: $30,000 + $100 per seat + 180 delay minutes; plus 150 more if the aircraft had an onward rotation.
- Missed CTOT: 45 delay minutes. Stand change: $400. Tug loan: $50.
- Holding and runway-queue fuel per minute by aircraft type (see `auh_ops/airport.py` and `config.py`).
- Balanced mode: every zone keeps 1 tug for itself, and up to 3% extra cost is accepted to lower the worst zone's average delay.

## Solver notes

- OR: lowest cost: cost stage: FEASIBLE, 157,235 USD (lower bound 139,880)
- OR: balanced: cost stage: FEASIBLE, 157,350 USD (lower bound 139,730)
- OR: balanced: fairness stage: FEASIBLE, worst zone average 7.4 min, worst flight 52 min, cost budget 162,070 USD
- OR: balanced: final cost stage: FEASIBLE, 160,035 USD

## Published plan applied first

Source: `network-recovery`, generated 2026-01-15T01:40:00Z. 32 NONE, 4 RETIME, 1 SWAP, 1 CANCEL.

| Flight | Action | STD | TOBT | Tail / type | Note |
|---|---|---|---|---|---|
| EY159 CAI | SWAP | 06:36 | 06:36 | T12 B77W -> T90 B789 | T12 AOG (hydraulic leak). Spare B789 T90 towed to stand N5. |
| EY544 MUC | RETIME | 07:06 | 07:20 | T17 | Catering late. TOBT later than the CTOT window allows; slot revision requested. |
| EY171 KUL | RETIME | 07:18 | 07:30 | T19 | Crew reporting late after a hotel transport delay. |
| EY236 COK | RETIME | 08:31 | 09:00 | T28 | Inbound EY670 from DAC 31 min late: TOBT set to its earliest turnaround. |
| EY147 NBO | RETIME | 08:32 | 08:50 | T27 | Inbound EY326 from SYD 25 min late: TOBT set to its earliest turnaround. |
| EY690 BOM | CANCEL | 08:48 | - | - | Inbound EY163 late; crew would exceed duty limits. Passengers rebooked by network recovery. |

### Raw schedule vs published plan, per method

| | Greedy FCFS: raw | plan | change | OR: lowest cost: raw | plan | change | OR: balanced: raw | plan | change |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Total cost | $214,580 | $218,640 | +$4,060 | $157,235 | $160,980 | +$3,745 | $160,035 | $162,535 | +$2,500 |
| Diversions | 2 | 2 | 0 | 1 | 1 | 0 | 1 | 1 | 0 |
| Delay minutes | 468 | 477 | +9 | 519 | 525 | +6 | 513 | 534 | +21 |
| Missed CTOTs | 0 | 1 | +1 | 0 | 1 | +1 | 0 | 1 | +1 |
| Worst zone, average delay (min) | 9.5 | 9.5 | 0 | 11.2 | 12.4 | +1.2 | 7.4 | 7.8 | +0.4 |
| North pier, average delay (min) | 4.4 | 3.8 | -0.6 | 5.3 | 3.3 | -2.0 | 7.3 | 7.8 | +0.5 |
| Central pier, average delay (min) | 9.5 | 9.5 | 0 | 4.0 | 8.1 | +4.1 | 7.3 | 7.7 | +0.4 |
| South pier, average delay (min) | 8.3 | 9.0 | +0.7 | 11.2 | 12.4 | +1.2 | 7.4 | 7.8 | +0.4 |
| Remote apron, average delay (min) | 4.8 | 5.5 | +0.7 | 9.2 | 6.8 | -2.4 | 7.4 | 7.7 | +0.3 |
| Worst single flight delay (min) | 51 | 51 | 0 | 47 | 49 | +2 | 52 | 47 | -5 |
| Departures operated | 37 | 36 | -1 | 37 | 36 | -1 | 37 | 36 | -1 |
| Average TSAT after TOBT (min) | 3.2 | 1.5 | -1.7 | 3.8 | 2.0 | -1.8 | 3.7 | 2.3 | -1.4 |
| Departures whose TSAT moved | - | 2 of 36 | mean +0.7 min | - | 10 of 36 | mean +0.7 min | - | 16 of 36 | mean +0.9 min |

- Raw: the three methods start from the raw schedule (earliest off-block = STD).
- Plan: they start from the published plan (earliest off-block = TOBT; swapped tails and types; cancelled departures removed, their aircraft stay on stand).
- Delay is still measured against the schedule (STD/STA), so a retime counts as delay. The cost of a cancellation itself (passengers rebooked) belongs to the network-recovery tool and is not counted here.
- CTOTs are the original slots: this model does not request new ones.

### TSAT and CTOT per departure that changed

Departures with a plan action first, then any other whose TSAT or CTOT outcome differs between the two runs of a method (small shifts there are the solver re-balancing the bank, or its time limit).

| Flight | Action | STD | TOBT | CTOT | Greedy FCFS: TSAT raw -> plan | OR: lowest cost: TSAT raw -> plan | OR: balanced: TSAT raw -> plan |
|---|---|---|---|---|---|---|---|
| EY159 CAI | SWAP | 06:36 | 06:36 | - | 06:36 -> 06:36 | 06:36 -> 06:39, +3 | 06:38 -> 06:36, -2 |
| EY544 MUC | RETIME | 07:06 | 07:20 | 07:26 | 07:06 -> 07:20, +14 (CTOT kept -> missed) | 07:07 -> 07:20, +13 (CTOT kept -> missed) | 07:07 -> 07:20, +13 (CTOT kept -> missed) |
| EY171 KUL | RETIME | 07:18 | 07:30 | - | 07:18 -> 07:30, +12 | 07:18 -> 07:31, +13 | 07:18 -> 07:31, +13 |
| EY236 COK | RETIME | 08:31 | 09:00 | - | 09:15 -> 09:15 | 09:11 -> 09:11 | 09:15 -> 09:09, -6 |
| EY147 NBO | RETIME | 08:32 | 08:50 | - | 09:08 -> 09:08 | 09:08 -> 09:12, +4 | 09:15 -> 09:10, -5 |
| EY690 BOM | CANCEL | 08:48 | - | - | 09:05 -> - | 09:05 -> - | 09:01 -> - |
| EY149 JNB | NONE | 06:22 | 06:22 | - | 06:22 -> 06:22 | 06:22 -> 06:24, +2 | 06:22 -> 06:22 |
| EY174 ICN | NONE | 06:23 | 06:23 | - | 06:23 -> 06:23 | 06:26 -> 06:26 | 06:24 -> 06:26, +2 |
| EY940 VIE | NONE | 06:23 | 06:23 | 06:49 | 06:23 -> 06:23 (CTOT kept -> kept) | 06:24 -> 06:24 (CTOT kept -> kept) | 06:26 -> 06:24, -2 (CTOT kept -> kept) |
| EY648 MEL | NONE | 06:24 | 06:24 | - | 06:24 -> 06:24 | 06:26 -> 06:24, -2 | 06:26 -> 06:26 |
| EY196 SYD | NONE | 06:29 | 06:29 | - | 06:33 -> 06:33 | 06:32 -> 06:32 | 06:32 -> 06:30, -2 |
| EY474 MUC | NONE | 06:30 | 06:30 | 06:48 | 06:30 -> 06:30 (CTOT kept -> kept) | 06:30 -> 06:30 (CTOT kept -> kept) | 06:30 -> 06:36, +6 (CTOT kept -> kept) |
| EY696 KTM | NONE | 06:34 | 06:34 | - | 06:34 -> 06:34 | 06:37 -> 06:35, -2 | 06:35 -> 06:38, +3 |
| EY346 DEL | NONE | 07:22 | 07:22 | - | 07:22 -> 07:22 | 07:23 -> 07:22, -1 | 07:23 -> 07:22, -1 |
| EY673 FCO | NONE | 08:24 | 08:24 | 08:48 | 08:31 -> 08:31 (CTOT kept -> kept) | 08:39 -> 08:39 (CTOT kept -> kept) | 08:35 -> 08:42, +7 (CTOT kept -> kept) |
| EY205 FCO | NONE | 08:57 | 08:57 | 09:20 | 09:04 -> 09:04 (CTOT kept -> kept) | 09:04 -> 09:02, -2 (CTOT kept -> kept) | 09:03 -> 09:06, +3 (CTOT kept -> kept) |
| EY684 SIN | NONE | 08:58 | 08:58 | - | 09:00 -> 09:00 | 09:02 -> 09:02 | 09:01 -> 09:04, +3 |
| EY199 MUC | NONE | 09:36 | 09:36 | 10:01 | 09:36 -> 09:36 (CTOT kept -> kept) | 09:40 -> 09:36, -4 (CTOT kept -> kept) | 09:38 -> 09:36, -2 (CTOT kept -> kept) |
| EY733 COK | NONE | 10:28 | 10:28 | - | 10:28 -> 10:28 | 10:29 -> 10:29 | 10:28 -> 10:31, +3 |
