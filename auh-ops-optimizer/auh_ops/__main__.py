"""Run: python -m auh_ops --scenario disruption [--plan examples/published_plan.json] [--html out/dashboard.html]
   or: python -m auh_ops --from-plan PLAN.json [--airport synthetic|aip] [--workers N] [--html out/dashboard.html]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .compare import compare, render_comparison
from .dashboard import build_data, build_view, write_dashboard
from .airport import AIRPORTS, get_airport
from .from_plan import build_from_plan
from .data import SCENARIOS, PlanError, Scenario, load_plan
from .greedy import solve_greedy
from .model import solve_cp
from .report import render, write_csv
from .solution import evaluate, validate


def _solve_all(scn: Scenario, args) -> list | None:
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
            return None
        m = evaluate(scn, sol)
        print(f"  {sol.method}: ${m['total_usd']:,} total, {m['delay_min']} delay min, "
              f"{m.get('diversions', 0)} diversions, {m['ctot_miss']} CTOTs missed ({sol.status}, {sol.seconds}s)")
        results.append((sol, m))
    return results


def _write_plans(scn: Scenario, results: list, out: Path) -> None:
    for (sol, _), label in zip(results, ("greedy", "or_cost", "or_balanced")):
        write_csv(scn, sol, out / f"plan_{scn.name}_{label}.csv")


def _run_from_plan(args) -> int:
    try:
        scn = build_from_plan(args.from_plan, get_airport(args.airport))   # check the file before solving
    except PlanError as e:
        print(e, file=sys.stderr)
        return 2
    results = _solve_all(scn, args)
    if results is None:
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    report = args.out / f"report_{scn.name}.md"
    report.write_text(render(scn, results))
    _write_plans(scn, results, args.out)
    print(f"Report: {report.resolve()}")
    if args.html:
        view = build_view("plan", "Built from the published plan", scn, results,
                          note="Departures from the plan; inbounds and the airport are synthetic.")
        page = write_dashboard(args.html, build_data([view], data_note=scn.data_note, airport=scn.airport))
        print(f"Dashboard: {page.resolve()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AUH pushback, ground-resource and dispatch optimizer (prototype)")
    ap.add_argument("--scenario", choices=sorted(SCENARIOS), default="disruption")
    ap.add_argument("--seed", type=int, default=7, help="synthetic data seed")
    ap.add_argument("--time-limit", type=float, default=30, help="seconds per solver stage")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--deterministic", action="store_true",
                    help="identical results on every run; --time-limit becomes a work budget and runs take longer")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--plan", type=Path, default=None, metavar="JSON",
                    help="a network-recovery tool's published day plan: also solve from it and compare with the raw schedule")
    ap.add_argument("--html", type=Path, default=None, metavar="PATH",
                    help="also write a self-contained HTML dashboard comparing the methods")
    ap.add_argument("--from-plan", type=Path, default=None, metavar="JSON", dest="from_plan",
                    help="build the day straight from a published plan (its AUH departures, synthetic inbounds "
                         "and the synthetic airport) instead of a built-in scenario; --scenario and --seed are ignored")
    ap.add_argument("--airport", choices=sorted(AIRPORTS), default="synthetic",
                    help="stand layout: synthetic (default) or aip, the 173 real AUH stands from the public UAE AIP "
                         "(needs --from-plan)")
    args = ap.parse_args(argv)
    if args.airport != "synthetic" and not args.from_plan:
        print(f"--airport {args.airport} needs --from-plan: the built-in scenarios and --plan are laid out on the "
              "synthetic airport", file=sys.stderr)
        return 2
    if args.from_plan and args.plan:
        print("--from-plan and --plan cannot be combined: --plan maps a plan onto a built-in scenario, "
              "--from-plan builds the scenario from the plan", file=sys.stderr)
        return 2
    if args.from_plan:
        return _run_from_plan(args)

    scn = SCENARIOS[args.scenario](args.seed)
    plan_scn = None
    if args.plan:
        try:
            plan_scn = load_plan(scn, args.plan)   # check the file before spending minutes solving
        except PlanError as e:
            print(e, file=sys.stderr)
            return 2

    results = _solve_all(scn, args)
    if results is None:
        return 1
    plan_results = None
    if plan_scn is not None:
        plan_results = _solve_all(plan_scn, args)
        if plan_results is None:
            return 1

    args.out.mkdir(parents=True, exist_ok=True)
    report = args.out / f"report_{scn.name}.md"
    text = render(scn, results)
    cmp = None
    if plan_scn is not None:
        cmp = compare(scn, results, plan_scn, plan_results)
        text += "\n" + render_comparison(cmp)
        (args.out / f"report_{plan_scn.name}.md").write_text(render(plan_scn, plan_results))
        _write_plans(plan_scn, plan_results, args.out)
    report.write_text(text)
    _write_plans(scn, results, args.out)
    print(f"Report: {report.resolve()}")

    if args.html:
        views = [build_view("raw", "Raw schedule", scn, results)]
        if plan_scn is not None:
            views.append(build_view("plan", "Published plan", plan_scn, plan_results,
                                    note="Starting from the network-recovery day plan."))
        page = write_dashboard(args.html, build_data(views, cmp))
        print(f"Dashboard: {page.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
