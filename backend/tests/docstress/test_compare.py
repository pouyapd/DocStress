"""Comparing the reports of two versions of a system, and exit codes for a pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from docstress.cli import main
from docstress.compare import compare, format_comparison
from docstress.edits import generate_variants
from docstress.model import builtin_suite
from docstress.report import build_report
from docstress.runner import TargetSpec, run_suite

SUITE = builtin_suite("arden_hx200")
OUTDATED = generate_variants(SUITE, families=("superseded_edition",))


def report(target: str, suite: str = "arden_hx200") -> dict[str, Any]:
    chosen = builtin_suite(suite)
    variants = generate_variants(chosen, families=("superseded_edition",))
    return build_report(run_suite(chosen, [TargetSpec(target)], variants))


@pytest.fixture(scope="module")
def good() -> dict[str, Any]:
    return report("reference")


@pytest.fixture(scope="module")
def bad() -> dict[str, Any]:
    """The same control with a planted bug: it answers with the outdated value."""
    return report("planted-stale")


@pytest.fixture
def folders(tmp_path: Path, good: dict[str, Any], bad: dict[str, Any]) -> tuple[str, str]:
    for name, data in (("good", good), ("bad", bad)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "report.json").write_text(json.dumps(data), encoding="utf-8")
    return str(tmp_path / "good"), str(tmp_path / "bad")


def test_a_new_version_that_breaks(good: dict[str, Any], bad: dict[str, Any]) -> None:
    (c,) = compare(good, bad)
    facts = len(SUITE.facts)
    assert (c.old_name, c.name) == ("reference", "planted-stale")
    # On the original documents both are right; with an outdated edition the bug shows every time.
    assert (c.passed_both, c.failed_both, len(c.fixed), len(c.broken)) == (facts, 0, 0, facts)
    assert c.p == pytest.approx(2 * 0.5**facts)
    assert {r["variant"] for r in c.broken} == {v.id for v in OUTDATED}
    text = format_comparison(c)
    assert f"{2 * facts} tests in both reports" in text
    assert f"0 fixes, {facts} new failures" in text
    assert (
        "new failure: superseded_edition/weight, q_weight\n    answer: states the outdated" in text
    )


def test_the_reverse_is_a_list_of_fixes(good: dict[str, Any], bad: dict[str, Any]) -> None:
    (c,) = compare(bad, good)
    assert (len(c.fixed), len(c.broken)) == (len(SUITE.facts), 0)
    assert "new failure:" not in format_comparison(c)


def test_tests_that_only_one_report_has_are_left_out(
    good: dict[str, Any], bad: dict[str, Any]
) -> None:
    original = [r for r in bad["results"] if r["family"] == "original"]
    (c,) = compare(good, {**bad, "results": original})
    assert (c.tests, c.unpaired) == (len(original), len(OUTDATED))
    assert f"left out: {len(OUTDATED)} tests that only one report has" in format_comparison(c)
    with pytest.raises(ValueError, match="no test of planted-stale in common"):
        compare(good, {**bad, "results": []})


def test_reports_that_cannot_be_compared(good: dict[str, Any], bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"different suites \(kestrel_sla, arden_hx200\)"):
        compare(report("reference", "kestrel_sla"), good)
    changed = {**bad, "suite_source": {**bad["suite_source"], "title": "Another version"}}
    with pytest.raises(ValueError, match="two versions of the suite arden_hx200"):
        compare(good, changed)
    several = {**good, "targets": {"a": {}, "b": {}}}
    with pytest.raises(ValueError, match=r"no system in common \(a, b; planted-stale\)"):
        compare(several, bad)


def test_exit_codes(folders: tuple[str, str], capsys: pytest.CaptureFixture[str]) -> None:
    good, bad = folders
    facts = len(SUITE.facts)
    assert main(["compare", good, good]) == 0
    assert "0 fixes, 0 new failures (exact McNemar p = 1)" in capsys.readouterr().out
    assert main(["compare", good, f"{bad}/report.json"]) == 1
    assert main(["compare", good, bad, "--max-new-failures", str(facts)]) == 0
    assert main(["compare", good, bad, "--max-new-failures", str(facts - 1)]) == 1


def test_files_that_are_no_reports(folders: tuple[str, str], tmp_path: Path) -> None:
    good, _ = folders
    (tmp_path / "case.json").write_text('{"format": "docstress-case/1"}')
    (tmp_path / "list.json").write_text("[]")
    (tmp_path / "text.json").write_text("no JSON")
    for name in ("case.json", "list.json"):
        with pytest.raises(SystemExit, match="is not a DocStress report"):
            main(["compare", good, str(tmp_path / name)])
    for name in ("text.json", "missing.json"):
        with pytest.raises(SystemExit, match="is not a readable report"):
            main(["compare", good, str(tmp_path / name)])


def test_fail_under(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run = ["run", "--family", "superseded_edition", "--fact", "weight", "--quiet"]
    run += ["--out", str(tmp_path)]
    both = [*run, "--target", "reference", "--target", "planted-stale"]  # 2 of 2 and 1 of 2 pass
    assert main(both) == 0
    assert main([*both, "--fail-under", "50"]) == 0
    capsys.readouterr()
    assert main([*both, "--fail-under", "50.1"]) == 1
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "planted-stale passed 50.0% of its tests, less than 50.1%"
    assert main([*run, "--target", "reference", "--fail-under", "100"]) == 0
