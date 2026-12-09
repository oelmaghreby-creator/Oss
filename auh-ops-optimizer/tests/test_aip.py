"""--airport aip: the 173 real AUH stands from the public UAE AIP, with their hard rules."""

import copy
import json
from pathlib import Path

import pytest

from auh_ops import config
from auh_ops.__main__ import main
from auh_ops.airport import AIRCRAFT, STANDS, SYNTHETIC, get_airport, load_aip
from auh_ops.dashboard import build_view, embedded_data
from auh_ops.from_plan import build_from_plan
from auh_ops.greedy import solve_greedy
from auh_ops.model import solve_cp
from auh_ops.solution import evaluate, stand_occupancy, validate

from conftest import LIMIT

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "from_plan_example.json"
MARS = ["602", "605", "618", "619", "631", "633", "644", "646", "632", "634", "635", "641", "642", "643"]


@pytest.fixture(scope="module")
def aip():
    return load_aip()


@pytest.fixture(scope="module")
def ascn(aip):
    return build_from_plan(EXAMPLE, aip)


@pytest.fixture(scope="module")
def asols(ascn):
    return [solve_greedy(ascn), solve_cp(ascn, "cost", LIMIT, 4), solve_cp(ascn, "balanced", LIMIT, 4)]


def _plan(*flights):
    """A tiny hand-made plan: (flight, type, TOBT hh:mm UTC) per AUH departure."""
    return {"generated_at": "2026-03-02T01:00:00Z", "source": "network-recovery", "flights": [
        {"flight": f, "dep": "AUH", "arr": "CAI", "std_utc": f"2026-03-02T{t}:00Z", "tobt_utc": f"2026-03-02T{t}:00Z",
         "tail": f"Z{k + 60}", "aircraft_type": ac, "action": "NONE"} for k, (f, ac, t) in enumerate(flights)]}


def test_aip_airport_loads_173_stands_with_codes(aip):
    assert len(aip.stands) == 173
    assert all(s.size in "CDEF" for s in aip.stands.values())
    assert {s.size for s in aip.stands.values()} == {"C", "E", "F"}
    assert "AIP" in aip.source and "2026-11" in aip.source and "2026-08" in aip.source
    meta = json.loads((Path(config.__file__).parent / "aip" / "stand-capability.json").read_text())["meta"]
    assert meta["source"] == aip.source
    assert (aip.stands["609"].max_length, aip.stands["615"].max_length, aip.stands["618L"].max_length) == (74, 71, 43)
    assert not set(aip.stands) & set(STANDS)       # ids never collide with the synthetic layout


def test_zones_follow_the_documented_rule(aip):
    assert aip.zones == ["A1", "A2", "A3", "A4", "A5", "A7", "A8", "TAE", "TAN", "TAR", "TAS", "TAW"]
    z = {s: aip.stands[s].zone for s in aip.stands}
    assert (z["101"], z["222"], z["419"], z["805"]) == ("A1", "A2", "A4", "A8")
    assert (z["601"], z["609"], z["610"], z["625"], z["626"], z["640"], z["641C"], z["649"], z["670"], z["692"]) == (
        "TAW", "TAW", "TAS", "TAS", "TAE", "TAE", "TAN", "TAN", "TAR", "TAR")
    assert set(aip.tugs) == set(aip.zones) == set(config.AIP_TUGS)
    for a in aip.zones:
        for b in aip.zones:
            assert aip.transit(a, b) == aip.transit(b, a) and (aip.transit(a, b) > 0) == (a != b)


def test_mars_and_135_conflicts_come_from_the_aip(aip):
    mars = {(a, b) for a, b, rule in aip.conflict_pairs if rule == "MARS"}
    assert mars == {(m + "C", m + side) for m in MARS for side in "LR"}
    alt = {(a, b) for a, b, rule in aip.conflict_pairs if rule == "alternative stand"}
    assert alt == {("135", "134"), ("135", "136")}
    assert sorted(aip.conflicts("602C")) == ["602L", "602R"] and aip.conflicts("602L") == ["602C"]
    assert sorted(aip.conflicts("135")) == ["134", "136"] and aip.conflicts("134") == ["135"]
    assert aip.conflicts("616L") == []             # L/R without a C stand is not MARS


