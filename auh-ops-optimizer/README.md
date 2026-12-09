# AUH operations optimizer (prototype)

One operations-research model that plans **pushback, ground resources and dispatch recovery together**, so that no part of the airport is optimised at the expense of another. It runs on **synthetic** Abu Dhabi (AUH) hub data with Etihad-style fleet and banks. Flight numbers, stands and times are generated: none of it is a real schedule or the real airport layout.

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
| **Total cost** | **$214,580** | **$157,235** | **$160,035** |
| Saving vs greedy | - | $57,345 (27%) | $54,545 (25%) |
| Diversions | 2 | 1 | 1 |
| Delay minutes | 468 | 519 | 513 |
| Missed CTOTs | 0 | 0 | 0 |
| Worst zone, average delay | 9.5 min | 11.2 min | **7.4 min** |
| North / Central / South / Remote avg delay | 4.4 / 9.5 / 8.3 / 4.8 | 5.3 / 4.0 / 11.2 / 9.2 | **7.3 / 7.3 / 7.4 / 7.4** |

What this shows:

- **Dispatch.** When the runway reopens at 07:35, three aircraft are at minimum fuel by 07:37, so one diversion is unavoidable. The A380 needs 3 minutes of wake separation behind it. Landing it first would push the other two past their fuel limits, so both would have to divert. FCFS lands in ETA order and ends with **two diversions**. The solver diverts one aircraft early (no holding fuel burned) and lands the other two. That decision is most of the $57k saving.
- **No stripping.** The lowest-cost plan leaves South pier at 11.2 minutes average delay and the remote apron at 9.2, while Central pier gets 4.0. The balanced plan brings **all four zones to 7.3–7.4 minutes for $2,800 (1.8%) more**. That is the "price of fairness", and the fairness budget in `config.py` lets you set how much you will pay for it.
- The OR plans have more delay minutes than greedy but cost less, because a diversion costs far more than tens of minutes of delay.

On the undisrupted baseline the solver saves 15–17% against FCFS ($825–945). It does this by ordering landings so the aircraft that burn least hold longest, and by holding departures at the gate instead of queueing at the runway with engines running.

### With the published day plan applied first

Same scenario, started from [`examples/published_plan.json`](examples/published_plan.json) (4 RETIME, 1 SWAP, 1 CANCEL; full comparison at the end of [`examples/report_disruption.md`](examples/report_disruption.md), dashboard in [`examples/dashboard_disruption.html`](examples/dashboard_disruption.html)):

| Raw schedule → published plan | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| Total cost | $214,580 → $218,640 (+$4,060) | $157,235 → $160,980 (+$3,745) | $160,035 → $162,535 (+$2,500) |
| Diversions | 2 → 2 | 1 → 1 | 1 → 1 |
| Missed CTOTs | 0 → 1 | 0 → 1 | 0 → 1 |
| Worst zone, average delay | 9.5 → 9.5 min | 11.2 → 12.4 min | **7.4 → 7.8 min** |
| Average TSAT after TOBT | 3.2 → 1.5 min | 3.8 → 2.0 min | 3.7 → 2.3 min |

- The retimes add 6–21 delay minutes, depending on the method. EY544's new TOBT (07:20) cannot reach its 07:26 CTOT (South pier: 5 min push and 13 min taxi), so every method misses that one slot ($3,375). No method can avoid it. The fix is a new slot, which is the network tool's job.
- Because the plan's TOBTs already allow for the late inbounds, the hub holds departures at the gate for about half as long beyond their target (TSAT minus TOBT).
- Balanced mode still keeps every zone at 7.7–7.8 minutes with the plan applied. The lowest-cost plan's worst zone gets worse (South pier, 12.4 minutes).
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
python -m pytest -q
```

Output goes to `out/`: a Markdown report and a CSV plan per method. Options: `--seed` (different synthetic day), `--time-limit` (seconds per solver stage), `--workers`, `--html PATH` (dashboard), `--plan JSON` (published day plan, below).

## Starting from a published day plan

The network-recovery tool (a separate project) owns tail swaps, crew legality and the rolling re-solve. It publishes a day plan: for each departure, its new off-block target and aircraft after retimes, swaps and cancellations. With `--plan`, this package starts from that plan instead of the raw schedule, solves the three methods both ways, and compares them.

### Input format

```json
{
  "generated_at": "2026-01-15T01:40:00Z",
  "source": "network-recovery",
  "flights": [
    {"flight": "EY544", "dep": "AUH", "arr": "MUC",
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
| `auh_ops/airport.py` | Synthetic AUH layout: 4 zones, 32 stands, tug pools, taxi times, runways, fleet types |
| `auh_ops/data.py` | Synthetic morning bank, the disruption scenario, and the published-plan loader |
| `auh_ops/model.py` | The CP-SAT model and the cost / balanced solve modes |
| `auh_ops/greedy.py` | FCFS baseline |
| `auh_ops/solution.py` | Validator and cost evaluator shared by all methods |
| `auh_ops/report.py` | Markdown report and CSV export |
| `auh_ops/dashboard.py` | Self-contained HTML dashboard of the three methods |
| `auh_ops/compare.py` | Raw schedule vs published plan, for the report and the dashboard |
| `examples/published_plan.json` | Synthetic published day plan (4 RETIME, 1 SWAP, 1 CANCEL) |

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
