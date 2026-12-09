# AUH operations optimizer (prototype)

One operations-research model that plans **pushback, ground resources and dispatch recovery together**, so that no part of the airport is optimised at the expense of another. It runs on **synthetic** Abu Dhabi (AUH) hub data with Etihad-style fleet and banks. Flight numbers (made-up `SX` numbers), stands and times are generated: none of it is a real schedule, and by default none of it is the real airport layout. The one exception is opt-in: `--airport aip` uses the real stand layout from the public UAE AIP (see [Real AUH stands](#real-auh-stands---airport-aip)).

Every delay minute costs **$75**. All other cost assumptions are in [`auh_ops/config.py`](auh_ops/config.py).

## What it decides

| Area | Decisions |
|---|---|
| Dispatch / recovery | For each inbound: land now, hold (within its fuel), or divert. Landing sequence on the arrival runway, with wake separation. |
| Ground resources | Stand for each arrival (size-compatible), and which zone's tug pushes each departure, including loans between zones. |
| Pushback | TSAT (off-block time) for each departure, take-off slot on the departure runway, and whether to keep or miss each CTOT. |

All three are solved in **one CP-SAT model** (Google OR-Tools). They share the runways, the 32 stands and the tug pools. Hard rules are never traded away: turnaround times, runway separation, holding fuel, stand sizes and tug capacity.

## Three methods compared

1. **Greedy FCFS.** A siloed operation without a solver: arrivals land first come, first served, departures grab the nearest free tug from any zone, and nobody is held at the gate.
2. **OR: lowest cost.** The cheapest plan overall.
3. **OR: balanced.** Your requirement that no area is stripped to serve another:
   - every zone always keeps 1 tug for its own flights;
   - within 3% extra cost, minimise the **worst zone's average delay**, then the worst single flight;
   - then minimise cost again at that fairness level.

An independent validator re-checks every plan against every hard constraint. One evaluator prices all three methods the same way, and tests check that it matches the solver's objective to the dollar, even for a plan the solver has not finished improving.

## Results on the disruption scenario

Events: arrival runway closed 07:10–07:35; 2 of 3 North-pier tugs out 06:30–09:30; four late inbounds; an A380 from LHR with only 14 minutes of holding fuel. Totals for 32 arrivals and 38 departures (full report: [`examples/report_disruption.md`](examples/report_disruption.md)):

| | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| **Total cost** | **$214,580** | **$156,615** | **$158,125** |
| Saving vs greedy | - | $57,965 (27%) | $56,455 (26%) |
| Diversions | 2 | 1 | 1 |
| Delay minutes | 468 | 517 | 521 |
| Missed CTOTs | 0 | 0 | 0 |
| Worst zone, average delay | 9.5 min | 11.2 min | **7.5 min** |
| North / Central / South / Remote avg delay | 4.4 / 9.5 / 8.3 / 4.8 | 5.0 / 9.1 / 11.2 / 4.6 | **7.4 / 7.4 / 7.5 / 7.4** |

What this shows:

- **Dispatch.** When the runway reopens at 07:35, three aircraft are at minimum fuel by 07:37, so one diversion is unavoidable. The A380 needs 3 minutes of wake separation behind it. Landing it first would push the other two past their fuel limits, so both would have to divert. FCFS lands in ETA order and ends with **two diversions**. The solver diverts one aircraft early (no holding fuel burned) and lands the other two. That decision is most of the $58k saving.
- **No stripping.** The lowest-cost plan leaves South pier at 11.2 minutes average delay and Central pier at 9.1, while the remote apron gets 4.6. The balanced plan brings **all four zones to 7.4–7.5 minutes for $1,510 (1.0%) more**. That is the "price of fairness", and the fairness budget in `config.py` lets you set how much you will pay for it.
- The OR plans have more delay minutes than greedy but cost less, because a diversion costs far more than tens of minutes of delay.

On the undisrupted baseline the solver saves 15–17% against FCFS ($825–945). It does this by ordering landings so the aircraft that burn least hold longest, and by holding departures at the gate instead of queueing at the runway with engines running.

### With the published day plan applied first

Same scenario, started from [`examples/published_plan.json`](examples/published_plan.json) (4 RETIME, 1 SWAP, 1 CANCEL; full comparison at the end of [`examples/report_disruption.md`](examples/report_disruption.md), dashboard in [`examples/dashboard_disruption.html`](examples/dashboard_disruption.html)):

| Raw schedule → published plan | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| Total cost | $214,580 → $218,640 (+$4,060) | $156,615 → $160,755 (+$4,140) | $158,125 → $163,195 (+$5,070) |
| Diversions | 2 → 2 | 1 → 1 | 1 → 1 |
| Missed CTOTs | 0 → 1 | 0 → 1 | 0 → 1 |
| Worst zone, average delay | 9.5 → 9.5 min | 11.2 → 12.4 min | **7.5 → 7.7 min** |
| Average TSAT after TOBT | 3.2 → 1.5 min | 3.7 → 2.1 min | 3.8 → 2.4 min |

- The retimes add 5–9 delay minutes, depending on the method. SX544's new TOBT (07:20) cannot reach its 07:26 CTOT (South pier: 5 min push and 13 min taxi), so every method misses that one slot ($3,375). No method can avoid it. The fix is a new slot, which is the network tool's job.
- Because the plan's TOBTs already allow for the late inbounds, the hub holds departures at the gate for about half as long beyond their target (TSAT minus TOBT).
- Balanced mode still keeps every zone at 7.5–7.7 minutes with the plan applied. The lowest-cost plan's worst zone gets worse (South pier, 12.4 minutes).
- The plan's cancellation has no cost here: rebooking its passengers is counted by the network-recovery tool.

Without `--deterministic`, numbers vary slightly between runs because the solver stops on a wall-clock limit. The disruption plans are good but not proven optimal: the report shows each solver lower bound.

## Run it

```bash
cd auh-ops-optimizer
pip install -r requirements.txt
python -m auh_ops --scenario disruption          # about 2 minutes
python -m auh_ops --scenario baseline
python -m auh_ops --scenario disruption --deterministic --time-limit 30   # identical results every run, slower
python -m auh_ops --scenario disruption --workers 4 --html out/dashboard.html   # plus a shareable HTML dashboard
python -m auh_ops --scenario disruption --plan examples/published_plan.json --html out/dashboard.html   # start from a published day plan
python -m auh_ops --from-plan examples/from_plan_example.json --workers 4 --html out/dashboard.html   # build the day from a plan
python -m auh_ops --from-plan examples/from_plan_example.json --airport aip   # the same day on the real AUH stands
python -m pytest -q
```

Output goes to `out/`: a Markdown report and a CSV plan per method. Options: `--seed` (different synthetic day), `--time-limit` (seconds per solver stage), `--workers`, `--html PATH` (dashboard), `--plan JSON` (published day plan mapped onto a built-in scenario, below), `--from-plan JSON` (a scenario built from the plan itself, below), `--airport synthetic|aip` (real AUH stands, with `--from-plan`).

## Starting from a published day plan

The network-recovery tool (a separate project) owns tail swaps, crew legality and the rolling re-solve. It publishes a day plan: for each departure, its new off-block target and aircraft after retimes, swaps and cancellations. With `--plan`, this package starts from that plan instead of the raw schedule, solves the three methods both ways, and compares them.

### Input format

```json
{
  "generated_at": "2026-01-15T01:40:00Z",
  "source": "network-recovery",
  "flights": [
    {"flight": "SX544", "dep": "AUH", "arr": "MUC",
     "std_utc": "2026-01-15T03:06:00Z", "tobt_utc": "2026-01-15T03:20:00Z",
     "tail": "T17", "aircraft_type": "A320", "action": "RETIME", "note": "Catering late."}
  ]
}
```

| Field | Meaning |
|---|---|
| `generated_at` | When the plan was published, ISO-8601 UTC. |
| `source` | Must be `"network-recovery"`. |
| `flights[]` | Exactly one line per departure in the scenario: no more, no fewer. |
| `flight`, `dep`, `arr`, `std_utc` | Identify the departure. They must match the scenario (`dep` is always `AUH`; `std_utc` is the scheduled off-block time). |
| `tobt_utc` | Target off-block time. It becomes the departure's earliest off-block: the TSAT is never earlier. It may not be before the STD. |
| `tail`, `aircraft_type` | The aircraft that operates the departure. They replace the scheduled ones. `aircraft_type` is one of the fleet codes in `airport.py` (A320, A321, B789, B78X, A35K, B77W, A388). |
| `action` | `NONE` (nothing changes), `RETIME` (new TOBT, same aircraft), `SWAP` (new tail, and possibly type and TOBT) or `CANCEL` (the departure is removed). |
| `note` | Optional free text, shown in the report. |

All times are UTC with an explicit `Z` or `+00:00` and fall on a whole minute. The synthetic day starts at 06:00 local, which is `2026-01-15T02:00:00Z` (AUH is UTC+4).

How the plan is applied (`load_plan` in `data.py`):

- **RETIME**: TOBT replaces STD as the earliest off-block. Delay is still measured against the STD, so a retime counts as delay. The original CTOT stays: this package does not request a new slot, so a retime past the CTOT window shows up as a missed CTOT.
- **SWAP**: the new tail and type operate the departure from the same stand. On a turnaround, the inbound leg is flown by the same new tail, because swaps move whole rotations, so the turn still waits for that inbound's on-block plus the minimum turnaround. (A spare that is already on the ground elsewhere is not modelled; a SWAP to the tail of an aircraft that terminates or is cancelled here is refused.) If the new type no longer fits the inbound's planned stand, the solver moves it to one that fits and charges the stand change. Push time, turnaround time, wake separation, seats and stand fit then follow the new type. A swap onto an aircraft that is already parked is refused if the type does not fit that stand.
- **CANCEL**: the departure is removed and never gets a TSAT. Its aircraft stays where it is: a turnaround's inbound now terminates on its stand, and an aircraft already parked keeps its stand. The cost of the cancellation itself (passengers rebooked) belongs to the network-recovery tool and is not counted here.
- A file is **refused** with a list of every problem when it is not valid JSON, has the wrong source, misses or adds a departure, lists one twice, does not match a flight's route or STD, uses a non-UTC time, an unknown type or action, a TOBT before STD, a NONE or RETIME line that changes the aircraft, a SWAP that keeps the tail, the same tail on two departures, or a SWAP to an aircraft that stays on the ground here. The CLI checks the file before it starts solving and exits with status 2.

The example [`examples/published_plan.json`](examples/published_plan.json) is synthetic. It has four RETIMEs: two rotations of late inbounds, one CTOT flight pushed past its slot, and one crew delay. It also has one SWAP onto a spare B789 and one CANCEL.

### What the comparison shows

The report (`out/report_disruption.md`) gets a section **Published plan applied first**. It lists the plan's actions, then gives each method's cost, diversions, delay minutes, missed CTOTs, zone averages, worst flight, and TSAT behaviour (average TSAT after TOBT, and how many TSATs moved) for the raw schedule and for the plan side by side, then every departure whose TSAT or CTOT outcome changed. `out/report_disruption_plan.md` is the full report for the plan run. The dashboard gets a switch between the two inputs and a comparison card at the top. Both come from one `compare()` in `compare.py`, so they agree.

## Building the day from a plan (`--from-plan`)

`--plan` maps a plan onto a built-in synthetic scenario and refuses any flight that is not in it. `--from-plan` instead builds the scenario from the plan, so the model can run whatever day the plan describes:

```bash
python -m auh_ops --from-plan PLAN.json [--workers N] [--time-limit S] [--html out/dashboard.html]
```

It takes the same file format as `--plan` (above) and writes `out/report_from_plan.md`, three `out/plan_from_plan_*.csv` files and, with `--html`, a one-view dashboard. `--scenario` and `--seed` are ignored, and `--plan` cannot be given as well. The code is in `auh_ops/from_plan.py`.

How the scenario is built:

- **Departures** come from the plan's lines with `dep` = `AUH`: flight, destination (`arr`), STD, TOBT, tail and aircraft type. The TOBT is the earliest off-block: the TSAT is never earlier, and delay is still measured against the STD, as with `--plan`.
- **Cancellations** (`CANCEL`) are removed. They are listed in the dashboard as "cancelled by network plan" and never get a TSAT.
- **Lines for other stations** (`dep` not AUH) are ignored and counted in the report.
- **Hub resources** come from the synthetic airport in `airport.py`: 32 stands in 4 zones, 10 tugs, one arrival and one departure runway. No closures, tug outages or parked aircraft. With `--airport aip`, the stands are the real AUH layout instead (below).
- **Arrivals.** A plan lists departures only, so each departure's aircraft lands on a **synthetic inbound**. It is called `<flight>-IN`, its origin is `SYN`, and it has the same tail and type. It is due on-block its type's minimum turnaround plus `FROM_PLAN_TURN_BUFFER_MIN` (15 min) before the TOBT, with `FROM_PLAN_INBOUND_HOLD_MIN` (30 min) of holding fuel. Both values are labelled assumptions in `config.py`. Where inbounds would reach the arrival runway inside each other's wake separation, the earlier ones are brought forward until they fit. The synthetic arrivals therefore never need holding fuel on their own and cannot force a diversion that would cancel a planned departure. The planned stand is chosen first-fit: the smallest free stand that fits. The solver still lands it, picks its stand and turns it round, so `validate()` checks runway separation, stand conflicts, turnaround times and tug capacity exactly as for the built-in scenarios. This was chosen over a departures-only day with every aircraft already parked because a day plan can have more departures than the 32 stands, and a parked start would leave stands and turnarounds unchecked. The inbounds can still add small costs that are not in the plan, such as a stand change. The report lists them.
- **CTOTs.** The plan format carries none, so in this mode no departure has a CTOT and missed CTOTs are always 0.
- **Times.** Minute 0 is 06:00 local (02:00 UTC) on the latest day that still leaves room for the first synthetic inbound, so every time in the report and the dashboard is AUH local time. A plan may span at most `FROM_PLAN_MAX_SPAN_H` (36 h).

**Aircraft types the airport doesn't know** are mapped by `map_type` in `airport.py`, ignoring case, spaces and hyphens:

1. A fleet code (A320, A321, B789, B78X, A35K, B77W, A388) is used as is.
2. A code in `TYPE_ALIASES` maps to the fleet type of the same stand size and wake class. Narrowbodies (A319, A20N, A21N, B738, B38M, E190, …) map to A320 or A321 (stand C). Widebodies (B788, A332/A333/A339, A359, B772/B773, B744, …) map to B789, B78X, A35K or B77W (stand E). Code-F types (A380, B748) map to A388 (stand F, 3 min wake separation).
3. Anything else falls back to **B77W**: stand E, 90 min turnaround, 8 min push, 2 min separation. That is conservative for everything short of code F. An A380-class type must be named by one of the codes in step 2.

Each mapping is listed in the report's "What happened" section.

**A file is refused** with exit status 2 and every problem listed when:

- the header is wrong (source, `generated_at`, empty `flights`);
- an AUH line misses a field or has an empty text field, a non-UTC or non-whole-minute time, an unknown action, or a TOBT before its STD;
- a `NONE` line's TOBT is not its STD, or a `RETIME` line's TOBT is;
- the same flight is listed twice with the same STD, however the time is written;
- one tail operates two departures too close together to leave and come back, or is listed with two aircraft types;
- `dep` is not text (it is matched ignoring case and spaces), or a time is outside the years 2000–2100;
- the plan spans more than 36 h, cancellations included;
- or there is **no AUH departure to plan**: no line departs AUH, or every AUH departure is cancelled.

A tail may operate several AUH departures in a day. Each one gets its own synthetic inbound.

### Synthetic example

[`examples/from_plan_example.json`](examples/from_plan_example.json) is a made-up plan for 2 March 2026. It has 34 AUH departures in three waves, 09:00–12:00 local: SX2001–SX2034, tails Z01–Z34 plus a spare Z90. None of these flights is in a built-in scenario, so `--plan` refuses the file. It has 3 RETIMEs, 1 SWAP and 2 CANCELs. One tail flies two departures. Three types are outside the fleet: A20N and B788 map by alias, XK7 by the fallback. Two lines for other stations are ignored. Full report: [`examples/report_from_plan.md`](examples/report_from_plan.md).

Results from one run with the default settings (32 departures, 32 synthetic inbounds):

| | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| **Total cost** | **$6,580** | **$5,950** | **$6,100** |
| Saving vs greedy | - | $630 (10%) | $480 (7%) |
| Diversions | 0 | 0 | 0 |
| Delay minutes | 82 | 74 | 76 |
| Missed CTOTs (none in the plan) | 0 | 0 | 0 |
| Worst zone, average delay | 1.9 min (South) | 2.6 min (Central) | **1.6 min (North)** |
| Runway queue with engines on / tug loans | 19 min / 2 | 0 / 0 | 0 / 0 |

- About 70% of the OR plans' delay is on the plan's three retimed flights, whose TOBTs are 18, 25 and 12 minutes past their STDs. No method can recover that delay, because the TSAT may not be earlier than the TOBT.
- Greedy queues departures at the runway with engines running and borrows tugs. The solver holds them at the gate instead, saving $630 (10%).
- Balanced mode lowers the worst zone from 2.6 to 1.6 minutes for $150 more. Both OR plans were proven optimal. Several plans can share the lowest cost, so the lowest-cost plan's zone figures can differ between runs while its cost stays the same.
- No synthetic inbound needs holding fuel, because they are spaced on the arrival runway (above). The one stand change in the OR plans comes from the synthetic first-fit stand plan, not from the plan file.

## Real AUH stands (`--airport aip`)

```bash
python -m auh_ops --from-plan PLAN.json --airport aip [--workers N] [--html out/dashboard.html]
```

By default the model runs on the synthetic airport above. `--airport aip` swaps in the **173 real AUH stands from the public UAE AIP** (GCAA, OMAA AD 2-22A/B edition 2026-11 and AD 2-22C edition 2026-08). The data is in [`auh_ops/aip/`](auh_ops/aip/README.md). This is a narrow exception to the synthetic-data rule: it covers the airport layout only. Flights in this repository stay synthetic.

`--airport aip` only works with `--from-plan`, because the built-in scenarios and `--plan` are laid out on the synthetic stands. Output goes to `report_from_plan_aip.md` and `plan_from_plan_aip_*.csv`.

From the AIP, as **hard constraints** in the CP model, checked by `validate()` and respected by greedy:

- **Stand capability.** Each stand's ICAO code letter (C/D/E/F) must take the aircraft's code, so an A388 never gets a code E stand. Where the AIP gives a maximum length (609/610/608: 74 m, 615/648: 71 m, 618L: 43 m), it must take the aircraft's length (lengths in `airport.py`).
- **MARS.** For 602, 605, 618, 619, 631–635, 641–644 and 646 (the stands with C/L/R positions), the C stand and its L/R stands are never occupied at once. L and R together are fine.
- **135.** Never occupied at the same time as 134 or 136. 134 and 136 together are fine.

The AIP's type lists and free-text notes are not modelled. These include adjacency downgrades around A380 stands, tow-in stands and "restricted" types.

Synthetic **assumptions**, labelled in `config.py`:

- **Zones.** The apron is the stand number's first digit (A1–A5, A7, A8). Terminal A (6xx) is split into its piers by stand number, a split the AIP coordinates confirm: west 601–609, south 610–625, east 626–640, north 641–649, and remote 670–692.
- **Tugs** per zone, 31 in all.
- **Taxi times**, the same for every zone: 12 minutes out, 9 in.
- **Tug transit** between zones: centroid distance at 15 km/h.
- **Runways** and turnaround times as in the synthetic model.
- **Home-carrier preference.** Flights whose number starts with `SX` (the synthetic stand-in for the hub carrier) or `EY` are planned on Terminal A stands first. Others are planned on the first stand that fits.
- **Solver neighbourhood.** With 173 stands, the CP model considers, for each inbound, its planned stand and its 12 nearest stands that take the type. Each zone can borrow tugs from its own pool and the 3 nearest. This narrows the search only: every rule above is still enforced, and greedy is not limited.

Results for the same synthetic example plan (`examples/from_plan_example.json`) on both airports, from one run with the default settings each (full AIP report: [`examples/report_from_plan_aip.md`](examples/report_from_plan_aip.md)):

| | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| **Total cost**, synthetic airport | $6,580 | $5,950 | $6,100 |
| **Total cost**, AIP airport | $8,225 | $7,125 | $7,200 |
| Diversions (both airports) | 0 | 0 | 0 |
| Missed CTOTs (both airports, none in the plan) | 0 | 0 | 0 |
| Worst zone, average delay, synthetic | 1.9 min (South pier) | 2.6 min (Central pier) | **1.6 min (North pier)** |
| Worst zone, average delay, AIP | 1.8 min (Terminal A south) | 1.9 min (Terminal A south) | **1.6 min (Terminal A south)** |

- The AIP run costs more mainly because of the assumed flat 12-minute taxi-out. On the synthetic airport the North pier is 9 minutes from the runway, and delay is measured at take-off. It does not mean the real layout is worse.
- Every SX flight is planned on Terminal A. The 32 turnarounds fit there with no stand changes. All three methods keep every stand rule, and both OR plans were proven optimal.
- Greedy again queues at the runway (38 minutes) and borrows tugs. The solver holds at the gate.

### Running a real export

Real plan files never go into this repository. The owner runs a real export locally from `~/.etihad-or-scoring/reports/`, with output outside the repo:

```bash
python -m auh_ops --from-plan ~/.etihad-or-scoring/reports/PLAN.json --airport aip --out ~/.etihad-or-scoring/reports/auh-ops --html ~/.etihad-or-scoring/reports/auh-ops/dashboard.html
```

Leave out `--airport aip` to run the same day on the synthetic layout.

The report and dashboard then say that the departures come from the plan file and that only the inbounds and the airport are synthetic.

## Dashboard

`--html PATH` writes one self-contained HTML page (no external files or network calls; works offline, on a phone, in light and dark mode) that puts the three methods side by side:

1. **Headline tiles** per method: total cost, diversions, delay minutes, missed CTOTs, worst zone average delay, worst single flight delay.
2. **Zone fairness**: average delay in each of the four zones, one bar per method, with the full figures in a table beneath.
3. **Dispatch decisions**: every arrival with land / hold (minutes) / divert per method. Rows where the methods disagree are highlighted, more strongly where the decision itself differs.
4. **Timeline** for one method at a time: both runways (each movement spans its wake separation; closures shaded), stand occupancy, and tug jobs per home zone, with loans to other zones marked.
5. **Per-flight table**, filterable by method and zone: STD, TOBT, TSAT, take-off, CTOT kept or missed, delay, stand, tug zone and the flight's own cost.

Example output: [`examples/dashboard_disruption.html`](examples/dashboard_disruption.html) (download it and open it in a browser). Every number comes from the shared evaluator in `solution.py` (it also returns each flight's cost, and those add up to the total) or straight from the plans. Python embeds them as one JSON document; the page's script only lays them out and filters them. A test reads the JSON back out of the page and checks it against `evaluate()` for each method. The page is labelled as synthetic data and lists every cost, marked as given or as an assumption.

## Files

| File | Contents |
|---|---|
| `auh_ops/config.py` | Cost assumptions ($75/min delay; diversion, CTOT, stand-change and tug-loan costs; fairness settings) |
| `auh_ops/airport.py` | Airports (synthetic default: 4 zones, 32 stands; `aip`: 173 real stands with MARS and 135 rules), tug pools, taxi times, runways, fleet types |
| `auh_ops/aip/` | UAE AIP stand coordinates and capability (public, source and editions in its README) |
| `auh_ops/data.py` | Synthetic morning bank, the disruption scenario, and the published-plan loader |
| `auh_ops/model.py` | The CP-SAT model and the cost / balanced solve modes |
| `auh_ops/greedy.py` | FCFS baseline |
| `auh_ops/solution.py` | Validator and cost evaluator shared by all methods |
| `auh_ops/report.py` | Markdown report and CSV export |
| `auh_ops/dashboard.py` | Self-contained HTML dashboard of the three methods |
| `auh_ops/compare.py` | Raw schedule vs published plan, for the report and the dashboard |
| `auh_ops/from_plan.py` | `--from-plan`: a scenario built straight from a published plan |
| `examples/published_plan.json` | Synthetic published day plan for `--plan` (4 RETIME, 1 SWAP, 1 CANCEL) |
| `examples/from_plan_example.json` | Synthetic published plan for `--from-plan`: its own flights (SX2001–SX2034), not those of a built-in scenario |

## Main modelling assumptions

- Delay = take-off delay against schedule for departures, and on-block delay for arrivals, each at $75/min.
- Diversion cost: $30,000 + $100 per seat + 180 delay minutes, plus 150 more minutes if the aircraft had an onward rotation (that departure is dropped from this window). A diversion is decided at ETA, so no fuel is burned holding first.
- Missed CTOT = 45 delay minutes. Take-off is allowed from 5 minutes before to 10 minutes after the CTOT.
- One departure runway (31R) and one arrival runway (31L), 2 minutes of separation (3 behind an A380). Stands are blocked for 5 minutes after pushback.
- A tug is busy for its drive from its home zone, the push, and the drive back.

## Next steps toward production

- Real inputs: A-CDM TOBT/TSAT, AODB/AMS stand plan, ETAs from ADS-B/flight plans, Eurocontrol CTOTs, the actual tug fleet and its tow-bar/towbarless compatibility.
- ML forecasts as inputs (this is where Adam-trained models fit): taxi times, ready times, ETAs, holding fuel.
- Re-solve on a rolling horizon every 1–5 minutes, with a minimum-change penalty against the published plan. That loop, tail swaps, crew legality and passenger connections belong to the network-recovery tool; this package takes its published plan as input (`--plan`). The schedule-planning solver (fleet, tail and crew assignment) is a separate, longer-horizon model.
- New CTOTs for retimed flights (a slot request) are not modelled: the original slot is kept or missed.
- Human in the loop: the solver recommends; the OCC duty manager, the licensed dispatcher and the captain decide. ATC fuel-emergency priority is not modelled.
