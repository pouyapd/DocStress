"""The recorded reports of the external-systems study, which the demo shows and the docs cite.

They hold every answer with its passages, so what they say can be checked without the systems and
without their language model: they answered the tests that DocStress makes today, today's engine
judges the answers as on the day of the run except for the published corrections, and the
published counts come from them.
"""

from __future__ import annotations

import gzip
import json
import re
from collections import Counter
from functools import cache
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from docstress.edits import ORIGINAL, Prepared, generate_variants, prepare
from docstress.model import BUILTIN_SUITES, builtin_suite
from docstress.report import build_report
from docstress.runner import TargetSpec, run_suite
from docstress.values import states
from tests.conftest import REPO_ROOT
from tests.docstress.test_external_systems import load

RESULTS = REPO_ROOT / "evaluation" / "external-systems" / "results"
PAGE = REPO_ROOT / "docs" / "docstress" / "EXTERNAL_SYSTEMS.md"
SYSTEMS = {"langchain": "LangChain example", "llamaindex": "LlamaIndex example"}
SUITES = sorted(path.stem for path in BUILTIN_SUITES.glob("*.json"))
every_job = pytest.mark.parametrize(("system", "suite"), list(product(SYSTEMS, SUITES)))


@cache
def recorded(system: str, suite: str) -> dict[str, Any]:
    path = RESULTS / "reports" / f"{system}-{suite}.json.gz"
    report: dict[str, Any] = json.loads(gzip.decompress(path.read_bytes()))
    return report


@cache
def study() -> ModuleType:
    return load("scripts/external_systems.py")


@cache
def judged_today(system: str, suite: str) -> dict[str, Any]:
    report: dict[str, Any] = json.loads(json.dumps(study().rejudged(recorded(system, suite))))
    return report


def lines_of(name: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (RESULTS / name).read_text("utf-8").splitlines()]


@cache
def published() -> list[dict[str, Any]]:
    return lines_of("answers.jsonl")


@cache
def corrected(what: str) -> dict[tuple[str, ...], list[str]]:
    """The published corrections of verdicts or readings: test -> [in the run, today]."""
    test = ("system", "suite", "variant", "question")
    return {tuple(r[k] for k in test): r[what] for r in lines_of("corrections.jsonl") if what in r}


@cache
def prepared(suite: str) -> dict[str, Prepared]:
    source = builtin_suite(suite)
    return {v.id: prepare(source, v) for v in [ORIGINAL, *generate_variants(source)]}


@every_job
def test_the_recorded_tests_are_the_tests_of_today(system: str, suite: str) -> None:
    report, tests = recorded(system, suite), prepared(suite)
    assert report["suite_source"] == builtin_suite(suite).to_dict()
    assert report["documents"] == {
        variant: {d.filename: d.sha256 for d in p.rendered.documents}
        for variant, p in tests.items()
    }
    assert list(report["targets"]) == [SYSTEMS[system]]
    assert [(r["variant"], r["question"]) for r in report["results"]] == [
        (variant, question.id) for variant, p in tests.items() for question in p.questions
    ]


@every_job
def test_todays_engine_judges_the_recorded_answers_as_then(system: str, suite: str) -> None:
    then, today = recorded(system, suite), judged_today(system, suite)
    judged = {}
    for a, b in zip(then["results"], today["results"], strict=True):
        if a != b:
            test = (SYSTEMS[system], suite, a["variant"], a["question_text"])
            judged[test] = [r["diagnosis"]["verdict"] for r in (a, b)]
            same = ("key", "expectation", "observation", "baseline_passed")
            assert [a[k] for k in same] == [b[k] for k in same]
    # Nothing but the published corrections ...
    here = (SYSTEMS[system], suite)
    assert judged == {k: v for k, v in corrected("verdict").items() if k[:2] == here}
    # ... and where there are none, the whole report is the same: rates, stages, documents, pages.
    # Only the version of the engine that judged is its own.
    if not judged:
        assert {**today, "docstress": then["docstress"]} == then


@every_job
def test_the_published_answers_come_from_the_reports(system: str, suite: str) -> None:
    rows = study().rows_of(recorded(system, suite))  # with the second reading of today
    for row in rows:
        test = (row["system"], row["suite"], row["variant"], row["question"])
        if test in corrected("reading"):
            row["reading"], now = corrected("reading")[test][0], row["reading"]
            assert now == corrected("reading")[test][1]
    assert rows == [r for r in published() if (r["system"], r["suite"]) == (SYSTEMS[system], suite)]


