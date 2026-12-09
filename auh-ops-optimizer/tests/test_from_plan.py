"""--from-plan: a scenario built straight from a published plan, not mapped onto a built-in one."""

import copy
import json
import re
from pathlib import Path

import pytest

from auh_ops import config
from auh_ops.__main__ import main
from auh_ops.airport import AIRCRAFT, STANDS, UNKNOWN_TYPE_FALLBACK, map_type
from auh_ops.dashboard import build_view, embedded_data
from auh_ops.data import PlanError, disruption, generate, load_plan, to_utc
from auh_ops.from_plan import build_from_plan
from auh_ops.greedy import solve_greedy
from auh_ops.model import solve_cp
from auh_ops.solution import evaluate, validate

from conftest import LIMIT

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "from_plan_example.json"


@pytest.fixture(scope="module")
def doc():
    return json.loads(EXAMPLE.read_text())


@pytest.fixture(scope="module")
def fscn():
    return build_from_plan(EXAMPLE)


@pytest.fixture(scope="module")
def fsols(fscn):
    return [solve_greedy(fscn), solve_cp(fscn, "cost", LIMIT, 4), solve_cp(fscn, "balanced", LIMIT, 4)]


def _hub(doc, action=None):
    return [f for f in doc["flights"] if f["dep"] == "AUH" and (action is None or f["action"] == action)]


def test_example_is_synthetic_and_not_in_any_builtin_scenario(doc):
    for f in doc["flights"]:
        assert re.fullmatch(r"SX\d{4}", f["flight"]) and re.fullmatch(r"Z\d{2}", f["tail"])
    builtin = set()
    for scn in (generate(7), disruption(7)):
        builtin |= {d.flight for d in scn.departures.values()} | {a.flight for a in scn.arrivals.values()}
        builtin |= {d.tail for d in scn.departures.values()} | {a.tail for a in scn.arrivals.values()}
    assert not builtin & ({f["flight"] for f in doc["flights"]} | {f["tail"] for f in doc["flights"]})
    with pytest.raises(PlanError, match="not a departure in scenario"):   # so --plan cannot use it
        load_plan(disruption(7), EXAMPLE)
    actions = [f["action"] for f in _hub(doc)]
    assert {"NONE", "RETIME", "SWAP", "CANCEL"} <= set(actions)
    assert any(f["dep"] != "AUH" for f in doc["flights"])


def test_departures_come_from_the_plan(fscn, doc):
    live = [f for f in _hub(doc) if f["action"] != "CANCEL"]
    assert len(fscn.departures) == len(fscn.arrivals) == len(live)
    by_flight = {d.flight: d for d in fscn.departures.values()}
    assert set(by_flight) == {f["flight"] for f in live}
    for f in live:
        d = by_flight[f["flight"]]
        assert to_utc(d.std, fscn.origin_utc) == f["std_utc"] and to_utc(d.tobt, fscn.origin_utc) == f["tobt_utc"]
        assert (d.dest, d.tail, d.ac) == (f["arr"], f["tail"], map_type(f["aircraft_type"])[0])
        assert d.ctot is None and d.initial_stand is None
        # Synthetic inbound: same tail and type, due on-block MTT + buffer before the TOBT.
        a = fscn.arrivals[d.inbound]
        assert a.rotation == d.id and (a.tail, a.ac) == (d.tail, d.ac) and a.flight == f"{d.flight}-IN"
        assert a.sta <= d.tobt - AIRCRAFT[d.ac].mtt - config.FROM_PLAN_TURN_BUFFER_MIN
        assert a.eta >= 0 and a.max_hold == config.FROM_PLAN_INBOUND_HOLD_MIN
        assert STANDS[a.planned_stand].fits(AIRCRAFT[a.ac].size) and d.planned_zone == STANDS[a.planned_stand].zone
    # Minute 0 is 06:00 local (02:00 UTC) on the plan's day.
    assert fscn.origin_utc.isoformat() == "2026-03-02T02:00:00+00:00"
    assert fscn.parked == [] and not fscn.runway_closures and not fscn.tug_outages
    assert "synthetic" in fscn.data_note