def test_stand_capability_by_code_and_length(aip):
    e_stands = [s for s, st in aip.stands.items() if st.size == "E"]
    assert e_stands and not any(aip.takes(s, "A388") for s in e_stands)   # an A388 never fits code E
    assert all(aip.takes(s, "A388") for s, st in aip.stands.items() if st.size == "F" and not st.max_length)
    assert not aip.takes("618L", "A321") and aip.takes("618L", "A320")   # 43 m limit
    assert not aip.takes("615", "B77W") and aip.takes("615", "B789")     # 71 m limit
    assert aip.takes("101", "A320") and not aip.takes("134", "B789")       # bigger stands take smaller types


def test_from_plan_example_solves_on_aip_with_all_three_methods(ascn, asols):
    assert ascn.airport.name == "aip" and ascn.name == "from_plan_aip"
    for sol in asols:
        assert validate(ascn, sol) == [], sol.method
        assert evaluate(ascn, sol).get("diversions", 0) == 0
    for sol in asols[1:]:
        assert evaluate(ascn, sol)["total_usd"] == sol.objective, sol.method


def test_aip_plans_keep_every_stand_rule(ascn, asols, aip):
    for sol in asols:
        for aid, r in sol.arrs.items():
            a = ascn.arrivals[aid]
            assert aip.takes(r.stand, a.ac), (sol.method, a.flight, r.stand)
            if a.ac == "A388":
                assert aip.stands[r.stand].size == "F"
        occ = stand_occupancy(ascn, sol)
        for s1, s2, _ in aip.conflict_pairs:
            for a0, a1, _f in occ.get(s1, []):
                assert all(not (a0 < b1 and b0 < a1) for b0, b1, _g in occ.get(s2, [])), (sol.method, s1, s2)
        for did, r in sol.deps.items():
            d = ascn.departures[did]
            assert r.offblock >= d.tobt


def test_cancellations_get_no_tsat_on_aip(ascn, asols):
    cancelled = {a["flight"] for a in ascn.plan_actions if a["action"] == "CANCEL"}
    view = build_view("plan", "AIP", ascn, [(s, evaluate(ascn, s)) for s in asols])
    rows = [r for r in view["rows"] if r["flight"] in cancelled]
    assert rows and all(r["tsat"] == "" and r["cost_usd"] == 0 for r in rows)


def test_home_carrier_is_planned_on_terminal_a_first(aip, monkeypatch):
    scn = build_from_plan(EXAMPLE, aip)    # SX is the synthetic stand-in for the home carrier
    assert all(aip.stands[a.planned_stand].zone.startswith("TA") for a in scn.arrivals.values())
    monkeypatch.setattr(config, "HOME_CARRIER_PREFIXES", ("QQ",))
    other = build_from_plan(EXAMPLE, aip)
    assert any(not aip.stands[a.planned_stand].zone.startswith("TA") for a in other.arrivals.values())


def test_greedy_respects_mars_and_135_in_a_dense_bank(aip):
    # Many narrowbodies and widebodies at once fill Terminal A, so MARS and 135 come into play.
    flights = [(f"SX{4001 + k}", "A320" if k % 2 else "B789", "06:00") for k in range(60)]
    scn = build_from_plan(_plan(*flights), aip)
    sol = solve_greedy(scn)
    assert validate(scn, sol) == []
    used = {r.stand for r in sol.arrs.values() if not r.diverted}
    assert used & {p for pair in aip.conflict_pairs for p in pair[:2]}   # conflict stands were in play


# ---------------------------------------------------------------- validate() catches each violation

