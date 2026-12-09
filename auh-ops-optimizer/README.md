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

An independent validator re-checks every plan against every hard constraint. One evaluator prices all three methods the same way, and a test checks that it matches the solver's objective to the dollar.

## Results on the disruption scenario

Events: arrival runway closed 07:10–07:35; 2 of 3 North-pier tugs out 06:30–09:30; four late inbounds; an A380 from LHR with only 14 minutes of holding fuel. Totals for 32 arrivals and 38 departures (full report: [`examples/report_disruption.md`](examples/report_disruption.md)):

| | Greedy FCFS | OR: lowest cost | OR: balanced |
|---|---:|---:|---:|
| **Total cost** | **$214,580** | **$157,380** | **$158,575** |
| Saving vs greedy | - | $57,200 (27%) | $56,005 (26%) |
| Diversions | 2 | 1 | 1 |
| Delay minutes | 468 | 518 | 527 |
| Worst zone, average delay | 9.5 min | 10.9 min | **7.6 min** |
| North / Central / South / Remote avg delay | 4.4 / 9.5 / 8.3 / 4.8 | 10.7 / 2.7 / 10.9 / 5.2 | **7.5 / 7.5 / 7.6 / 7.5** |

What this shows:

- **Dispatch.** When the runway reopens at 07:35, three aircraft are at minimum fuel by 07:37, so one diversion is unavoidable. The A380 needs 3 minutes of wake separation behind it. Landing it first would push the other two past their fuel limits, so both would have to divert. FCFS lands in ETA order and ends with **two diversions**. The solver diverts one aircraft early (no holding fuel burned) and lands the other two. That decision is most of the $57k saving.
- **No stripping.** The lowest-cost plan leaves North and South piers at about 11 minutes average delay while Central pier gets 2.7. The balanced plan brings **all four zones to about 7.5 minutes for $1,195 (0.8%) more**. That is the "price of fairness", and the fairness budget in `config.py` lets you set how much you will pay for it.
- The OR plans have more delay minutes than greedy but cost less, because a diversion costs far more than tens of minutes of delay.

On the undisrupted baseline the solver saves 15–17% against FCFS ($825–945). It does this by ordering landings so the aircraft that burn least hold longest, and by holding departures at the gate instead of queueing at the runway with engines running.

Without `--deterministic`, numbers vary slightly between runs because the solver stops on a wall-clock limit. The disruption plans are good but not proven optimal: the report shows each solver lower bound.

## Run it

```bash
cd auh-ops-optimizer
pip install -r requirements.txt
python -m auh_ops --scenario disruption          # about 2 minutes
python -m auh_ops --scenario baseline
python -m auh_ops --scenario disruption --deterministic --time-limit 30   # identical results every run, slower
python -m auh_ops --scenario disruption --workers 4 --html out/dashboard.html   # plus a shareable HTML dashboard
python -m pytest -q
```

Output goes to `out/`: a Markdown report and a CSV plan per method. Options: `--seed` (different synthetic day), `--time-limit` (seconds per solver stage), `--workers`, `--html PATH` (dashboard).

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
| `auh_ops/data.py` | Synthetic morning bank and the disruption scenario |
| `auh_ops/model.py` | The CP-SAT model and the cost / balanced solve modes |
| `auh_ops/greedy.py` | FCFS baseline |
| `auh_ops/solution.py` | Validator and cost evaluator shared by all methods |
| `auh_ops/report.py` | Markdown report and CSV export |
| `auh_ops/dashboard.py` | Self-contained HTML dashboard of the three methods |

## Main modelling assumptions

- Delay = take-off delay against schedule for departures, and on-block delay for arrivals, each at $75/min.
- Diversion cost: $30,000 + $100 per seat + 180 delay minutes, plus 150 more minutes if the aircraft had an onward rotation (that departure is dropped from this window). A diversion is decided at ETA, so no fuel is burned holding first.
- Missed CTOT = 45 delay minutes. Take-off is allowed from 5 minutes before to 10 minutes after the CTOT.
- One departure runway (31R) and one arrival runway (31L), 2 minutes of separation (3 behind an A380). Stands are blocked for 5 minutes after pushback.
- A tug is busy for its drive from its home zone, the push, and the drive back.

## Next steps toward production

- Real inputs: A-CDM TOBT/TSAT, AODB/AMS stand plan, ETAs from ADS-B/flight plans, Eurocontrol CTOTs, the actual tug fleet and its tow-bar/towbarless compatibility.
- ML forecasts as inputs (this is where Adam-trained models fit): taxi times, ready times, ETAs, holding fuel.
- Re-solve on a rolling horizon every 1–5 minutes, with a minimum-change penalty against the published plan.
- Tail swaps, crew legality and passenger connections in the recovery layer. The schedule-planning solver (fleet, tail and crew assignment) is a separate, longer-horizon model.
- Human in the loop: the solver recommends; the OCC duty manager, the licensed dispatcher and the captain decide. ATC fuel-emergency priority is not modelled.