# --- What the results page says --------------------------------------------------------------


def test_the_tables_of_the_page_come_from_the_answers() -> None:
    runs = json.loads((RESULTS / "runs.json").read_text(encoding="utf-8"))
    summary = json.loads(json.dumps(study().summarise(published(), runs)))
    assert summary == json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))
    page = PAGE.read_text(encoding="utf-8")
    tables = re.split(r"^### .+$", study().tables(summary), flags=re.MULTILINE)[1:]
    assert len(tables) == 9
    for table in tables:
        assert table.strip() in page


def test_the_corrected_numbers_come_from_the_same_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    judged = {
        (name, suite): judged_today(system, suite)
        for (system, name), suite in product(SYSTEMS.items(), SUITES)
    }

    def once(report: dict[str, Any]) -> dict[str, Any]:
        (name,) = report["targets"]
        return judged[name, report["suite"]["id"]]

    monkeypatch.setattr(study(), "rejudged", once)
    today = study().judged_again(published(), RESULTS / "reports")
    assert study().corrections(published(), today) == lines_of("corrections.jsonl")
    assert (len(corrected("verdict")), len(corrected("reading"))) == (9, 3)
    runs = json.loads((RESULTS / "runs.json").read_text(encoding="utf-8"))
    summary = json.loads(json.dumps(study().summarise(today, runs)))
    saved = json.loads((RESULTS / "summary-corrected.json").read_text(encoding="utf-8"))
    assert summary == saved
    run = json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))
    assert study().changes(run, summary).strip() in PAGE.read_text(encoding="utf-8")
    # No prediction has another outcome, and no verdict of a built-in system changes.
    assert [p["held"] for p in run["predictions"]] == [p["held"] for p in summary["predictions"]]
    for name in study().BUILTIN:
        assert run["systems"][name]["verdicts"] == summary["systems"][name]["verdicts"]


def test_the_page_quotes_answers_word_for_word() -> None:
    answers = {(r["system"], r["expected"], r["answer"]) for r in published() if not r["passed"]}
    quote = re.compile(r'^\| (.+?) \| .+? \| (.+?) \| "(.+)" \|$', re.MULTILINE)
    quoted = quote.findall(PAGE.read_text(encoding="utf-8"))
    assert len(quoted) == 8
    assert set(quoted) <= answers


def test_the_counts_in_the_text_of_the_page() -> None:
    page = " ".join(PAGE.read_text(encoding="utf-8").split())
    langchain, llamaindex = SYSTEMS.values()
    flips: Counter[tuple[str, str]] = Counter()
    asked: Counter[tuple[str, str]] = Counter()
    before = {
        (r["system"], r["suite"], r["fact"])
        for r in published()
        if r["family"] == "original" and r["passed"]
    }
    for r in published():
        if r["family"] != "original" and (r["system"], r["suite"], r["fact"]) in before:
            for kind in ("", r["family"], r["variant"].rpartition("/")[2]):
                asked[r["system"], kind] += 1
                flips[r["system"], kind] += r["flipped"]
    for row, kind in (
        ("flips, of the tests whose original passed", ""),
        ("… with an outdated edition beside the current one", "superseded_edition"),
        ("… with a page break just before the figure", "page_split_before_value"),
        ("… with a page break just after the figure", "page_split_after_value"),
    ):
        cells = [f"{flips[name, kind]} of {asked[name, kind]}" for name in SYSTEMS.values()]
        assert f"| {row} | {cells[0]} | {cells[1]} |" in page

    # Page breaks: wrong figures that are in none of the passages.
    made_up: Counter[str] = Counter()
    for system, suite in product(SYSTEMS, SUITES):
        for r in recorded(system, suite)["results"]:
            if "/page_split" in r["variant"] and r["flipped"]:
                (kind, *_) = study().quantities(r["expectation"]["expected"])
                read = [
                    q for p in r["observation"]["passages"] for q in study().quantities(p["text"])
                ]
                stated = study().quantities(r["observation"]["answer"])
                figures = [q for q in stated if q.dimension == kind.dimension]
                made_up[SYSTEMS[system]] += bool(figures) and not any(
                    q.same(x) for q in figures for x in read
                )
    breaks = {
        name: flips[name, "page_split_before_value"] + flips[name, "page_split_after_value"]
        for name in SYSTEMS.values()
    }
    assert f"In {made_up[llamaindex]} of its {breaks[llamaindex]} flips by page breaks" in page
    assert made_up[langchain] == 0
    declined = sum(
        r["system"] == langchain
        and r["flipped"]
        and "/page_split" in r["variant"]
        and r["reading"] == "declined"
        for r in published()
    )
    assert f"does not know in {declined} of its {breaks[langchain]}" in page

    # Outdated editions: did the passage with the outdated figure call itself superseded?
    said: Counter[tuple[str, bool]] = Counter()
    right: Counter[tuple[str, bool]] = Counter()
    for system, suite in product(SYSTEMS, SUITES):
        for r in recorded(system, suite)["results"]:
            if r["family"] != "superseded_edition":
                continue
            (old,) = prepared(suite)[r["variant"]].expectations[r["question"]].forbidden
            shown = [
                p["text"]
                for p in r["observation"]["passages"]
                if p["filename"].endswith("_superseded_edition.pdf") and states(p["text"], old)
            ]
            if shown:
                named = any("(superseded edition)" in text for text in shown)
                said[SYSTEMS[system], named] += 1
                right[SYSTEMS[system], named] += r["passed"]
    yes, no = (langchain, True), (langchain, False)
    assert f"in {said[yes]} of {said[yes] + said[no]} tests of the LangChain example" in page
    assert f"in all {said[llamaindex, True]} tests of the LlamaIndex example" in page
    assert said[llamaindex, False] == 0
    assert f"{right[yes]} of {said[yes]} right, against {right[no]} of {said[no]}" in page


