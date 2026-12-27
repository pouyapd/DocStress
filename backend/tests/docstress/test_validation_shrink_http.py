"""Planted bugs, shrinking and the HTTP protocol (more on shrinking: test_shrink.py)."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from docstress import cli
from docstress.case import make_case, replay
from docstress.edits import ORIGINAL, generate_variants, prepare
from docstress.model import builtin_suite
from docstress.runner import TargetSpec, run_prepared, run_suite
from docstress.serve import make_server
from docstress.shrink import shrink
from docstress.targets.planted import PREDICTIONS
from docstress.validate import PlantCheck, format_checks, validate
from tests.docstress.test_shrink import SHELF

SUITE = builtin_suite("arden_hx200")


def test_every_planted_bug_is_found_at_its_stage_and_nothing_else() -> None:
    checks = validate(SUITE)
    assert {c.target for c in checks} == {
        "planted-extraction",
        "planted-retrieval",
        "planted-stale",
        "planted-citation",
    }
    for check in checks:
        assert check.ok, check.to_dict()
        assert check.detected == check.predicted > 0


def test_the_self_check_notices_what_does_not_fit(monkeypatch: pytest.MonkeyPatch) -> None:
    """It must be able to fail: a bug at another stage, one that is not found, a false alarm."""
    (variant,) = [v for v in generate_variants(SUITE) if v.id == "superseded_edition/weight"]
    checks = {c.target: c for c in validate(SUITE, [variant])}
    citation = checks["planted-citation"]
    assert checks["planted-stale"].ok
    assert citation.ok
    _, predict = PREDICTIONS["planted-stale"]
    monkeypatch.setitem(PREDICTIONS, "planted-stale", ("citation", predict))
    monkeypatch.setitem(PREDICTIONS, "planted-citation", ("citation", lambda _: False))
    monkeypatch.setitem(PREDICTIONS, "planted-retrieval", ("retrieval", lambda _: True))
    checks = {c.target: c for c in validate(SUITE, [variant])}
    assert checks["planted-stale"].misattributed == [
        "superseded_edition/weight::q_weight -> answer"
    ]
    assert len(checks["planted-citation"].false_alarms) == citation.detected > 0
    assert len(checks["planted-retrieval"].missed) == checks["planted-retrieval"].tests > 0
    assert not any(checks[f"planted-{bug}"].ok for bug in ("stale", "citation", "retrieval"))


def test_the_self_check_names_the_tests_that_do_not_fit() -> None:
    good = PlantCheck("planted-stale", "answer", tests=20, predicted=2, detected=2)
    bad = PlantCheck(
        "planted-citation",
        "citation",
        tests=20,
        predicted=9,
        detected=1,
        missed=[f"missed {i}" for i in range(7)],
        misattributed=["moved -> answer"],
        false_alarms=["not planted"],
    )
    _, first, second, *details = format_checks([good, bad]).splitlines()
    assert first.split() == ["planted-stale", "answer", "20", "2", "2", "ok"]
    assert second.endswith("FAILED (9 problems)")
    assert details == [
        *(f"    missed: missed {i}" for i in range(5)),  # the first five of each kind
        "    misattributed: moved -> answer",
        "    false alarm: not planted",
    ]


def test_a_bug_that_cannot_show_in_a_suite_is_not_tested_and_not_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The only fact of this suite is in a table on the first page of a short document: its
    statement never runs over a page break, and page 1 is always the right one to cite."""
    data = json.loads(json.dumps(SHELF.to_dict()))
    data["documents"][0]["blocks"][1] = {"kind": "table", "rows": [["Load", "{fact:load}"]]}
    path = tmp_path / "table.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    def result_of_the_command() -> tuple[int, dict[str, str]]:
        status = cli.main(["validate", "--suite", str(path)])
        lines = [line.split() for line in capsys.readouterr().out.splitlines()[1:]]
        return status, {words[0]: " ".join(words[5:]) for words in lines}

    not_tested = "not tested (this bug cannot show in this suite)"
    assert result_of_the_command() == (
        0,
        {
            "planted-extraction": "ok",
            "planted-retrieval": not_tested,
            "planted-stale": "ok",
            "planted-citation": not_tested,
        },
    )
    # A real problem fails the command, and so does a check in which nothing could show.
    stale = PlantCheck("planted-stale", "answer", tests=9, predicted=2, detected=2)
    lost = PlantCheck("planted-citation", "citation", tests=9, predicted=1, missed=["one"])
    empty = PlantCheck("planted-retrieval", "retrieval", tests=9)
    for checks, status in (([stale, lost], 1), ([empty], 1), ([stale, empty], 0)):
        monkeypatch.setattr("docstress.validate.validate", lambda _, found=checks: found)
        assert result_of_the_command()[0] == status


def test_shrinking_keeps_the_failure_and_removes_the_rest() -> None:
    variant = next(
        v
        for v in generate_variants(SUITE)
        if v.id == "boundary_shift/clearance/page_split_before_value"
    )
    prepared = prepare(SUITE, variant)
    spec = TargetSpec("naive")
    (result,) = [
        r for r in run_prepared(prepared, spec.build, "naive") if r.question.id == "q_clearance"
    ]
    assert result.diagnosis.failed_stage == "citation"
    documents = {d.filename: d.sha256 for d in prepared.rendered.documents}
    case = make_case(SUITE, spec, {}, result, documents)
    shrunk = shrink(case)
    assert shrunk.blocks_after < shrunk.blocks_before
    assert shrunk.documents_after == 1
    assert shrunk.case["diagnosis"]["failed_stage"] == "citation"
    assert replay(shrunk.case).reproduced


@pytest.fixture
def served_naive() -> Iterator[str]:
    server = make_server("naive", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def test_http_target_matches_the_in_process_target(served_naive: str) -> None:
    variants = [v for v in generate_variants(SUITE) if v.fact == "clearance"][:4]
    direct = run_suite(SUITE, [TargetSpec("naive")], variants)
    remote = run_suite(SUITE, [TargetSpec("http", {"url": served_naive})], variants)
    assert [r.diagnosis.to_dict() for r in direct.results] == [
        r.diagnosis.to_dict() for r in remote.results
    ]


def test_ground_truth_targets_cannot_be_served() -> None:
    with pytest.raises(ValueError, match="ground truth"):
        make_server("reference", port=0)


def test_original_variant_is_always_first() -> None:
    run = run_suite(SUITE, [TargetSpec("reference")], [])
    assert {r.variant.id for r in run.results} == {ORIGINAL.id}