@pytest.fixture(scope="module")
def pair_scn(aip):
    """A widebody and a narrowbody on the ground at the same time, solved by greedy."""
    scn = build_from_plan(_plan(("SX5001", "B789", "06:00"), ("SX5002", "A320", "06:00"),
                                ("SX5003", "A388", "06:00"), ("SX5004", "A321", "06:00")), aip)
    sol = solve_greedy(scn)
    assert validate(scn, sol) == []
    return scn, sol


def _put(scn, sol, flight, stand):
    """Move a turnaround (inbound and its departure) to ``stand``."""
    bad = copy.deepcopy(sol)
    d = next(d for d in scn.departures.values() if d.flight == flight)
    bad.arrs[d.inbound].stand = stand
    bad.deps[d.id].stand = stand
    return bad


def test_validate_catches_a388_on_a_code_e_stand(pair_scn):
    scn, sol = pair_scn
    assert any("A388 does not fit stand 603" in e for e in validate(scn, _put(scn, sol, "SX5003", "603")))


def test_validate_catches_a_length_limit(pair_scn):
    scn, sol = pair_scn
    assert any("A321 does not fit stand 618L" in e for e in validate(scn, _put(scn, sol, "SX5004", "618L")))


def test_validate_catches_mars_c_and_l_at_once(pair_scn):
    scn, sol = pair_scn
    bad = _put(scn, _put(scn, sol, "SX5001", "602C"), "SX5002", "602L")
    assert any("602C and 602L (MARS)" in e for e in validate(scn, bad))
    ok = _put(scn, _put(scn, _put(scn, sol, "SX5001", "603"), "SX5002", "602L"), "SX5004", "602R")   # L+R is fine
    assert not any("MARS" in e for e in validate(scn, ok))


def test_validate_catches_135_with_134_or_136(pair_scn):
    scn, sol = pair_scn
    for other in ("134", "136"):
        bad = _put(scn, _put(scn, sol, "SX5001", "135"), "SX5002", other)
        assert any(f"135 and {other} (alternative stand)" in e for e in validate(scn, bad))
    ok = _put(scn, _put(scn, _put(scn, sol, "SX5001", "603"), "SX5002", "134"), "SX5004", "136")   # 134+136 fine
    assert not any("alternative stand" in e for e in validate(scn, ok))


# ---------------------------------------------------------------- CLI and the synthetic default

def test_synthetic_airport_is_still_the_default():
    assert get_airport("synthetic") is SYNTHETIC and SYNTHETIC.stands is STANDS and len(STANDS) == 32
    assert SYNTHETIC.conflict_pairs == () and SYNTHETIC.max_stand_candidates is None
    scn = build_from_plan(EXAMPLE)
    assert scn.airport is SYNTHETIC and scn.name == "from_plan"
    assert all(a.planned_stand in STANDS for a in scn.arrivals.values())


def test_cli_aip_needs_from_plan(tmp_path, capsys):
    assert main(["--scenario", "baseline", "--airport", "aip", "--out", str(tmp_path)]) == 2
    assert "needs --from-plan" in capsys.readouterr().err


def test_cli_from_plan_on_aip_writes_report_and_dashboard(tmp_path):
    out = tmp_path / "dash.html"
    assert main(["--from-plan", str(EXAMPLE), "--airport", "aip", "--time-limit", "3", "--workers", "2",
                 "--out", str(tmp_path), "--html", str(out)]) == 0
    report = (tmp_path / "report_from_plan_aip.md").read_text()
    assert "173 stands in 12 zones" in report and "UAE AIP" in report
    data = embedded_data(out.read_text())
    assert data["airport"]["name"] == "aip" and data["airport"]["stands"] == 173
    shown = [s for z in data["zones"] for s in z["stands"]]
    assert 0 < len(shown) < 173      # only the stands in use are drawn
    assert "AIP" in data["synthetic"]
