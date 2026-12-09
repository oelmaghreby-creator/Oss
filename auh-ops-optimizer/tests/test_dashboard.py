import re

import pytest

from auh_ops import config
from auh_ops.__main__ import main
from auh_ops.dashboard import TILE_KEYS, build_data, build_view, embedded_data, render_html
from auh_ops.solution import evaluate


@pytest.fixture(scope="module")
def page(scn, greedy, cost_plan, balanced_plan):
    results = [(s, evaluate(scn, s)) for s in (greedy, cost_plan, balanced_plan)]
    return render_html(build_data([build_view("raw", "Raw schedule", scn, results)]))


def test_embedded_totals_equal_the_evaluator(page, scn, greedy, cost_plan, balanced_plan):
    data = embedded_data(page)
    methods = {m["name"]: m for m in data["views"][0]["methods"]}
    assert set(methods) == {"Greedy FCFS", "OR: lowest cost", "OR: balanced"}
    for sol in (greedy, cost_plan, balanced_plan):
        m = evaluate(scn, sol)
        shown = methods[sol.method]["metrics"]
        for key in TILE_KEYS:
            assert shown[key] == m.get(key, 0), (sol.method, key)
        assert shown["zones"] == m["zones"]
        # Per-flight costs on the page come from the same evaluator and add up to its total.
        rows = [r for r in data["views"][0]["rows"] if r["method"] == methods[sol.method]["key"]]
        assert len(rows) == len(scn.arrivals) + len(scn.departures)
        assert sum(r["cost_usd"] for r in rows) == m["total_usd"]


def test_every_arrival_has_a_dispatch_row(page, scn):
    rows = embedded_data(page)["views"][0]["dispatch"]
    assert len(rows) == len(scn.arrivals)
    for r in rows:
        assert set(r["cells"]) == {"greedy", "or_cost", "or_balanced"}
        actions = {c["action"] for c in r["cells"].values()}
        holds = {c.get("hold", 0) for c in r["cells"].values()}
        expected = "decision" if len(actions) > 1 else ("hold" if len(holds) > 1 else "")
        assert r["disagree"] == expected


def test_page_is_self_contained_and_labelled(page):
    assert page.startswith("<!DOCTYPE html>")
    # No external scripts, styles, fonts, images or requests.
    assert not re.search(r"""(src|href)\s*=\s*["']?(https?:)?//""", page)
    assert "<link" not in page and "@import" not in page
    assert "fetch(" not in page and "XMLHttpRequest" not in page
    # Phone and light/dark support.
    assert 'name="viewport"' in page and "prefers-color-scheme: dark" in page
    data = embedded_data(page)
    assert "Synthetic data" in data["synthetic"]
    items = {a["item"]: a["basis"] for a in data["assumptions"]}
    assert items["Delay, per minute"] == "given"
    assert sum(b == "assumption" for b in items.values()) == len(items) - 1


def test_cli_writes_the_dashboard(tmp_path):
    out = tmp_path / "dash.html"
    assert main(["--scenario", "baseline", "--time-limit", "3", "--workers", "2",
                 "--out", str(tmp_path), "--html", str(out)]) == 0
    data = embedded_data(out.read_text())
    assert [m["key"] for m in data["views"][0]["methods"]] == ["greedy", "or_cost", "or_balanced"]
    assert data["delay_usd_per_min"] == config.DELAY_COST_PER_MIN
