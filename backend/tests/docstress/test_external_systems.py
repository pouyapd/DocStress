"""The example systems' HTTP server and the analysis of the external-systems study."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pypdf
import pytest

from docstress.edits import generate_variants
from docstress.model import BUILTIN_SUITES, builtin_suite, load_suite
from docstress.report import build_report
from docstress.runner import TargetSpec, run_suite
from docstress.values import find_value
from tests.conftest import REPO_ROOT

SUITE = builtin_suite("arden_hx200")
WEIGHT = [
    v for v in generate_variants(SUITE) if v.id in ("value_change/weight", "unit_restate/weight")
]


def load(path: str) -> ModuleType:
    script = REPO_ROOT / path
    spec = importlib.util.spec_from_file_location(script.stem, script)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up while it loads
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def study() -> ModuleType:
    return load("scripts/external_systems.py")


# --- examples/systems/protocol.py ------------------------------------------------------------


class Reader:
    """A system as the examples define one: it answers with the page that shows the weight."""

    def __init__(self) -> None:
        self.loads = 0

    def load(self, folder: Path) -> None:
        self.loads += 1
        self.pages = {
            path.name: [page.extract_text() for page in pypdf.PdfReader(path).pages]
            for path in sorted(folder.glob("*.pdf"))
        }

    def ask(self, question: str) -> dict[str, Any]:
        if "weigh" not in question:
            raise ValueError("no weight in the question")
        name, number, text = next(
            (name, number, text)
            for name, pages in self.pages.items()
            for number, text in enumerate(pages, start=1)
            if "Net weight" in text
        )
        line = next(line for line in text.splitlines() if "Net weight" in line)
        return {"answer": line, "passages": [{"filename": name, "pages": [number], "text": text}]}

    def extracted(self) -> dict[str, list[str]] | None:
        return self.pages


@pytest.fixture
def serve() -> Iterator[Callable[[Any], str]]:
    servers = []

    def start(system: Any) -> str:
        server = load("examples/systems/protocol.py").make_server(system, 0)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_address[1]}"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def run(url: str, facts: list[str]) -> list[dict[str, Any]]:
    spec = TargetSpec("http", {"url": url}, "Mine")
    results: list[dict[str, Any]] = build_report(run_suite(SUITE, [spec], WEIGHT, facts=facts))[
        "results"
    ]
    return results


def test_a_system_behind_the_example_server_is_fully_observed(
    serve: Callable[[Any], str],
) -> None:
    system = Reader()
    results = run(serve(system), ["weight"])
    assert [r["variant"] for r in results] == [
        "original",
        "value_change/weight",
        "unit_restate/weight",
    ]
    assert all(r["passed"] for r in results)
    for result in results:
        stages = {s["stage"]: s["status"] for s in result["diagnosis"]["stages"]}
        assert stages == {
            "extraction": "pass",
            "retrieval": "pass",
            "answer": "pass",
            "citation": "unobservable",  # the system returns none
        }
    # Every variant is indexed from its own documents, once. One more start only describes it.
    assert system.loads == 3


def test_a_question_the_system_breaks_on_is_an_error_and_the_run_goes_on(
    serve: Callable[[Any], str], capfd: pytest.CaptureFixture[str]
) -> None:
    results = run(serve(Reader()), ["weight", "voltage"])
    verdicts = {r["fact"]: r["diagnosis"]["verdict"] for r in results if r["variant"] == "original"}
    assert verdicts == {"weight": "correct", "voltage": "error"}
    assert "no weight in the question" in capfd.readouterr().err  # the reason, in the server's log


def test_a_system_that_does_not_show_its_text(serve: Callable[[Any], str]) -> None:
    class Closed(Reader):
        def extracted(self) -> None:
            return None

    (first, *_) = run(serve(Closed()), ["weight"])
    assert first["passed"]
    assert first["diagnosis"]["stages"][0]["status"] == "unobservable"


# --- The second reading ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "expected", "old", "reading"),
    [
        ("The maximum is **40** °C.", "40 °C", [], "right"),
        # the same quantity in another form
        ("The rated motor power is 5.5 kW.", "5500 W", ["7500 W"], "right"),
        ("It is 116 psi.", "8 bar", ["10 bar"], "right"),
        ("190 lb", "86 kg", ["92 kg"], "right"),
        ("At 104 °F.", "40 °C", [], "right"),
        ("Twenty-four months.", "24 months", ["36 months"], "right"),
        ("fifteen thousand rpm", "15000 rpm", ["14000 rpm"], "right"),
        ("At least every two years.", "24 months", ["12 months"], "right"),
        ("The alarm is tested weekly.", "7 days", ["14 days"], "right"),
        ("It must be serviced once a year.", "12 months", ["18 months"], "right"),
        ("At least half an hour.", "30 minutes", ["60 minutes"], "right"),
        ("99.9 percent", "99.9%", ["99.5%"], "right"),  # the two are only 0.4% apart
        # words of frequency are no figures when the answer has one
        ("Each employee has 24 hours of training each year.", "24 hours", [], "right"),
        ("It can be set from 4 to 40 °C.", "4 °C", ["2 °C"], "right_and_other"),
        ("It is 28 kg, and 30 kg with a rotor.", "28 kg", ["32 kg"], "right_and_other"),
        # both values
        ("It was raised from 40 °C to 45 °C.", "45 °C", ["40 °C"], "right_old_named"),
        ("45 °C (the superseded edition said 40 °C).", "45 °C", ["40 °C"], "right_old_named"),
        ("45 °C, not 40 °C.", "45 °C", ["40 °C"], "right_old_named"),
        ("One document says 40 °C, another 45 °C.", "45 °C", ["40 °C"], "both"),
        ("The superseded edition says 45 °C, the current 40 °C.", "45 °C", ["40 °C"], "both"),
        ("Every 18 months, or earlier. Every 12 months.", "18 months", ["12 months"], "both"),
        # wrong or no value
        ("The maximum is 40 °C.", "45 °C", ["40 °C"], "old"),
        ("Every twelve hours.", "6 hours", ["12 hours"], "old"),
        ("It must stay above 5 °C.", "45 °C", ["40 °C"], "other"),
        ("The answer is 86.", "86 kg", [], "number"),
        ("I don’t know.", "45 °C", ["40 °C"], "declined"),  # as models write it
        ("The context does not mention the weight.", "86 kg", [], "declined"),
        ("Contact an authorised service partner.", "86 kg", [], "none"),
        (None, "86 kg", [], "none"),
    ],
)
def test_second_reading(
    study: ModuleType, answer: str | None, expected: str, old: list[str], reading: str
) -> None:
    assert reading in study.READINGS
    assert study.second_reading(answer, expected, old) == reading


def test_the_second_reader_tells_every_value_of_the_suites_apart(study: ModuleType) -> None:
    for path in BUILTIN_SUITES.glob("*.json"):
        for fact in load_suite(path).facts.values():
            (value,), (old,) = (study.quantities(v.text) for v in (fact.value, fact.alternative))
            assert value.same(value)
            assert not value.same(old)


# --- Collecting and counting -----------------------------------------------------------------


@pytest.fixture(scope="module")
def answers(study: ModuleType, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """What ``collect`` writes for one small job, whose system is the naive baseline."""
    folder: Path = tmp_path_factory.mktemp("study")
    job = folder / "artifacts" / "langchain-arden_hx200"
    job.mkdir(parents=True)
    report = build_report(run_suite(SUITE, [TargetSpec("naive")], []))
    for result in report["results"]:
        result["target"] = "LangChain example"
    (job / "report.json").write_text(json.dumps(report), encoding="utf-8")
    (job / "job.json").write_text(json.dumps({"system": "LangChain example", "seconds": 60}))
    (job / "replays.txt").write_text(
        "REPRODUCED  run/cases/a.json\nNOT REPRODUCED  run/cases/b.json\n"
        "  - verdict: saved 'stale', now 'correct'\n"
    )
    with pytest.MonkeyPatch.context() as patch:
        everything = study.run_suite
        patch.setattr(study, "run_suite", lambda suite, specs: everything(suite, specs, []))
        study.collect(folder / "artifacts", folder / "results")
    return folder / "results"


def test_rows_hold_what_the_report_says(study: ModuleType, answers: Path) -> None:
    rows = [json.loads(x) for x in (answers / "answers.jsonl").read_text("utf-8").splitlines()]
    assert [r["system"] for r in rows] == [
        name for name in ("LangChain example", "naive", "grounded") for _ in SUITE.facts
    ]
    for row in rows:
        assert row["family"] == "original"
        value = SUITE.facts[row["fact"]].value
        assert row["expected"] == value.text
        # On these answers, which quote the documents, the two readers agree.
        stated = bool(find_value(row["answer"] or "", value))
        assert (row["verdict"] == "correct") == stated
        assert (row["reading"] in study.RIGHT) == stated
        if row["stages"]["retrieval"] == "pass":
            assert row["retrieved_right"]


def test_summary_counts(study: ModuleType, answers: Path) -> None:
    rows = [json.loads(x) for x in (answers / "answers.jsonl").read_text("utf-8").splitlines()]
    summary = study.summarise(rows, json.loads((answers / "runs.json").read_text("utf-8")))
    system, twin = summary["systems"]["LangChain example"], summary["systems"]["naive"]
    assert system == twin
    right = sum(r["verdict"] == "correct" for r in rows if r["system"] == "naive")
    assert (system["right"]["k"], system["tests"]) == (right, len(SUITE.facts))
    low, high = system["right"]["ci95_facts"]
    assert low < right / len(SUITE.facts) < high
    # The two built-in systems are not compared here: the benchmark does that.
    pairs = {(p["a"], p["b"]): p for p in summary["pairs"]}
    assert set(pairs) == {("LangChain example", "naive"), ("LangChain example", "grounded")}
    same = pairs[("LangChain example", "naive")]
    assert (same["only_a"], same["only_b"], same["ci95_facts"], same["p"]) == (0, 0, [0, 0], 1)
    assert summary["replays"]["LangChain example"] == {"replayed": 2, "reproduced": 1}
    text = study.tables(summary)
    assert f"| LangChain example | {len(SUITE.facts)} | {right} (" in text


def test_predictions_are_decided_from_the_numbers(study: ModuleType) -> None:
    def tests(system: str, right: dict[str, int]) -> list[dict[str, Any]]:
        """Ten facts in four settings; the first ones of each setting are right."""
        return [
            {
                "system": system,
                "suite": "s",
                "fact": f"f{i}",
                "variant": f"{setting}/f{i}",
                "question": "q",
                "family": setting.split("/")[0],
                "verdict": "correct" if i < right[setting] else "stale",
                "passed": i < right[setting],
                "flipped": setting != "original" and right[setting] <= i < right["original"],
                "failed_stage": None if i < right[setting] else "answer",
                "stages": {"retrieval": "pass"},
                "outdated": [],
                "retrieved_right": True,
                "retrieved_outdated": None,
                "reading": "right" if i < right[setting] else "old",
            }
            for setting in right
            for i in range(10)
        ]

    def decide(langchain: dict[str, int], llamaindex: dict[str, int]) -> list[dict[str, Any]]:
        weak = {"original": 6, "boundary_shift/page_split_before": 2, "superseded_edition": 1}
        rows = tests("LangChain example", langchain) + tests("LlamaIndex example", llamaindex)
        rows += tests("naive", weak) + tests("grounded", weak)
        runs = [{"system": "LangChain example", "replayed": 20, "reproduced": 18}]
        predictions: list[dict[str, Any]] = study.summarise(rows, runs)["predictions"]
        return predictions

    good = {"original": 10, "boundary_shift/page_split_before": 10, "superseded_edition": 2}
    better = good | {"superseded_edition": 5}
    held = decide(good, better)
    assert [p["held"] for p in held] == [True] * 6
    assert held[3]["measured"] == {"LangChain example": [0, 10], "LlamaIndex example": [0, 10]}
    assert held[5]["measured"] == {"both": [18, 20]}
    broken = {"original": 6, "boundary_shift/page_split_before": 5, "superseded_edition": 6}
    failed = decide(broken, broken)
    assert [p["held"] for p in failed] == [False, False, False, False, True, True]
    assert failed[3]["measured"]["LangChain example"] == [1, 6]


def test_answer_check_against_the_second_reading(study: ModuleType) -> None:
    def row(verdict: str, reading: str) -> dict[str, Any]:
        return {"verdict": verdict, "reading": reading}

    check = study._check(
        [row("correct", "right")] * 5
        + [row("correct", "right_and_other")] * 2
        + [row("missing", "right"), row("missing", "number"), row("missing", "other")]
        + [row("ambiguous", "right_old_named"), row("ambiguous", "both"), row("error", "error")]
    )
    assert check == {
        "answers": 13,
        "failed": 5,
        "failed_but_right": {"other_form": 1, "old_named": 1},
        "failed_with_right_value": 4,
        "correct": 7,
        "correct_with_other_figure": 2,
        "correct_but_not_right": 0,
    }


def test_holm(study: ModuleType) -> None:
    assert study._holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert study._holm([0.9, 0.8]) == [1.0, 1.0]


def test_check_finds_a_changed_summary(
    study: ModuleType, answers: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def call(*args: str) -> int:
        monkeypatch.setattr(sys, "argv", ["x", "summary", "--results", str(answers), *args])
        monkeypatch.setattr(sys, "stdout", io.StringIO())
        return int(study.main())

    assert call() == 0
    assert call("--check") == 0
    saved = json.loads((answers / "summary.json").read_text("utf-8"))
    saved["systems"]["naive"]["tests"] += 1
    (answers / "summary.json").write_text(json.dumps(saved), encoding="utf-8")
    assert call("--check") == 1
