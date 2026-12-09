"""One self-contained HTML dashboard comparing the three methods.

Every number on the page comes from ``solution.evaluate`` (costs, delays, zone
averages) or straight from the plans (times, stands, tugs). Python builds one JSON
document and embeds it in the page; the page's script only lays it out and filters
it, it never prices or re-derives anything. No external files or network calls.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import config
from .airport import AIRCRAFT, ARR_RUNWAY, DEP_RUNWAY, SYNTHETIC, Airport
from .data import Scenario, hhmm
from .solution import Solution, stand_occupancy, tug_interval

METHOD_KEYS = {"Greedy FCFS": "greedy", "OR: lowest cost": "or_cost", "OR: balanced": "or_balanced"}

# Evaluator fields shown as headline tiles (and checked against evaluate() in the tests).
TILE_KEYS = ("total_usd", "diversions", "delay_min", "ctot_miss", "worst_zone", "worst_zone_avg_delay",
             "max_flight_delay", "worst_flight", "hold_min", "stand_changes", "tug_borrows")


def _metrics(m: dict) -> dict:
    out = {k: m.get(k, 0) for k in TILE_KEYS}
    out["zones"] = m["zones"]
    return out


def _decision(scn: Scenario, sol: Solution, aid: str) -> dict:
    r = sol.arrs[aid]
    if r.diverted:
        return {"action": "divert", "label": "DIVERT"}
    a = scn.arrivals[aid]
    action = "hold" if r.hold else "land"
    return {"action": action, "hold": r.hold, "landing": hhmm(r.landing), "stand": r.stand,
            "stand_changed": r.stand != a.planned_stand,
            "label": f"hold {r.hold} min" if r.hold else "land"}


def _timeline(scn: Scenario, sol: Solution) -> dict:
    runway, tugs = [], []
    for aid, r in sol.arrs.items():
        if not r.diverted:
            a = scn.arrivals[aid]
            runway.append({"rwy": ARR_RUNWAY, "t": r.landing, "sep": AIRCRAFT[a.ac].sep, "flight": a.flight,
                           "ac": a.ac, "kind": "ARR", "hhmm": hhmm(r.landing)})
    for did, r in sol.deps.items():
        if r.cancelled:
            continue
        d = scn.departures[did]
        runway.append({"rwy": DEP_RUNWAY, "t": r.takeoff, "sep": AIRCRAFT[d.ac].sep, "flight": d.flight,
                       "ac": d.ac, "kind": "DEP", "hhmm": hhmm(r.takeoff)})
        s, e = tug_interval(scn, did, r)
        tugs.append({"pool": r.tug_pool, "start": s, "end": e, "flight": d.flight, "zone": r.zone,
                     "loan": r.tug_pool != r.zone, "span": f"{hhmm(s)}-{hhmm(e)}"})
    stands = [{"stand": s, "start": a, "end": b, "flight": f, "span": f"{hhmm(a)}-{hhmm(b)}"}
              for s, ivs in stand_occupancy(scn, sol).items() for a, b, f in ivs]
    runway.sort(key=lambda x: x["t"])
    return {"runway": runway, "stands": stands, "tugs": tugs}


def build_view(key: str, label: str, scn: Scenario, results: list[tuple[Solution, dict]],
               note: str = "") -> dict:
    """One scenario solved by every method: tiles, zones, dispatch, timelines, flight rows."""
    methods, rows = [], []
    for sol, m in results:
        mk = METHOD_KEYS[sol.method]
        methods.append({"key": mk, "name": sol.method, "status": sol.status, "seconds": sol.seconds,
                        "metrics": _metrics(m), "timeline": _timeline(scn, sol)})
        priced = {f["id"]: f for f in m["flights"]}
        for did, d in scn.departures.items():
            r, f = sol.deps[did], priced[did]
            row = {"method": mk, "kind": "DEP", "id": did, "flight": d.flight, "route": d.dest, "ac": d.ac,
                   "tail": d.tail or "", "zone": f["zone"], "std": hhmm(d.std),
                   "tobt": hhmm(d.earliest_off),
                   "ctot": hhmm(d.ctot) if d.ctot is not None else "", "delay_min": f["delay_min"],
                   "cost_usd": f["cost_usd"], "_t": d.std}
            if r.cancelled:
                row.update(status="cancelled: inbound diverted", tsat="", takeoff="", stand="", tug="",
                           ctot_status="")
            else:
                row.update(status="", tsat=hhmm(r.offblock), takeoff=hhmm(r.takeoff), stand=r.stand,
                           tug=r.tug_pool, tug_loan=r.tug_pool != r.zone,
                           ctot_status="" if d.ctot is None else ("missed" if r.ctot_miss else "kept"))
            rows.append(row)
        for act in scn.plan_actions:
            if act["action"] == "CANCEL":   # removed by the published plan: no TSAT, no cost here
                rows.append({"method": mk, "kind": "DEP", "id": act["id"], "flight": act["flight"],
                             "route": act["dest"], "ac": act["old_ac"], "tail": act["old_tail"], "zone": act["zone"],
                             "std": hhmm(act["std"]), "tobt": "-", "ctot": "", "delay_min": 0, "cost_usd": 0,
                             "status": "cancelled by network plan", "tsat": "", "takeoff": "", "stand": "",
                             "tug": "", "ctot_status": "", "_t": act["std"]})
        for aid, a in scn.arrivals.items():
            r, f = sol.arrs[aid], priced[aid]
            row = {"method": mk, "kind": "ARR", "id": aid, "flight": a.flight, "route": a.origin, "ac": a.ac,
                   "zone": f["zone"], "sta": hhmm(a.sta), "eta": hhmm(a.eta), "hold": r.hold,
                   "delay_min": f["delay_min"], "cost_usd": f["cost_usd"], "planned_stand": a.planned_stand,
                   "_t": a.sta}
            if r.diverted:
                row.update(status="diverted", landing="", onblock="", stand="")
            else:
                row.update(status="", landing=hhmm(r.landing), onblock=hhmm(r.onblock), stand=r.stand)
            rows.append(row)
    rows.sort(key=lambda x: (x["_t"], x["flight"], list(METHOD_KEYS.values()).index(x["method"])))
    for x in rows:
        del x["_t"]

    dispatch = []
    for aid, a in sorted(scn.arrivals.items(), key=lambda x: (x[1].eta, x[1].flight)):
        cells = {METHOD_KEYS[s.method]: _decision(scn, s, aid) for s, _ in results}
        # "decision": land / hold / divert differs; "hold": all hold but for different minutes.
        if len({c["action"] for c in cells.values()}) > 1:
            disagree = "decision"
        elif len({c.get("hold", 0) for c in cells.values()}) > 1:
            disagree = "hold"
        else:
            disagree = ""
        dispatch.append({"flight": a.flight, "origin": a.origin, "ac": a.ac, "eta": hhmm(a.eta),
                         "max_hold": a.max_hold, "critical": aid == scn.critical, "cells": cells,
                         "disagree": disagree})

    end = max([e["t"] + e["sep"] for mm in methods for e in mm["timeline"]["runway"]]
              + [t["end"] for mm in methods for t in mm["timeline"]["tugs"]] + [scn.horizon])
    end = min(scn.horizon_ext, -(-(end + 10) // 30) * 30)
    return {
        "key": key, "label": label, "note": note, "scenario": scn.name, "events": scn.events,
        "counts": {"arrivals": len(scn.arrivals), "departures": len(scn.departures)},
        "window": {"start": 0, "end": end, "ticks": [{"t": t, "hhmm": hhmm(t)} for t in range(0, end + 1, 30)]},
        "closures": [{"rwy": r, "start": a, "end": b, "span": f"{hhmm(a)}-{hhmm(b)}"} for r, a, b in scn.runway_closures],
        "outages": [{"pool": p, "count": n, "start": a, "end": b, "span": f"{hhmm(a)}-{hhmm(b)}"}
                    for p, n, a, b in scn.tug_outages],
        "methods": methods, "dispatch": dispatch, "rows": rows,
    }


SYNTHETIC_NOTE = ("Synthetic data. Flight numbers, stands, times and the airport layout are generated; "
                  "none of it is a real schedule or the real AUH layout.")


def build_data(views: list[dict], comparison: dict | None = None, data_note: str = SYNTHETIC_NOTE,
               airport: Airport = SYNTHETIC) -> dict:
    # The synthetic airport shows every stand in the timeline; a large one only the stands in use.
    used = {b["stand"] for v in views for m in v["methods"] for b in m["timeline"]["stands"]}
    shown = [s for s in airport.stands if airport is SYNTHETIC or s in used]
    return {
        "title": "AUH last-hour operations: three methods compared",
        "synthetic": data_note,
        "delay_usd_per_min": config.DELAY_COST_PER_MIN,
        "assumptions": config.cost_assumptions(),
        "hold_fuel": [{"ac": k, "usd_per_min": t.hold_usd} for k, t in AIRCRAFT.items()],
        "airport": {"name": airport.name, "source": airport.source, "stands": len(airport.stands)},
        "zones": [{"code": z, "name": airport.zone_names[z], "tugs": airport.tugs[z],
                   "stands": [s for s in shown if airport.stands[s].zone == z]} for z in airport.zones],
        "runways": {"arr": ARR_RUNWAY, "dep": DEP_RUNWAY},
        "views": views,
        "comparison": comparison,
    }


def render_html(data: dict) -> str:
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    return _TEMPLATE.replace("__TITLE__", data["title"]).replace("__DATA__", blob)


def write_dashboard(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_html(data), encoding="utf-8")
    return path


def embedded_data(html: str) -> dict:
    """Read the JSON document back out of a rendered page (used by the tests)."""
    start = html.index('<script type="application/json" id="dashboard-data">')
    start = html.index(">", start) + 1
    return json.loads(html[start:html.index("</script>", start)].replace("<\\/", "</"))


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>__TITLE__</title>
<style>
:root {
  color-scheme: light;
  --page: #f9f9f9; --surface: #ffffff; --ink: #191919; --ink-2: #666666; --grid: #e7e7e7; --axis: #c2c2c2;
  --border: rgba(11,11,11,0.10); --wash: rgba(37,125,224,0.08); --flag: #fff4d6; --flag-ink: #6b4a00;
  --s1: #257de0; --s2: #f47230; --s3: #00b894; --loan: #6a4ce2;
  --arr: #519ced; --dep: #1757ac; --stand: #b6d5f8; --stand-ink: #0e3d7e; --parked: #d9d9d9; --closed: #c2c2c2;
  --good: #006c10; --bad: #b3261e;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) {
    color-scheme: dark;
    --page: #0b0b0b; --surface: #191919; --ink: #efefef; --ink-2: #9c9c9c; --grid: #303030; --axis: #474747;
    --border: rgba(255,255,255,0.10); --wash: rgba(51,140,237,0.14); --flag: #3a2f12; --flag-ink: #ffd88a;
    --s1: #338ced; --s2: #e76624; --s3: #00a888; --loan: #9887ef;
    --arr: #338ced; --dep: #84b9f3; --stand: #1b3f6e; --stand-ink: #cce3fd; --parked: #383838; --closed: #474747;
    --good: #53c556; --bad: #ff8a80;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --page: #0b0b0b; --surface: #191919; --ink: #efefef; --ink-2: #9c9c9c; --grid: #303030; --axis: #474747;
  --border: rgba(255,255,255,0.10); --wash: rgba(51,140,237,0.14); --flag: #3a2f12; --flag-ink: #ffd88a;
  --s1: #338ced; --s2: #e76624; --s3: #00a888; --loan: #9887ef;
  --arr: #338ced; --dep: #84b9f3; --stand: #1b3f6e; --stand-ink: #cce3fd; --parked: #383838; --closed: #474747;
  --good: #53c556; --bad: #ff8a80;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink); font: 15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }
header, main, footer { max-width: 1200px; margin: 0 auto; padding: 0 16px; }
header { padding-top: 20px; }
h1 { font-size: 1.45rem; margin: 0 0 6px; }
h2 { font-size: 1.1rem; margin: 0 0 4px; }
p.sub, .sub { color: var(--ink-2); margin: 0 0 12px; font-size: .9rem; }
.banner { border: 1px solid var(--border); background: var(--flag); color: var(--flag-ink); border-radius: 8px; padding: 8px 12px; font-size: .9rem; margin: 10px 0; }
.bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 10px 0; }
.seg { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: var(--surface); }
.seg button { border: 0; background: transparent; color: var(--ink); padding: 7px 12px; font: inherit; font-size: .9rem; cursor: pointer; min-height: 36px; }
.seg button[aria-pressed="true"] { background: var(--ink); color: var(--surface); }
select { font: inherit; font-size: .9rem; padding: 6px 8px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); color: var(--ink); min-height: 36px; }
section.card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px; margin: 14px 0; }
.tiles { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.tile { border: 1px solid var(--border); border-radius: 10px; padding: 12px; background: var(--surface); }
.tile h3 { margin: 0 0 6px; font-size: .95rem; display: flex; gap: 8px; align-items: center; }
.dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; flex: none; }
.hero { font-size: 1.8rem; font-weight: 650; letter-spacing: -0.01em; }
.tile dl { display: grid; grid-template-columns: 1fr auto; gap: 3px 10px; margin: 8px 0 0; font-size: .88rem; }
.tile dt { color: var(--ink-2); }
.tile dd { margin: 0; text-align: right; font-variant-numeric: tabular-nums; }
.best { font-weight: 650; }
.best::after { content: " ●"; color: var(--good); font-size: .7em; vertical-align: middle; }
.legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: .85rem; color: var(--ink-2); margin: 4px 0 8px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.sw { width: 14px; height: 10px; border-radius: 2px; display: inline-block; }
.scroll { overflow-x: auto; -webkit-overflow-scrolling: touch; }
table { border-collapse: collapse; width: 100%; font-size: .85rem; }
th, td { padding: 5px 8px; border-bottom: 1px solid var(--grid); text-align: left; white-space: nowrap; }
th { color: var(--ink-2); font-weight: 600; position: sticky; top: 0; background: var(--surface); }
td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; }
tr.diff td { background: var(--flag); color: var(--flag-ink); }
tr.diff.strong td { font-weight: 600; }
tr.diff.strong td:first-child { box-shadow: inset 4px 0 0 var(--bad); }
.tag { display: inline-block; font-size: .75rem; padding: 0 6px; border-radius: 6px; border: 1px solid currentColor; margin-left: 4px; }
.divert { font-weight: 650; color: var(--bad); }
.missed { color: var(--bad); font-weight: 600; }
.gantt { display: flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
.gantt .labels { flex: none; background: var(--surface); border-right: 1px solid var(--grid); }
.gantt .chart { overflow-x: auto; flex: 1; min-width: 0; }
#zoneChart { overflow-x: auto; }
svg text { fill: var(--ink-2); font: 11px system-ui, -apple-system, "Segoe UI", sans-serif; }
svg .lbl { fill: var(--ink); }
#tip { position: fixed; pointer-events: none; z-index: 10; background: var(--ink); color: var(--surface); padding: 6px 9px; border-radius: 6px; font-size: .8rem; max-width: 280px; display: none; white-space: pre-line; }
.tbl-wrap { max-height: 560px; overflow: auto; border: 1px solid var(--grid); border-radius: 8px; }
.cmp td.up { color: var(--bad); } .cmp td.down { color: var(--good); }
footer { padding-bottom: 30px; color: var(--ink-2); font-size: .85rem; }
ul.ass { padding-left: 18px; margin: 6px 0; }
ul.ass li { margin: 2px 0; }
@media (max-width: 760px) {
  .tiles { grid-template-columns: 1fr; }
  .hero { font-size: 1.5rem; }
  section.card { padding: 12px; }
  body { font-size: 14px; }
}
</style>
</head>
<body>
<header>
  <h1 id="title"></h1>
  <div class="banner" id="synthetic" role="note"></div>
  <div class="bar">
    <div class="seg" id="viewSeg" role="group" aria-label="Input"></div>
    <div class="seg" id="themeSeg" role="group" aria-label="Theme">
      <button data-theme-set="auto">Auto</button><button data-theme-set="light">Light</button><button data-theme-set="dark">Dark</button>
    </div>
  </div>
  <p class="sub" id="viewNote"></p>
</header>
<main>
  <section class="card" id="compareCard" hidden>
    <h2>Raw schedule vs published plan</h2>
    <p class="sub">What changes at the hub when the network-recovery day plan is applied first. Same methods, same evaluator.</p>
    <div id="compare"></div>
  </section>
  <section class="card">
    <h2>Headline per method</h2>
    <p class="sub" id="tilesSub"></p>
    <div class="tiles" id="tiles"></div>
  </section>
  <section class="card">
    <h2>Zone fairness: average delay per zone</h2>
    <p class="sub">Minutes per flight planned in the zone. Balanced mode trades a little cost so no area is stripped to serve another.</p>
    <div class="legend" id="zoneLegend"></div>
    <div id="zoneChart"></div>
    <div class="scroll"><table id="zoneTable"></table></div>
  </section>
  <section class="card">
    <h2>Dispatch decisions: every arrival</h2>
    <p class="sub">Land, hold (minutes beyond ETA) or divert, per method, then landing time and stand. Highlighted rows are where the methods disagree; bold with a red edge where the decision itself differs (for example divert vs land).</p>
    <div class="bar"><label><input type="checkbox" id="onlyDiff"> Only rows where methods disagree</label></div>
    <div class="tbl-wrap"><table id="dispatch"></table></div>
  </section>
  <section class="card">
    <h2>Timeline</h2>
    <p class="sub">Runways (each bar spans the wake separation behind the movement), stand occupancy (incl. the 5 min clearing buffer) and tug jobs by home zone (drive out, push, drive back). Hover or tap a bar.</p>
    <div class="bar"><div class="seg" id="ganttSeg" role="group" aria-label="Method"></div></div>
    <div class="legend" id="ganttLegend"></div>
    <div class="gantt"><div class="labels" id="ganttLabels"></div><div class="chart" id="ganttChart"></div></div>
  </section>
  <section class="card">
    <h2>Per-flight plan</h2>
    <div class="bar">
      <div class="seg" id="kindSeg" role="group" aria-label="Flights"><button data-kind="DEP">Departures</button><button data-kind="ARR">Arrivals</button></div>
      <select id="fMethod" aria-label="Method"></select>
      <select id="fZone" aria-label="Zone"></select>
      <span class="sub" id="rowCount" style="margin:0"></span>
    </div>
    <div class="tbl-wrap"><table id="flights"></table></div>
  </section>
</main>
<footer>
  <h2>Cost assumptions</h2>
  <p>Only the delay cost was given. Everything marked assumption is a placeholder from <code>auh_ops/config.py</code>.</p>
  <ul class="ass" id="assumptions"></ul>
  <p id="foot"></p>
</footer>
<div id="tip" role="tooltip"></div>
<script type="application/json" id="dashboard-data">__DATA__</script>
<script>
(function () {
"use strict";
var D = JSON.parse(document.getElementById("dashboard-data").textContent);
var COLORS = {greedy: "var(--s1)", or_cost: "var(--s2)", or_balanced: "var(--s3)"};
var ZN = {}; D.zones.forEach(function (z) { ZN[z.code] = z.name; });
var S = {view: 0, gantt: "or_balanced", kind: "DEP", method: "all", zone: "all", onlyDiff: false};

function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
function usd(x) { return "$" + Number(x).toLocaleString("en-US"); }
function num(x) { return Number(x).toLocaleString("en-US"); }
function el(id) { return document.getElementById(id); }
function V() { return D.views[S.view]; }
function seg(container, items, current, onPick) {
  container.innerHTML = items.map(function (it) {
    return '<button data-k="' + esc(it.k) + '" aria-pressed="' + (it.k === current) + '">' + esc(it.label) + "</button>";
  }).join("");
  container.querySelectorAll("button").forEach(function (b) { b.onclick = function () { onPick(b.getAttribute("data-k")); }; });
}

/* ---------- theme ---------- */
function setTheme(t) {
  if (t === "auto") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", t);
  document.querySelectorAll("#themeSeg button").forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-theme-set") === t); });
}
document.querySelectorAll("#themeSeg button").forEach(function (b) { b.onclick = function () { setTheme(b.getAttribute("data-theme-set")); }; });
setTheme("auto");

/* ---------- tooltip ---------- */
var tip = el("tip");
function showTip(e, text) {
  tip.textContent = text; tip.style.display = "block";
  var x = Math.min(e.clientX + 12, window.innerWidth - tip.offsetWidth - 8), y = e.clientY + 14;
  if (y + tip.offsetHeight > window.innerHeight - 8) y = e.clientY - tip.offsetHeight - 10;
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
document.addEventListener("pointermove", function (e) {
  var t = e.target.closest && e.target.closest("[data-tip]");
  if (t) showTip(e, t.getAttribute("data-tip")); else if (e.pointerType === "mouse") tip.style.display = "none";
});
document.addEventListener("pointerdown", function (e) {
  var t = e.target.closest && e.target.closest("[data-tip]");
  if (t) showTip(e, t.getAttribute("data-tip")); else tip.style.display = "none";
});

/* ---------- static parts ---------- */
el("title").textContent = D.title;
el("synthetic").textContent = D.synthetic;
el("assumptions").innerHTML = D.assumptions.map(function (a) {
  return "<li>" + esc(a.item) + ": <strong>" + esc(a.value) + "</strong> <span class=\"tag\">" + esc(a.basis) + "</span></li>";
}).join("") + "<li>Airborne holding fuel per minute: " + D.hold_fuel.map(function (h) { return esc(h.ac) + " $" + h.usd_per_min; }).join(", ") + ' <span class="tag">assumption</span></li>';

/* ---------- comparison (raw vs plan) ---------- */
function renderCompare() {
  var c = D.comparison;
  if (!c) { el("compareCard").hidden = true; return; }
  el("compareCard").hidden = false;
  var h = '<p class="sub">Plan: ' + esc(c.plan.source) + ", generated " + esc(c.plan.generated_at) + '. Use the switch at the top to see every chart below for either input.</p><div class="scroll"><table class="cmp"><thead><tr><th>Measure</th>';
  c.methods.forEach(function (m) { h += '<th class="n" colspan="3"><span class="dot" style="background:' + COLORS[m.key] + '"></span> ' + esc(m.name) + "</th>"; });
  h += "</tr><tr><th></th>";
  c.methods.forEach(function () { h += '<th class="n">Raw</th><th class="n">Plan</th><th class="n">Change</th>'; });
  h += "</tr></thead><tbody>";
  c.rows.forEach(function (r) {
    h += "<tr><td>" + esc(r.label) + "</td>";
    c.methods.forEach(function (m) {
      var v = r.values[m.key], d = v.change;
      var cls = r.lower_is_better && typeof d === "number" && d !== 0 ? (d > 0 ? "up" : "down") : "";
      h += '<td class="n">' + esc(v.raw_txt) + '</td><td class="n">' + esc(v.plan_txt) + '</td><td class="n ' + cls + '">' + esc(v.change_txt) + "</td>";
    });
    h += "</tr>";
  });
  h += "</tbody></table></div>";
  if (c.actions && c.actions.length) {
    h += '<h3 style="font-size:.95rem;margin:14px 0 4px">Plan actions</h3><div class="scroll"><table><thead><tr><th>Flight</th><th>Action</th><th>STD</th><th>TOBT</th><th>Tail / type</th><th>Note</th></tr></thead><tbody>';
    c.actions.forEach(function (a) {
      var tail = a.action === "SWAP" ? a.old_tail + " " + a.old_ac + " \u2192 " + a.tail + " " + a.ac : (a.tail || "-");
      h += "<tr><td>" + esc(a.flight) + " " + esc(a.dest) + '</td><td><span class="tag">' + esc(a.action) + "</span></td><td>" + esc(a.std) + "</td><td>" + esc(a.tobt || "-") + "</td><td>" + esc(tail) + '</td><td style="white-space:normal;min-width:220px">' + esc(a.note) + "</td></tr>";
    });
    h += "</tbody></table></div>";
  }
  if (c.flights && c.flights.length) {
    h += '<h3 style="font-size:.95rem;margin:14px 0 4px">TSAT and CTOT per departure that changed</h3><p class="sub">Departures with a plan action first, then any other whose TSAT or CTOT outcome differs between the two runs of a method (small shifts there are the solver re-balancing the bank). Raw \u2192 plan.</p><div class="tbl-wrap"><table><thead><tr><th>Flight</th><th>Action</th><th>STD</th><th>TOBT</th><th>CTOT</th>';
    c.methods.forEach(function (m) { h += '<th><span class="dot" style="background:' + COLORS[m.key] + '"></span> ' + esc(m.name) + "</th>"; });
    h += "</tr></thead><tbody>";
    c.flights.forEach(function (f) {
      h += "<tr><td>" + esc(f.flight) + " " + esc(f.dest) + "</td><td>" + (f.action === "NONE" ? "-" : '<span class="tag">' + esc(f.action) + "</span>") + "</td><td>" + esc(f.std) + "</td><td>" + esc(f.tobt) + "</td><td>" + esc(f.ctot || "-") + "</td>";
      c.methods.forEach(function (m) {
        var x = f.cells[m.key], ct = "";
        if (f.ctot) ct = " \u00b7 CTOT " + (x.raw_ctot || "-") + " \u2192 " + (x.plan_ctot === "missed" ? '<span class="missed">missed</span>' : esc(x.plan_ctot || "-"));
        h += "<td>" + esc(x.raw_tsat) + " \u2192 " + esc(x.plan_tsat) + (x.shift ? " (" + (x.shift > 0 ? "+" : "") + x.shift + ")" : "") + ct + "</td>";
      });
      h += "</tr>";
    });
    h += "</tbody></table></div>";
  }
  if (c.notes && c.notes.length) h += '<ul class="ass">' + c.notes.map(function (n) { return "<li>" + esc(n) + "</li>"; }).join("") + "</ul>";
  el("compare").innerHTML = h;
}

/* ---------- tiles ---------- */
function renderTiles() {
  var v = V(), ms = v.methods;
  el("tilesSub").textContent = v.counts.arrivals + " arrivals, " + v.counts.departures + " departures. Delay costs $" + D.delay_usd_per_min + " per minute. Green dot = best of the three.";
  var stats = [
    ["Diversions", "diversions", function (x) { return num(x); }],
    ["Delay minutes", "delay_min", function (x) { return num(x); }],
    ["Missed CTOTs", "ctot_miss", function (x) { return num(x); }],
    ["Worst zone, average delay", "worst_zone_avg_delay", function (x, m) { return x.toFixed(1) + " min (" + ZN[m.worst_zone] + ")"; }],
    ["Worst single flight delay", "max_flight_delay", function (x, m) { return x + " min (" + m.worst_flight + ")"; }]
  ];
  function best(key) { return Math.min.apply(null, ms.map(function (m) { return m.metrics[key]; })); }
  el("tiles").innerHTML = ms.map(function (m) {
    var mt = m.metrics, bt = best("total_usd");
    var h = '<div class="tile"><h3><span class="dot" style="background:' + COLORS[m.key] + '"></span>' + esc(m.name) + "</h3>";
    h += '<div class="hero' + (mt.total_usd === bt ? " best" : "") + '" data-total="' + mt.total_usd + '">' + usd(mt.total_usd) + '</div><div class="sub" style="margin:0">total cost</div><dl>';
    stats.forEach(function (s) {
      var b = best(s[1]) === mt[s[1]];
      h += "<dt>" + s[0] + '</dt><dd class="' + (b ? "best" : "") + '">' + esc(s[2](mt[s[1]], mt)) + "</dd>";
    });
    return h + '</dl><div class="sub" style="margin:6px 0 0">Solver: ' + esc(m.status) + ", " + m.seconds + "s</div></div>";
  }).join("");
}

/* ---------- zone chart ---------- */
function renderZones() {
  var v = V(), ms = v.methods, zs = D.zones;
  el("zoneLegend").innerHTML = ms.map(function (m) { return '<span><span class="sw" style="background:' + COLORS[m.key] + '"></span>' + esc(m.name) + "</span>"; }).join("");
  var W = Math.max(280, Math.min(900, el("zoneChart").clientWidth || 640)), H = 280, L = 34, R = 6, T = 22, B = 34;
  var maxV = 0; ms.forEach(function (m) { zs.forEach(function (z) { maxV = Math.max(maxV, m.metrics.zones[z.code].avg_delay); }); });
  var step = maxV > 20 ? 5 : 2, top = Math.max(step, Math.ceil(maxV / step) * step);
  var y = function (val) { return T + (H - T - B) * (1 - val / top); };
  var gw = (W - L - R) / zs.length, bw = Math.min(34, (gw - 24) / ms.length - 2);
  var s = '<svg width="' + W + '" height="' + H + '" role="img" aria-label="Average delay per zone by method">';
  for (var g = 0; g <= top; g += step) s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(g) + '" y2="' + y(g) + '" stroke="var(--grid)"/><text x="' + (L - 6) + '" y="' + (y(g) + 4) + '" text-anchor="end">' + g + "</text>";
  s += '<text x="' + L + '" y="12">min</text>';
  zs.forEach(function (z, zi) {
    var x0 = L + zi * gw + (gw - ms.length * (bw + 2)) / 2;
    ms.forEach(function (m, mi) {
      var val = m.metrics.zones[z.code].avg_delay, x = x0 + mi * (bw + 2), yy = y(val), h = Math.max(0, y(0) - yy);
      var isWorst = m.metrics.worst_zone === z.code;
      var tipTxt = m.name + "\n" + z.name + ": " + val.toFixed(1) + " min average\nworst flight " + m.metrics.zones[z.code].max_delay + " min, " + m.metrics.zones[z.code].over_30 + " over 30 min";
      var r = Math.min(4, bw / 2, h);
      s += '<g data-tip="' + esc(tipTxt) + '"><rect x="' + (x - 1) + '" y="' + T + '" width="' + (bw + 2) + '" height="' + (H - T - B) + '" fill="transparent"/>';
      s += '<path d="M' + x + "," + y(0) + "V" + (yy + r) + "Q" + x + "," + yy + " " + (x + r) + "," + yy + "H" + (x + bw - r) + "Q" + (x + bw) + "," + yy + " " + (x + bw) + "," + (yy + r) + "V" + y(0) + 'Z" fill="' + COLORS[m.key] + '"/></g>';
      if (isWorst) s += '<text class="lbl" x="' + (x + bw / 2) + '" y="' + (yy - 5) + '" text-anchor="middle">' + val.toFixed(1) + "</text>";
    });
    s += '<text class="lbl" x="' + (L + zi * gw + gw / 2) + '" y="' + (H - 12) + '" text-anchor="middle">' + esc(z.name) + "</text>";
  });
  s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(0) + '" y2="' + y(0) + '" stroke="var(--axis)"/></svg>';
  el("zoneChart").innerHTML = s + '<p class="sub">Labelled bar: each method\'s worst zone. Full figures below.</p>';
  var t = "<thead><tr><th>Zone</th>" + ms.map(function (m) { return '<th class="n">' + esc(m.name) + "</th>"; }).join("") + "</tr></thead><tbody>";
  zs.forEach(function (z) {
    t += "<tr><td>" + esc(z.name) + "</td>" + ms.map(function (m) {
      var q = m.metrics.zones[z.code];
      return '<td class="n">' + q.avg_delay.toFixed(1) + " avg / " + q.max_delay + " max / " + q.over_30 + " over 30</td>";
    }).join("") + "</tr>";
  });
  el("zoneTable").innerHTML = t + "</tbody>";
}

/* ---------- dispatch ---------- */
function renderDispatch() {
  var v = V(), ms = v.methods;
  var h = "<thead><tr><th>Flight</th><th>Type</th><th>ETA</th><th class=\"n\">Fuel to hold</th>" + ms.map(function (m) { return '<th><span class="dot" style="background:' + COLORS[m.key] + '"></span> ' + esc(m.name) + "</th>"; }).join("") + "<th></th></tr></thead><tbody>";
  v.dispatch.forEach(function (r) {
    if (S.onlyDiff && !r.disagree) return;
    h += "<tr" + (r.disagree ? ' class="diff' + (r.disagree === "decision" ? " strong" : "") + '"' : "") + "><td>" + esc(r.flight) + " " + esc(r.origin) + (r.critical ? ' <span class="tag">low fuel</span>' : "") + "</td><td>" + esc(r.ac) + "</td><td>" + esc(r.eta) + '</td><td class="n">' + r.max_hold + " min</td>";
    ms.forEach(function (m) {
      var c = r.cells[m.key];
      if (c.action === "divert") h += '<td class="divert">DIVERT</td>';
      else h += "<td>" + (c.hold ? "hold " + c.hold + " min" : "land") + ", " + esc(c.landing) + ", " + esc(c.stand) + (c.stand_changed ? " (moved)" : "") + "</td>";
    });
    h += "<td>" + (r.disagree === "decision" ? "decision differs" : r.disagree === "hold" ? "hold minutes differ" : "") + "</td></tr>";
  });
  el("dispatch").innerHTML = h + "</tbody>";
}
el("onlyDiff").onchange = function () { S.onlyDiff = this.checked; renderDispatch(); };

/* ---------- gantt ---------- */
function renderGantt() {
  var v = V();
  seg(el("ganttSeg"), v.methods.map(function (m) { return {k: m.key, label: m.name}; }), S.gantt, function (k) { S.gantt = k; renderGantt(); });
  var m = v.methods.filter(function (x) { return x.key === S.gantt; })[0], tl = m.timeline;
  el("ganttLegend").innerHTML = [["var(--arr)", "landing"], ["var(--dep)", "take-off"], ["var(--stand)", "aircraft on stand"], ["var(--parked)", "parked all window"], ["var(--loan)", "tug on loan to another zone"], ["var(--closed)", "runway closed / tugs out of service"]]
    .map(function (x) { return '<span><span class="sw" style="background:' + x[0] + '"></span>' + x[1] + "</span>"; }).join("");
  var PX = 3.2, w0 = v.window.start, w1 = v.window.end, W = (w1 - w0) * PX + 40, RH = 18, SH = 13, LW = window.innerWidth < 600 ? 86 : 112;
  var X = function (t) { return 20 + (Math.max(w0, Math.min(w1, t)) - w0) * PX; };
  var rows = [];  // {label, h, items:[{x0,x1,fill,tip,text}]}
  [D.runways.arr, D.runways.dep].forEach(function (rw) {
    var items = [];
    v.closures.filter(function (c) { return c.rwy === rw; }).forEach(function (c) { items.push({a: c.start, b: c.end, fill: "var(--closed)", tip: "Runway " + rw + " closed " + c.span}); });
    tl.runway.filter(function (e) { return e.rwy === rw; }).forEach(function (e) {
      items.push({a: e.t, b: e.t + e.sep, fill: e.kind === "ARR" ? "var(--arr)" : "var(--dep)", tip: (e.kind === "ARR" ? "Landing " : "Take-off ") + e.flight + " (" + e.ac + ") " + e.hhmm + "\nrunway blocked " + e.sep + " min (wake separation)"});
    });
    rows.push({label: "Runway " + rw + (rw === D.runways.arr ? " arr" : " dep"), h: RH, items: items, group: "Runways"});
  });
  D.zones.forEach(function (z) {
    z.stands.forEach(function (st) {
      var items = tl.stands.filter(function (b) { return b.stand === st; }).map(function (b) {
        var parked = b.flight === "parked";
        return {a: b.start, b: b.end, fill: parked ? "var(--parked)" : "var(--stand)", text: parked ? "" : b.flight, tip: parked ? "Stand " + st + ": aircraft parked all window" : "Stand " + st + ": " + b.flight + " " + b.span};
      });
      rows.push({label: st, h: SH, items: items, group: z.name});
    });
  });
  D.zones.forEach(function (z) {
    var jobs = tl.tugs.filter(function (j) { return j.pool === z.code; }).sort(function (a, b) { return a.start - b.start; });
    var lanes = [];
    var outs = v.outages.filter(function (o) { return o.pool === z.code; });
    outs.forEach(function (o) { for (var k = 0; k < o.count; k++) lanes.push([{a: o.start, b: o.end, fill: "var(--closed)", tip: z.name + ": tug out of service " + o.span}]); });
    jobs.forEach(function (j) {
      var it = {a: j.start, b: j.end, fill: j.loan ? "var(--loan)" : "var(--stand)", text: j.flight, tip: "Tug from " + z.name + (j.loan ? " on loan to " + ZN[j.zone] : "") + "\n" + j.flight + " " + j.span};
      for (var k = 0; k < lanes.length; k++) { var last = lanes[k][lanes[k].length - 1]; if (last.b <= j.start) { lanes[k].push(it); return; } }
      lanes.push([it]);
    });
    if (!lanes.length) lanes.push([]);
    lanes.forEach(function (ln, k) { rows.push({label: k === 0 ? z.name.split(" ")[0] + " (" + z.tugs + " tugs)" : "", h: SH, items: ln, group: "Tug pools"}); });
  });
  var y = 22, chart = "", labels = "", lastGroup = "";
  var totalH = 22 + rows.reduce(function (s, r) { return s + r.h + 2; }, 0) + rows.length * 0 + 60;
  chart += '<svg width="' + W + '" height="' + totalH + '">';
  v.window.ticks.forEach(function (t) { chart += '<line x1="' + X(t.t) + '" x2="' + X(t.t) + '" y1="16" y2="' + totalH + '" stroke="var(--grid)"/><text x="' + X(t.t) + '" y="12" text-anchor="middle">' + t.hhmm + "</text>"; });
  labels += '<svg width="' + LW + '" height="' + totalH + '">';
  rows.forEach(function (r) {
    if (r.group !== lastGroup) { y += 8; labels += '<text class="lbl" x="4" y="' + (y + 2) + '" style="font-weight:600">' + esc(r.group) + "</text>"; y += 8; lastGroup = r.group; }
    labels += '<text x="' + (LW - 6) + '" y="' + (y + r.h - 3) + '" text-anchor="end">' + esc(r.label) + "</text>";
    chart += '<line x1="0" x2="' + W + '" y1="' + (y + r.h + 1) + '" y2="' + (y + r.h + 1) + '" stroke="var(--grid)" stroke-opacity=".5"/>';
    r.items.forEach(function (it) {
      var x0 = X(it.a), x1 = X(it.b), w = Math.max(2, x1 - x0);
      chart += '<g data-tip="' + esc(it.tip) + '"><rect x="' + x0 + '" y="' + (y + 1) + '" width="' + w + '" height="' + (r.h - 2) + '" rx="2" fill="' + it.fill + '" stroke="var(--surface)" stroke-width="1"/>';
      if (it.text && w > 34) chart += '<text x="' + (x0 + 3) + '" y="' + (y + r.h - 3) + '" style="font-size:9px;fill:' + (it.fill === "var(--loan)" ? "#fff" : "var(--stand-ink)") + '">' + esc(it.text) + "</text>";
      chart += "</g>";
    });
    y += r.h + 2;
  });
  chart += "</svg>"; labels += "</svg>";
  el("ganttChart").innerHTML = chart.replace('height="' + totalH + '"', 'height="' + (y + 10) + '"');
  el("ganttLabels").innerHTML = labels.replace('height="' + totalH + '"', 'height="' + (y + 10) + '"');
}

/* ---------- per-flight table ---------- */
function renderFlights() {
  var v = V();
  seg(el("kindSeg"), [{k: "DEP", label: "Departures"}, {k: "ARR", label: "Arrivals"}], S.kind, function (k) { S.kind = k; renderFlights(); });
  el("fMethod").innerHTML = '<option value="all">All methods</option>' + v.methods.map(function (m) { return '<option value="' + m.key + '"' + (S.method === m.key ? " selected" : "") + ">" + esc(m.name) + "</option>"; }).join("");
  el("fZone").innerHTML = '<option value="all">All zones</option>' + D.zones.map(function (z) { return '<option value="' + z.code + '"' + (S.zone === z.code ? " selected" : "") + ">" + esc(z.name) + "</option>"; }).join("");
  var names = {}; v.methods.forEach(function (m) { names[m.key] = m.name; });
  var rows = v.rows.filter(function (r) { return r.kind === S.kind && (S.method === "all" || r.method === S.method) && (S.zone === "all" || r.zone === S.zone); });
  var h;
  if (S.kind === "DEP") {
    var tails = v.rows.some(function (r) { return r.kind === "DEP" && r.tail; });
    h = '<thead><tr><th>Method</th><th>Flight</th><th>To</th><th>Type</th>' + (tails ? "<th>Tail</th>" : "") + '<th>STD</th><th>TOBT</th><th>TSAT</th><th>Take-off</th><th>CTOT</th><th class="n">Delay</th><th>Stand</th><th>Tug zone</th><th class="n">Cost</th></tr></thead><tbody>';
    rows.forEach(function (r) {
      var ctot = r.ctot ? r.ctot + " " + (r.ctot_status === "missed" ? '<span class="missed">missed</span>' : esc(r.ctot_status)) : "-";
      h += '<tr><td><span class="dot" style="background:' + COLORS[r.method] + '"></span> ' + esc(names[r.method]) + "</td><td>" + esc(r.flight) + "</td><td>" + esc(r.route) + "</td><td>" + esc(r.ac) + "</td>" + (tails ? "<td>" + esc(r.tail || "-") + "</td>" : "") + "<td>" + r.std + "</td><td>" + r.tobt + "</td>";
      if (r.status) h += '<td colspan="2">' + esc(r.status) + "</td><td>" + (r.ctot || "-") + '</td><td class="n">-</td><td>-</td><td>-</td>';
      else h += "<td>" + r.tsat + "</td><td>" + r.takeoff + "</td><td>" + ctot + '</td><td class="n">' + r.delay_min + "</td><td>" + esc(r.stand) + "</td><td>" + esc(ZN[r.tug]) + (r.tug_loan ? ' <span class="tag">loan</span>' : "") + "</td>";
      h += '<td class="n">' + usd(r.cost_usd) + "</td></tr>";
    });
  } else {
    h = '<thead><tr><th>Method</th><th>Flight</th><th>From</th><th>Type</th><th>STA</th><th>ETA</th><th>Landing</th><th>On-block</th><th class="n">Hold</th><th class="n">Delay</th><th>Stand</th><th class="n">Cost</th></tr></thead><tbody>';
    rows.forEach(function (r) {
      h += '<tr><td><span class="dot" style="background:' + COLORS[r.method] + '"></span> ' + esc(names[r.method]) + "</td><td>" + esc(r.flight) + "</td><td>" + esc(r.route) + "</td><td>" + esc(r.ac) + "</td><td>" + r.sta + "</td><td>" + r.eta + "</td>";
      if (r.status) h += '<td colspan="2" class="divert">DIVERTED</td><td class="n">' + r.hold + '</td><td class="n">-</td><td>-</td>';
      else h += "<td>" + r.landing + "</td><td>" + r.onblock + '</td><td class="n">' + r.hold + '</td><td class="n">' + r.delay_min + "</td><td>" + esc(r.stand) + (r.stand !== r.planned_stand ? " (was " + esc(r.planned_stand) + ")" : "") + "</td>";
      h += '<td class="n">' + usd(r.cost_usd) + "</td></tr>";
    });
  }
  el("flights").innerHTML = h + "</tbody>";
  el("rowCount").textContent = rows.length + " rows";
}
el("fMethod").onchange = function () { S.method = this.value; renderFlights(); };
el("fZone").onchange = function () { S.zone = this.value; renderFlights(); };

/* ---------- views ---------- */
function renderAll() {
  var v = V();
  el("viewSeg").hidden = D.views.length < 2;
  seg(el("viewSeg"), D.views.map(function (x, i) { return {k: String(i), label: x.label}; }), String(S.view), function (k) { S.view = Number(k); renderAll(); });
  el("viewNote").textContent = (v.note ? v.note + " " : "") + "Scenario: " + v.scenario + ". " + v.events.join(" ");
  el("foot").textContent = "Generated by auh_ops (python -m auh_ops). All figures come from the shared evaluator in auh_ops/solution.py.";
  renderCompare(); renderTiles(); renderZones(); renderDispatch(); renderGantt(); renderFlights();
}
renderAll();
var lastW = window.innerWidth;
window.addEventListener("resize", function () {
  if (Math.abs(window.innerWidth - lastW) < 40) return;
  lastW = window.innerWidth; renderZones(); renderGantt();
});
})();
</script>
</body>
</html>
"""