def test_synthetic_inbounds_fit_the_arrival_runway_without_holding(fscn):
    etas = sorted((a.eta, AIRCRAFT[a.ac].sep) for a in fscn.arrivals.values())
    assert all(t2 >= t1 + sep for (t1, sep), (t2, _) in zip(etas, etas[1:]))


def test_a_dense_bank_does_not_divert_synthetic_inbounds(doc):
    # 20 departures at the same minute: their inbounds would need 40 min of runway at once.
    tmpl = {"dep": "AUH", "arr": "CAI", "std_utc": "2026-03-02T06:00:00Z", "tobt_utc": "2026-03-02T06:00:00Z",
            "aircraft_type": "A320", "action": "NONE"}
    dense = {**doc, "flights": [{**tmpl, "flight": f"SX{3001 + k}", "tail": f"Z{k + 50}"} for k in range(20)]}
    scn = build_from_plan(dense)
    for sol in (solve_greedy(scn), solve_cp(scn, "cost", 5, 4)):
        assert validate(scn, sol) == [] and evaluate(scn, sol).get("diversions", 0) == 0, sol.method
        assert all(not r.cancelled for r in sol.deps.values())


def test_all_methods_solve_and_validate(fscn, fsols):
    for sol in fsols:
        assert validate(fscn, sol) == [], sol.method


def test_evaluator_matches_the_objective_to_the_dollar(fscn, fsols):
    for sol in fsols[1:]:
        assert evaluate(fscn, sol)["total_usd"] == sol.objective, sol.method


def test_cancellations_get_no_tsat(fscn, fsols, doc):
    cancelled = {f["flight"] for f in _hub(doc, "CANCEL")}
    assert cancelled
    assert not cancelled & {d.flight for d in fscn.departures.values()}
    assert {a["flight"] for a in fscn.plan_actions if a["action"] == "CANCEL"} == cancelled
    view = build_view("plan", "Built from the published plan", fscn, [(s, evaluate(fscn, s)) for s in fsols])
    rows = [r for r in view["rows"] if r["flight"] in cancelled]
    assert len(rows) == len(cancelled) * len(fsols)
    for r in rows:
        assert r["tsat"] == "" and r["takeoff"] == "" and r["cost_usd"] == 0 and r["status"] == "cancelled by network plan"


def test_tsat_never_before_tobt(fscn, fsols):
    assert any(d.tobt > d.std for d in fscn.departures.values())   # the example has retimes
    for sol in fsols:
        for did, r in sol.deps.items():
            assert not r.cancelled
            d = fscn.departures[did]
            assert r.offblock >= d.tobt >= d.std, (sol.method, d.flight)


def test_unknown_types_map_as_documented(fscn, doc):
    assert map_type("A388") == ("A388", "fleet")
    assert map_type("a20n") == ("A320", "alias") and map_type("B788") == ("B789", "alias")
    assert map_type("A380") == ("A388", "alias") and map_type("B748") == ("A388", "alias")   # code F stays F
    assert map_type("XK7") == (UNKNOWN_TYPE_FALLBACK, "fallback") == ("B77W", "fallback")
    line = next(f for f in _hub(doc) if f["aircraft_type"] == "XK7")
    d = next(d for d in fscn.departures.values() if d.flight == line["flight"])
    assert d.ac == "B77W" and fscn.arrivals[d.inbound].ac == "B77W"
    assert {"type": "XK7", "as": "B77W", "rule": "fallback"} in fscn.plan["types_mapped"]
    assert any("XK7" in e and "B77W" in e for e in fscn.events)


def test_dep_is_matched_without_case_or_spaces(doc):
    lower = {**doc, "flights": [{**f, "dep": " auh"} if f["dep"] == "AUH" else f for f in doc["flights"]]}
    assert len(build_from_plan(lower).departures) == len(build_from_plan(doc).departures)


def test_lines_for_other_stations_are_ignored(fscn, doc):
    others = [f for f in doc["flights"] if f["dep"] != "AUH"]
    assert others and fscn.plan["ignored_other_stations"] == len(others)
    assert not {f["flight"] for f in others} & {d.flight for d in fscn.departures.values()}


