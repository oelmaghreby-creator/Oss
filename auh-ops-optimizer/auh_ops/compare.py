"""Raw schedule vs published plan: the same three methods, priced by the same evaluator.

``compare`` builds one structure that both the Markdown report and the dashboard
show, so the two can never disagree."""

from __future__ import annotations

from .airport import ZONE_NAMES, ZONES
from .dashboard import METHOD_KEYS
from .data import Scenario, hhmm
from .solution import Solution


def _signed(x: float, fmt: str) -> str:
    if x == 0:
        return "0"
    return ("+" if x > 0 else "-") + fmt.format(abs(x))


def _avg(total: int, n: int) -> float:
    return round(total / n, 1) if n else 0.0


def compare(raw_scn: Scenario, raw: list[tuple[Solution, dict]],
            plan_scn: Scenario, plan: list[tuple[Solution, dict]]) -> dict:
    methods = [{"key": METHOD_KEYS[s.method], "name": s.method} for s, _ in raw]
    pairs = {METHOD_KEYS[rs.method]: (rs, rm, ps, pm) for (rs, rm), (ps, pm) in zip(raw, plan)}
    assert all(rs.method == ps.method for (rs, _), (ps, _) in zip(raw, plan))

    def tsat_shift(rs: Solution, ps: Solution) -> tuple[int, int, float]:
        moved, shifts = 0, []
        for did, r in rs.deps.items():
            p = ps.deps.get(did)
            if p is None or r.cancelled or p.cancelled:
                continue
            shifts.append(p.offblock - r.offblock)
            moved += p.offblock != r.offblock
        return moved, len(shifts), round(sum(shifts) / len(shifts), 1) if shifts else 0.0

    specs = [
        # label, value(sol, metrics), number format for text, change format
        ("Total cost", lambda s, m: m["total_usd"], "${:,.0f}", "${:,.0f}"),
        ("Diversions", lambda s, m: m.get("diversions", 0), "{:d}", "{:d}"),
        ("Delay minutes", lambda s, m: m["delay_min"], "{:,d}", "{:,d}"),
        ("Missed CTOTs", lambda s, m: m["ctot_miss"], "{:d}", "{:d}"),
        ("Worst zone, average delay (min)", lambda s, m: m["worst_zone_avg_delay"], "{:.1f}", "{:.1f}"),
        *[(f"{ZONE_NAMES[z]}, average delay (min)", (lambda z: lambda s, m: m["zones"][z]["avg_delay"])(z),
           "{:.1f}", "{:.1f}") for z in ZONES],
        ("Worst single flight delay (min)", lambda s, m: m["max_flight_delay"], "{:d}", "{:d}"),
        ("Departures operated", lambda s, m: m.get("departures_operated", 0), "{:d}", "{:d}"),
        ("Average TSAT after TOBT (min)",
         lambda s, m: _avg(m.get("tsat_after_tobt_min", 0), m.get("departures_operated", 0)), "{:.1f}", "{:.1f}"),
    ]
    rows = []
    for label, f, fmt, cfmt in specs:
        values = {}
        for k, (rs, rm, ps, pm) in pairs.items():
            a, b = f(rs, rm), f(ps, pm)
            change = round(b - a, 1) if isinstance(a, float) or isinstance(b, float) else b - a
            values[k] = {"raw": a, "plan": b, "change": change, "raw_txt": fmt.format(a),
                         "plan_txt": fmt.format(b), "change_txt": _signed(change, cfmt)}
        neutral = label in ("Departures operated",)
        rows.append({"label": label, "values": values, "lower_is_better": not neutral})
    # TSAT movement for departures operated in both runs.
    values = {}
    for k, (rs, rm, ps, pm) in pairs.items():
        moved, n, mean = tsat_shift(rs, ps)
        values[k] = {"raw": 0, "plan": moved, "change": moved, "raw_txt": "-",
                     "plan_txt": f"{moved} of {n}", "change_txt": f"mean {_signed(mean, '{:.1f}')} min"}
    rows.append({"label": "Departures whose TSAT moved", "values": values, "lower_is_better": False})

    flights = []
    actions = {a["flight"]: a for a in plan_scn.plan_actions}
    for did, d in sorted(raw_scn.departures.items(), key=lambda x: (x[1].std, x[1].flight)):
        pd = plan_scn.departures.get(did)
        cells, changed = {}, False
        for k, (rs, rm, ps, pm) in pairs.items():
            r = rs.deps[did]
            p = ps.deps.get(did)
            raw_tsat = None if r.cancelled else r.offblock
            plan_tsat = None if p is None or p.cancelled else p.offblock
            raw_ctot = "" if d.ctot is None or r.cancelled else ("missed" if r.ctot_miss else "kept")
            plan_ctot = "" if d.ctot is None or plan_tsat is None else ("missed" if p.ctot_miss else "kept")
            cell = {"raw_tsat": hhmm(raw_tsat) if raw_tsat is not None else "-",
                    "plan_tsat": hhmm(plan_tsat) if plan_tsat is not None else "-",
                    "shift": (plan_tsat - raw_tsat) if raw_tsat is not None and plan_tsat is not None else None,
                    "raw_ctot": raw_ctot, "plan_ctot": plan_ctot}
            changed |= cell["raw_tsat"] != cell["plan_tsat"] or raw_ctot != plan_ctot
            cells[k] = cell
        act = actions.get(d.flight)
        if act or changed:
            flights.append({
                "flight": d.flight, "dest": d.dest, "std": hhmm(d.std),
                "tobt": hhmm(pd.earliest_off) if pd else "-", "ctot": hhmm(d.ctot) if d.ctot is not None else "",
                "action": act["action"] if act else "NONE", "note": act["note"] if act else "",
                "tail": (f"{act['old_tail']} {act['old_ac']} -> {act['tail']} {act['ac']}"
                         if act and act["action"] == "SWAP" else (pd.tail if pd else "")),
                "cells": cells,
            })
    flights.sort(key=lambda f: f["action"] == "NONE")   # plan actions first, each group by STD
    notes = [
        "Raw: the three methods start from the raw schedule (earliest off-block = STD).",
        "Plan: they start from the published plan (earliest off-block = TOBT; swapped tails and types; "
        "cancelled departures removed, their aircraft stay on stand).",
        "Delay is still measured against the schedule (STD/STA), so a retime counts as delay. The cost of a "
        "cancellation itself (passengers rebooked) belongs to the network-recovery tool and is not counted here.",
        "CTOTs are the original slots: this model does not request new ones.",
    ]
    return {"methods": methods, "rows": rows, "flights": flights, "notes": notes,
            "plan": plan_scn.plan, "actions": plan_scn.plan_actions and [
                {**a, "std": hhmm(a["std"]), **({"tobt": hhmm(a["tobt"])} if "tobt" in a else {})}
                for a in plan_scn.plan_actions]}


