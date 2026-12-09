"""Starting from a network-recovery tool's published day plan."""

import copy
import json
from pathlib import Path

import pytest

from auh_ops.__main__ import main
from auh_ops.compare import compare, render_comparison
from auh_ops.dashboard import TILE_KEYS, build_data, build_view, embedded_data, render_html
from auh_ops.data import PlanError, disruption, from_utc, load_plan, to_utc
from auh_ops.greedy import solve_greedy
from auh_ops.model import solve_cp
from auh_ops.solution import evaluate, validate

from conftest import LIMIT

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "published_plan.json"


@pytest.fixture(scope="module")
def doc():
    return json.loads(EXAMPLE.read_text())


@pytest.fixture(scope="module")
def plan_scn(scn):
    return load_plan(scn, EXAMPLE)


@pytest.fixture(scope="module")
def plan_sols(plan_scn):
    return [solve_greedy(plan_scn), solve_cp(plan_scn, "cost", LIMIT, 4), solve_cp(plan_scn, "balanced", LIMIT, 4)]


def _dep(scn, flight):
    return next(d for d in scn.departures.values() if d.flight == flight)


def test_example_plan_has_retimes_a_swap_and_a_cancel(doc):
    actions = [f["action"] for f in doc["flights"]]
    assert actions.count("RETIME") >= 3 and actions.count("SWAP") == 1 and actions.count("CANCEL") == 1
    assert doc["source"] == "network-recovery"


def test_loader_maps_every_field(scn, plan_scn, doc):
    raw = {d.flight: d for d in scn.departures.values()}
    for line in doc["flights"]:
        before = raw[line["flight"]]
        if line["action"] == "CANCEL":
            assert line["flight"] not in {d.flight for d in plan_scn.departures.values()}
            if before.inbound:
                assert plan_scn.arrivals[before.inbound].rotation is None   # inbound now terminates
            else:
                assert before.initial_stand in plan_scn.parked              # aircraft stays put
            continue
        d = _dep(plan_scn, line["flight"])
        assert d.std == before.std == from_utc(line["std_utc"])
        assert d.tobt == d.earliest_off == from_utc(line["tobt_utc"])
        assert d.tail == line["tail"] and d.ac == line["aircraft_type"]
        assert d.dest == line["arr"]
        if d.inbound:   # the inbound leg is flown by the same tail
            a = plan_scn.arrivals[d.inbound]
            assert (a.tail, a.ac) == (d.tail, d.ac)
    assert len(plan_scn.departures) == len(scn.departures) - 1
    assert {a["flight"] for a in plan_scn.plan_actions} == {f["flight"] for f in doc["flights"] if f["action"] != "NONE"}
    # The raw scenario is not touched.
    assert all(d.tobt is None for d in scn.departures.values())


def test_swap_on_a_turnaround_changes_the_inbound_too(scn, doc):
    d = next(d for d in scn.departures.values() if d.inbound and d.ac == "B78X")
    plan = copy.deepcopy(doc)
    line = next(f for f in plan["flights"] if f["flight"] == d.flight)
    line.update(action="SWAP", tail="T91", aircraft_type="B789")
    out = load_plan(scn, plan)
    a = out.arrivals[d.inbound]
    assert (out.departures[d.id].ac, a.ac, a.tail) == ("B789", "B789", "T91")
    assert scn.arrivals[d.inbound].ac == "B78X"


def test_swap_to_a_bigger_type_moves_the_turn_to_a_stand_that_fits(scn, doc):
    from auh_ops.airport import AIRCRAFT, STANDS
    d = next(d for d in scn.departures.values()
             if d.inbound and not STANDS[scn.arrivals[d.inbound].planned_stand].fits("F"))
    plan = copy.deepcopy(doc)
    line = next(f for f in plan["flights"] if f["flight"] == d.flight)
    line.update(action="SWAP", tail="T92", aircraft_type="A388")
    out = load_plan(scn, plan)
    for sol in (solve_greedy(out), solve_cp(out, "cost", 5, 4)):
        assert validate(out, sol) == [], sol.method
        r = sol.arrs[d.inbound]
        assert r.diverted or STANDS[r.stand].fits(AIRCRAFT["A388"].size)
    assert evaluate(out, sol)["total_usd"] == sol.objective


def test_all_methods_produce_valid_plans_from_the_plan(plan_scn, plan_sols):
    for sol in plan_sols:
        assert validate(plan_scn, sol) == [], sol.method
    for sol in plan_sols[1:]:
        assert evaluate(plan_scn, sol)["total_usd"] == sol.objective   # solver and evaluator agree to the dollar