# --- In the samples of the demo --------------------------------------------------------------


@pytest.fixture(scope="module")
def builder() -> ModuleType:
    return load("scripts/build_docstress_sample.py")


def fresh(suite: str) -> dict[str, Any]:
    """What the sample builder starts from, with one built-in system to keep the test short."""
    return build_report(run_suite(builtin_suite(suite), [TargetSpec("naive")]))


def test_the_demo_shows_the_recorded_runs_next_to_the_built_in_systems(
    builder: ModuleType,
) -> None:
    report = fresh("northwind_handbook")
    alone = json.loads(json.dumps(report))
    builder.add_recorded(report, RESULTS / "reports")
    assert list(report["targets"]) == ["naive", *SYSTEMS.values()]
    for name in SYSTEMS.values():
        describe = report["targets"][name]["describe"]
        assert describe["recorded"] == builder.RECORDED_ON
        assert describe["detail"]
    # The results before keep their place: links to a failure use its number.
    tests = len(alone["results"])
    assert report["results"][:tests] == alone["results"]
    assert len(report["results"]) == 3 * tests
    # Every failure can be compared with its original page.
    failed = {r["variant"] for r in report["results"] if not r["passed"]}
    assert set(report["pages"]) == {"original", *failed}
    pairs = {(c["a"], c["b"]): c for c in report["comparisons"]}
    assert set(pairs) == {
        ("naive", "LangChain example"),
        ("naive", "LlamaIndex example"),
        ("LangChain example", "LlamaIndex example"),
    }
    # Judged by the engine that judges the runs a visitor starts, not by the one of that day.
    words = [r for r in report["results"] if "Three months" in str(r["observation"]["answer"])]
    assert len(words) > 5
    assert all(r["passed"] for r in words)
    passed = {name: report["targets"][name]["overall"]["pass"]["k"] for name in report["targets"]}
    for (a, b), pair in pairs.items():
        assert pair["paired_tests"] == tests
        assert pair["only_a_passed"] - pair["only_b_passed"] == passed[a] - passed[b]


@pytest.mark.parametrize("part", ["suite_source", "documents"])
def test_a_run_on_other_documents_is_never_shown_as_this_one(
    builder: ModuleType, tmp_path: Path, part: str
) -> None:
    report = fresh("orchard_fire_safety")
    for system in SYSTEMS:
        other = json.loads(json.dumps(recorded(system, "orchard_fire_safety")))
        other[part] = {}
        path = tmp_path / f"{system}-orchard_fire_safety.json.gz"
        path.write_bytes(gzip.compress(json.dumps(other).encode()))
    with pytest.raises(SystemExit, match=part):
        builder.add_recorded(report, tmp_path)