def render_comparison(cmp: dict) -> str:
    out: list[str] = []
    w = out.append
    plan = cmp["plan"]
    w("## Published plan applied first\n")
    w(f"Source: `{plan['source']}`, generated {plan['generated_at']}. "
      + ", ".join(f"{n} {a}" for a, n in plan["counts"].items() if n) + ".\n")
    w("| Flight | Action | STD | TOBT | Tail / type | Note |")
    w("|---|---|---|---|---|---|")
    for a in cmp["actions"]:
        tail = f"{a['old_tail']} {a['old_ac']} -> {a['tail']} {a['ac']}" if a["action"] == "SWAP" else a.get("tail", "-")
        w(f"| {a['flight']} {a['dest']} | {a['action']} | {a['std']} | {a.get('tobt', '-')} | {tail} | {a['note']} |")
    w("")
    w("### Raw schedule vs published plan, per method\n")
    names = [m["name"] for m in cmp["methods"]]
    w("| | " + " | ".join(f"{n}: raw | plan | change" for n in names) + " |")
    w("|---|" + "---:|---:|---:|" * len(names))
    for r in cmp["rows"]:
        cells = []
        for m in cmp["methods"]:
            v = r["values"][m["key"]]
            cells += [v["raw_txt"], v["plan_txt"], v["change_txt"]]
        w(f"| {r['label']} | " + " | ".join(cells) + " |")
    w("")
    for n in cmp["notes"]:
        w(f"- {n}")
    w("")
    w("### TSAT and CTOT per departure that changed\n")
    w("Departures with a plan action first, then any other whose TSAT or CTOT outcome differs between the two runs "
      "of a method (small shifts there are the solver re-balancing the bank, or its time limit).\n")
    w("| Flight | Action | STD | TOBT | CTOT | " + " | ".join(f"{n}: TSAT raw -> plan" for n in names) + " |")
    w("|---|---|---|---|---|" + "---|" * len(names))
    for f in cmp["flights"]:
        cells = []
        for m in cmp["methods"]:
            c = f["cells"][m["key"]]
            ctot = f" (CTOT {c['raw_ctot'] or '-'} -> {c['plan_ctot'] or '-'})" if f["ctot"] else ""
            shift = f", {_signed(c['shift'], '{:d}')}" if c["shift"] else ""
            cells.append(f"{c['raw_tsat']} -> {c['plan_tsat']}{shift}{ctot}")
        w(f"| {f['flight']} {f['dest']} | {f['action']} | {f['std']} | {f['tobt']} | {f['ctot'] or '-'} | "
          + " | ".join(cells) + " |")
    w("")
    return "\n".join(out)