def test_cancelled_flight_never_gets_a_tsat(scn, plan_scn, plan_sols):
    cancelled = [a for a in plan_scn.plan_actions if a["action"] == "CANCEL"]
    assert cancelled
    for a in cancelled:
        for sol in plan_sols:
            assert a["id"] not in sol.deps
    view = build_view("plan", "Published plan", plan_scn, [(s, evaluate(plan_scn, s)) for s in plan_sols])
    for row in view["rows"]:
        if row["flight"] in {a["flight"] for a in cancelled}:
            assert row["tsat"] == "" and row["takeoff"] == "" and row["cost_usd"] == 0


def test_tsat_never_before_tobt(plan_scn, plan_sols):
    retimed = [d for d in plan_scn.departures.values() if d.tobt is not None and d.tobt > d.std]
    assert retimed
    for sol in plan_sols:
        for did, r in sol.deps.items():
            if not r.cancelled:
                d = plan_scn.departures[did]
                assert r.offblock >= d.earliest_off >= d.std, (sol.method, d.flight)


def test_validator_catches_tsat_before_tobt(plan_scn, plan_sols):
    bad = copy.deepcopy(plan_sols[0])
    d = next(d for d in plan_scn.departures.values() if d.tobt is not None and d.tobt > d.std)
    bad.deps[d.id].offblock = d.tobt - 1
    assert any("TSAT before its TOBT" in e for e in validate(plan_scn, bad))


def test_comparison_in_report_and_dashboard(scn, greedy, cost_plan, balanced_plan, plan_scn, plan_sols):
    raw = [(s, evaluate(scn, s)) for s in (greedy, cost_plan, balanced_plan)]
    plan = [(s, evaluate(plan_scn, s)) for s in plan_sols]
    cmp = compare(scn, raw, plan_scn, plan)
    by_label = {r["label"]: r for r in cmp["rows"]}
    for (rs, rm), (ps, pm) in zip(raw, plan):
        key = {"Greedy FCFS": "greedy", "OR: lowest cost": "or_cost", "OR: balanced": "or_balanced"}[rs.method]
        for label, field in (("Total cost", "total_usd"), ("Missed CTOTs", "ctot_miss"),
                             ("Worst zone, average delay (min)", "worst_zone_avg_delay")):
            v = by_label[label]["values"][key]
            assert (v["raw"], v["plan"]) == (rm[field], pm[field])
    text = render_comparison(cmp)
    assert "## Published plan applied first" in text and "CANCEL" in text and "SWAP" in text
    # The retimed CTOT flight is listed with its CTOT outcome in both runs.
    assert any(f["action"] == "RETIME" and f["ctot"] for f in cmp["flights"])

    page = render_html(build_data([build_view("raw", "Raw schedule", scn, raw),
                                   build_view("plan", "Published plan", plan_scn, plan)], cmp))
    data = embedded_data(page)
    assert [v["key"] for v in data["views"]] == ["raw", "plan"]
    for view, (s_, results) in zip(data["views"], ((scn, raw), (plan_scn, plan))):
        for shown, (sol, m) in zip(view["methods"], results):
            assert {k: shown["metrics"][k] for k in TILE_KEYS} == {k: m.get(k, 0) for k in TILE_KEYS}
    assert data["comparison"]["plan"]["counts"]["CANCEL"] == 1


def _mutate(doc, flight=None, **changes):
    out = copy.deepcopy(doc)
    if flight is None:
        out.update(changes)
    else:
        line = next(f for f in out["flights"] if f["flight"] == flight)
        for k, v in changes.items():
            if v is ...:
                line.pop(k)
            else:
                line[k] = v
    return out


def _scheduled_tail(line):
    return next(d.tail for d in disruption(7).departures.values() if d.flight == line["flight"])


def _first(doc, action="NONE"):
    return next(f for f in doc["flights"] if f["action"] == action)


