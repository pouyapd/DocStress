"""Shrinking a failure: nothing that is left can be left out, and the search says when it is cut."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from docstress import cli
from docstress.app import create_app
from docstress.browser import shrink_json
from docstress.case import make_case, replay, save_case
from docstress.edits import ORIGINAL, Variant, generate_variants, prepare
from docstress.model import Suite, builtin_suite
from docstress.render import RenderedDocument
from docstress.runner import TargetSpec, run_prepared
from docstress.shrink import shrink
from docstress.targets import TARGETS, Observation, Target

SHELF = Suite.from_dict(
    {
        "id": "shelf",
        "title": "A shelf",
        "description": "Two short documents.",
        "facts": [
            {
                "id": "load",
                "document": "manual",
                "label": "Highest load",
                "value": {"number": 40, "unit": "kg"},
                "alternative": {"number": 50, "unit": "kg"},
            }
        ],
        "documents": [
            {
                "id": "manual",
                "title": "Manual",
                "filename": "manual.pdf",
                "blocks": [
                    {"kind": "heading", "text": "Alpha"},
                    {"kind": "paragraph", "text": "The shelf carries {fact:load}."},
                    {"kind": "paragraph", "text": "Bravo."},
                    {"kind": "paragraph", "text": "Charlie."},
                ],
            },
            {
                "id": "notes",
                "title": "Notes",
                "filename": "notes.pdf",
                "blocks": [
                    {"kind": "heading", "text": "Echo"},
                    {"kind": "paragraph", "text": "Foxtrot."},
                    {"kind": "paragraph", "text": "Golf."},
                ],
            },
        ],
        "questions": [{"id": "q_load", "fact": "load", "text": "How much does the shelf carry?"}],
    }
)

# When the system below fails, by the words that are still in the documents.
RULES: dict[str, Callable[[str], bool]] = {
    "always": lambda text: True,
    "needs two": lambda text: "Charlie" in text and "Golf" in text,
    # Alpha is needed only as long as Bravo is there, and Bravo is left out after Alpha was tried.
    "needs one at first": lambda text: (
        "Charlie" in text and ("Alpha" in text or "Bravo" not in text)
    ),
    # The same, and Bravo is needed as long as Echo is there: it takes two rounds more.
    "needs two at first": lambda text: (
        "Golf" in text
        and ("Alpha" in text or "Bravo" not in text)
        and ("Bravo" in text or "Echo" not in text)
    ),
}


class Fussy(Target):
    """Answers right, unless its rule says that it fails on these documents."""

    asked = 0

    def __init__(self, rule: str) -> None:
        self.fails = RULES[rule]

    def open(self, documents: Sequence[RenderedDocument]) -> None:
        self.text = " ".join(page for document in documents for page in document.pages)

    def ask(self, question: str) -> Observation:
        Fussy.asked += 1
        return Observation("No idea." if self.fails(self.text) else "It carries 40 kg.", False)


@pytest.fixture
def fussy(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], dict[str, Any]]:
    """The failure of a system with this rule, as a case."""
    monkeypatch.setitem(TARGETS, "fussy", f"{__name__}:Fussy")

    def case(rule: str) -> dict[str, Any]:
        made = failures(SHELF, ORIGINAL, TargetSpec("fussy", {"rule": rule}))
        Fussy.asked = 0
        return made[0]

    return case


def failures(suite: Suite, variant: Variant, spec: TargetSpec) -> list[dict[str, Any]]:
    prepared = prepare(suite, variant)
    documents = {d.filename: d.sha256 for d in prepared.rendered.documents}
    return [
        make_case(suite, spec, {}, result, documents)
        for result in run_prepared(prepared, spec.build, spec.id)
        if not result.diagnosis.passed
    ]


def texts(case: dict[str, Any]) -> list[str]:
    return [block["text"] for d in case["suite"]["documents"] for block in d["blocks"]]


def test_everything_the_failure_does_not_need_is_left_out(fussy: Any) -> None:
    case = fussy("always")
    result = shrink(case)
    assert texts(result.case) == ["The shelf carries {fact:load}."]
    assert (result.documents_before, result.documents_after) == (2, 1)
    assert (result.blocks_before, result.blocks_after) == (7, 1)
    assert result.case["shrunk_from"] == {"id": case["id"], "documents": 2, "blocks": 7}


def test_what_the_failure_needs_stays_in_every_document(fussy: Any) -> None:
    result = shrink(fussy("needs two"))
    assert texts(result.case) == ["The shelf carries {fact:load}.", "Charlie.", "Golf."]
    assert (result.documents_after, result.blocks_after) == (2, 3)
    assert result.minimal
    assert replay(result.case).reproduced


@pytest.mark.parametrize(
    ("rule", "needed"), [("needs one at first", "Charlie."), ("needs two at first", "Golf.")]
)
def test_a_block_that_was_needed_at_first_is_tried_again(
    fussy: Any, rule: str, needed: str
) -> None:
    result = shrink(fussy(rule))
    assert texts(result.case) == ["The shelf carries {fact:load}.", needed]
    assert result.minimal


def test_the_search_ends_at_its_limit_and_says_so(fussy: Any) -> None:
    full = shrink(fussy("needs two"))
    assert full.attempts == Fussy.asked  # one attempt is one question to the system
    for limit in (1, 2, 5):
        cut = shrink(fussy("needs two"), max_attempts=limit)
        assert not cut.minimal
        # Exactly the limit, and one more to record the failure when nothing could be left out.
        nothing_left_out = cut.blocks_after == cut.blocks_before
        assert cut.attempts == Fussy.asked == limit + nothing_left_out
        assert cut.blocks_after > full.blocks_after
        assert replay(cut.case).reproduced


def without_block(suite: dict[str, Any], document: int, block: int) -> Suite:
    """The suite with one block less, and without the facts and questions that were in it."""
    left = json.loads(json.dumps(suite))
    del left["documents"][document]["blocks"][block]
    left["documents"] = [d for d in left["documents"] if d["blocks"]]
    text = json.dumps(left["documents"])
    left["facts"] = [f for f in left["facts"] if f"{{fact:{f['id']}}}" in text]
    kept = {f["id"] for f in left["facts"]}
    left["questions"] = [q for q in left["questions"] if q["fact"] in kept]
    return Suite.from_dict(left)


@pytest.mark.parametrize(
    ("name", "edit"),
    [
        ("arden_hx200", "boundary_shift/warranty/filler_150"),
        ("arden_hx200", "boundary_shift/service_interval/page_split_before_value"),
        ("arden_hx200", "structure_change/service_interval/to_table"),
        ("arden_hx200", "superseded_edition/weight"),
        ("kestrel_sla", "superseded_edition/service_credit"),
        ("northwind_handbook", "boundary_shift/probation/filler_600"),
        ("orchard_fire_safety", "boundary_shift/alarm_test/filler_600"),
    ],
)
def test_no_block_can_be_left_out_of_a_shrunk_failure(name: str, edit: str) -> None:
    """Real failures of the baseline, checked by leaving out every block that is left. In all but
    one of them, one round over the blocks left some that the failure did not need."""
    suite = builtin_suite(name)
    variant = next(v for v in generate_variants(suite) if v.id == edit)

    def failure(suite: Suite) -> dict[str, Any] | None:
        found = failures(suite, variant, TargetSpec("naive"))
        return next((c for c in found if c["expectation"]["fact"] == variant.fact), None)

    def kind(case: dict[str, Any] | None) -> tuple[str, str] | None:
        return case and (case["diagnosis"]["failed_stage"], case["diagnosis"]["verdict"])

    case = failure(suite)
    assert case is not None
    result = shrink(case)
    left = result.case["suite"]
    assert result.minimal
    assert kind(failure(Suite.from_dict(left))) == kind(case)
    home = Suite.from_dict(left).placement(case["expectation"]["fact"])[:2]
    others = [
        (d, b)
        for d, document in enumerate(left["documents"])
        for b in range(len(document["blocks"]))
        if (d, b) != home
    ]
    assert len(others) == result.blocks_after - 1 > 0
    for d, b in others:
        assert kind(failure(without_block(left, d, b))) != kind(case)


def test_every_interface_says_whether_the_case_is_minimal(
    fussy: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    case = fussy("needs two")
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1")
    answer = client.post("/api/shrink", json=case).json()
    assert answer == json.loads(shrink_json(json.dumps(case))) == shrink(case).to_dict()
    assert (answer["documents"], answer["blocks"], answer["minimal"]) == ([2, 2], [7, 3], True)
    path = str(save_case(case, tmp_path / "case.json"))
    assert cli.main(["shrink", path]) == 0
    assert "limit" not in capsys.readouterr().out
    assert cli.main(["shrink", path, "--max-attempts", "2"]) == 0
    assert "Stopped at the limit" in capsys.readouterr().out
