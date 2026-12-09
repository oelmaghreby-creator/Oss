"""Run: python -m auh_ops --scenario disruption"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .dashboard import build_data, build_view, write_dashboard
from .data import SCENARIOS
from .greedy import solve_greedy
from .model import solve_cp
from .report import render, write_csv
from .solution import evaluate, validate


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AUH pushback, ground-resource and dispatch optimizer (prototype)")
    ap.add_argument("--scenario", choices=sorted(SCENARIOS), default="disruption")
    ap.add_argument("--seed", type=int, default=7, help="synthetic data seed")
    ap.add_argument("--time-limit", type=float, default=30, help="seconds per solver stage")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--deterministic", action="store_true",
                    help="identical results on every run; --time-limit becomes a work budget and runs take longer")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--html", type=Path, default=None, metavar="PATH",
                    help="also write a self-contained HTML dashboard comparing the methods")
    args = ap.parse_args(argv)

    scn = SCENARIOS[args.scenario](args.seed)
    print(f"Scenario '{scn.name}': {len(scn.arrivals)} arrivals, {len(scn.departures)} departures")
    for e in scn.events:
        print(f"  - {e}")

    results = []
    for label, run in (
        ("greedy", lambda: solve_greedy(scn)),
        ("cost", lambda: solve_cp(scn, "cost", args.time_limit, args.workers, deterministic=args.deterministic)),
        ("balanced", lambda: solve_cp(scn, "balanced", args.time_limit, args.workers, deterministic=args.deterministic)),
    ):
        print(f"Solving: {label} ...", flush=True)
        sol = run()
        errors = validate(scn, sol)
        if errors:
            print(f"{sol.method} produced an invalid plan:\n  " + "\n  ".join(errors[:20]), file=sys.stderr)
            return 1
        m = evaluate(scn, sol)
        print(f"  {sol.method}: ${m['total_usd']:,} total, {m['delay_min']} delay min, "
              f"{m.get('diversions', 0)} diversions ({sol.status}, {sol.seconds}s)")
        results.append((sol, m))

    args.out.mkdir(parents=True, exist_ok=True)
    report = args.out / f"report_{scn.name}.md"
    report.write_text(render(scn, results))
    for (sol, _), label in zip(results, ("greedy", "or_cost", "or_balanced")):
        write_csv(scn, sol, args.out / f"plan_{scn.name}_{label}.csv")
    print(f"Report: {report.resolve()}")
    if args.html:
        view = build_view("raw", "Raw schedule", scn, results)
        page = write_dashboard(args.html, build_data([view]))
        print(f"Dashboard: {page.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