BAD_PLANS = [
    ("wrong source", lambda d: _mutate(d, source="crew-tool"), "source must be"),
    ("bad generated_at", lambda d: _mutate(d, generated_at="yesterday"), "generated_at"),
    ("no flights", lambda d: _mutate(d, flights=[]), "non-empty list"),
    ("flight missing", lambda d: {**d, "flights": d["flights"][1:]}, "missing from the plan"),
    ("unknown flight", lambda d: {**d, "flights": d["flights"] + [{**d["flights"][0], "flight": "SX9999"}]},
     "not a departure"),
    ("listed twice", lambda d: {**d, "flights": d["flights"] + [d["flights"][0]]}, "listed twice"),
    ("missing field", lambda d: _mutate(d, _first(d)["flight"], tail=...), "missing tail"),
    ("wrong origin", lambda d: _mutate(d, _first(d)["flight"], dep="DXB"), "AUH departures only"),
    ("wrong destination", lambda d: _mutate(d, _first(d)["flight"], arr="XXX"), "does not match the scheduled"),
    ("STD moved", lambda d: _mutate(d, _first(d)["flight"], std_utc="2026-01-15T09:00:00Z"), "std_utc"),
    ("not UTC", lambda d: _mutate(d, _first(d)["flight"], tobt_utc=_first(d)["tobt_utc"].replace("Z", "+04:00")),
     "not UTC"),
    ("not ISO", lambda d: _mutate(d, _first(d)["flight"], tobt_utc="soon"), "Invalid isoformat"),
    ("bad action", lambda d: _mutate(d, _first(d)["flight"], action="DELAY"), "not one of"),
    ("unknown type", lambda d: _mutate(d, _first(d, "SWAP")["flight"], aircraft_type="B747"), "unknown aircraft_type"),
    ("TOBT before STD", lambda d: _mutate(d, _first(d, "RETIME")["flight"],
                                          tobt_utc=to_utc(from_utc(_first(d, "RETIME")["std_utc"]) - 5)), "before STD"),
    ("NONE that changes", lambda d: _mutate(d, _first(d)["flight"], tail="T99"), "action NONE"),
    ("RETIME that swaps", lambda d: _mutate(d, _first(d, "RETIME")["flight"], tail="T99"), "use SWAP"),
    ("tail used twice", lambda d: _mutate(d, _first(d, "SWAP")["flight"], tail=_first(d)["tail"]), "also operates"),
    ("SWAP keeps the tail", lambda d: _mutate(d, _first(d, "SWAP")["flight"], tail=_scheduled_tail(_first(d, "SWAP"))),
     "tail is unchanged"),
    ("SWAP too big", lambda d: _mutate(d, _first(d, "SWAP")["flight"], aircraft_type="A388"), "does not fit stand"),
    ("not an object", lambda d: [d], "JSON object"),
    ("tail is not text", lambda d: _mutate(d, _first(d)["flight"], tail=["T01"]), "must be text"),
    ("generated_at not UTC", lambda d: _mutate(d, generated_at="2026-01-15T05:40:00"), "generated_at"),
    ("SWAP to a grounded tail", lambda d: _mutate(d, _first(d, "SWAP")["flight"],
                                                  tail=_scheduled_tail(_first(d, "CANCEL"))), "stays on stand"),
]


@pytest.mark.parametrize("name,make,message", BAD_PLANS, ids=[b[0] for b in BAD_PLANS])
def test_malformed_plan_is_refused(scn, doc, name, make, message):
    with pytest.raises(PlanError, match=message):
        load_plan(scn, make(doc))


def test_unreadable_plan_file_is_refused(scn, tmp_path):
    bad = tmp_path / "plan.json"
    bad.write_text("{not json")
    with pytest.raises(PlanError, match="cannot read"):
        load_plan(scn, bad)
    with pytest.raises(PlanError, match="cannot read"):
        load_plan(scn, tmp_path / "missing.json")


def test_cli_refuses_a_bad_plan_before_solving(tmp_path, doc, capsys):
    bad = tmp_path / "plan.json"
    bad.write_text(json.dumps(_mutate(doc, source="other")))
    assert main(["--scenario", "disruption", "--plan", str(bad), "--out", str(tmp_path)]) == 2
    assert "source must be" in capsys.readouterr().err
    assert not (tmp_path / "report_disruption.md").exists()


def test_cli_with_plan_writes_comparison_report_and_dashboard(tmp_path):
    out = tmp_path / "dash.html"
    assert main(["--scenario", "disruption", "--plan", str(EXAMPLE), "--time-limit", "3", "--workers", "2",
                 "--out", str(tmp_path), "--html", str(out)]) == 0
    report = (tmp_path / "report_disruption.md").read_text()
    assert "## Published plan applied first" in report
    assert (tmp_path / "report_disruption_plan.md").exists()
    data = embedded_data(out.read_text())
    assert [v["label"] for v in data["views"]] == ["Raw schedule", "Published plan"]
    assert data["comparison"]["rows"]