def test_a_file_with_no_hub_departures_is_refused(doc):
    no_hub = {**doc, "flights": [{**f, "dep": "MCT"} for f in doc["flights"]]}
    with pytest.raises(PlanError, match="no AUH departures to plan.*none departing AUH"):
        build_from_plan(no_hub)
    all_cancelled = {**doc, "flights": [{**f, "action": "CANCEL"} for f in _hub(doc)]}
    with pytest.raises(PlanError, match="no AUH departures to plan.*cancelled"):
        build_from_plan(all_cancelled)


def test_cli_refuses_a_file_with_no_hub_departures(tmp_path, doc, capsys):
    bad = tmp_path / "plan.json"
    bad.write_text(json.dumps({**doc, "flights": [f for f in doc["flights"] if f["dep"] != "AUH"]}))
    assert main(["--from-plan", str(bad), "--out", str(tmp_path)]) == 2
    assert "no AUH departures to plan" in capsys.readouterr().err
    assert not list(tmp_path.glob("report_*.md"))


def _bad(doc, **changes):
    out = copy.deepcopy(doc)
    line = next(f for f in out["flights"] if f["dep"] == "AUH" and f["action"] == "NONE")
    line.update(changes)
    return out


@pytest.mark.parametrize("make,message", [
    (lambda d: {**d, "source": "crew-tool"}, "source must be"),
    (lambda d: _bad(d, tobt_utc="2026-03-02T01:00:00Z"), "before STD"),
    (lambda d: _bad(d, tobt_utc="2026-03-02T09:00:00+04:00"), "not UTC"),
    (lambda d: _bad(d, action="DELAY"), "not one of"),
    (lambda d: _bad(d, tail=""), "non-empty text"),
    (lambda d: {**d, "flights": d["flights"] + [_hub(d)[0]]}, "listed twice"),
    (lambda d: {**d, "flights": [{**f, "tail": "Z01"} if f["flight"] == "SX2002" else f for f in d["flights"]]},
     "too close for it to leave and come back"),
    (lambda d: {**d, "flights": d["flights"] + [{**_hub(d)[0], "std_utc": _hub(d)[0]["std_utc"].replace("Z", "+00:00")}]},
     "listed twice"),
    (lambda d: {**d, "flights": [{**f, "tail": "Z01", "aircraft_type": "A320"} if f["flight"] == "SX2031" else f
                                 for f in d["flights"]]}, "one aircraft has one type"),
    (lambda d: _bad(d, dep=["AUH"]), "dep must be text"),
    (lambda d: _bad(d, std_utc="0001-01-01T00:00:00Z", tobt_utc="0001-01-01T00:00:00Z"), "outside the years"),
    (lambda d: {**d, "flights": d["flights"] + [{**_hub(d)[0], "flight": "SX2999", "action": "CANCEL",
                                                  "std_utc": "2026-03-09T05:00:00Z", "tobt_utc": "2026-03-09T05:00:00Z"}]},
     "at most 36 h"),
], ids=["source", "tobt-before-std", "not-utc", "bad-action", "empty-tail", "twice", "tail-twice-too-close",
        "twice-other-utc-spelling", "tail-two-types", "dep-not-text", "year-out-of-range", "cancel-far-out"])
def test_malformed_plan_is_refused(doc, make, message):
    with pytest.raises(PlanError, match=message):
        build_from_plan(make(doc))


def test_cli_from_plan_writes_report_csvs_and_dashboard(tmp_path, capsys):
    out = tmp_path / "dash.html"
    assert main(["--from-plan", str(EXAMPLE), "--time-limit", "3", "--workers", "2",
                 "--out", str(tmp_path), "--html", str(out)]) == 0
    report = (tmp_path / "report_from_plan.md").read_text()
    assert "come from the published plan file" in report and "Synthetic data: flights" not in report
    assert len(list(tmp_path.glob("plan_from_plan_*.csv"))) == 3
    data = embedded_data(out.read_text())
    assert [v["key"] for v in data["views"]] == ["plan"] and data["comparison"] is None
    assert "published plan" in data["synthetic"]


def test_cli_refuses_plan_and_from_plan_together(tmp_path, capsys):
    assert main(["--plan", str(EXAMPLE), "--from-plan", str(EXAMPLE), "--out", str(tmp_path)]) == 2
    assert "cannot be combined" in capsys.readouterr().err
