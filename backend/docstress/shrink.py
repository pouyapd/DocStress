"""Shrink a failure case to a small one that still fails the same way.

Greedy delta debugging over the suite's content: first whole documents, then blocks (headings,
paragraphs, tables) of the remaining documents, in halves and then one by one. A removal is
kept when the target, asked the same question about the re-rendered documents, still fails at
the same stage with the same verdict. The fact's own block is never removed, so the edit still
applies and the expected answer is unchanged.

Single blocks are tried in rounds until a whole round removes nothing, because a block that was
needed at first can become superfluous after a later removal. The result is minimal in the usual
sense of delta debugging: no further block can be left out on its own. A smaller case may still
exist; finding the smallest of all would mean trying every combination.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from docstress.case import CASE_FORMAT, make_case
from docstress.edits import EditError, Variant, prepare
from docstress.model import Suite
from docstress.runner import Outcome, TargetSpec, run_prepared

Signature = tuple[str | None, str]


@dataclass(slots=True)
class ShrinkResult:
    case: dict[str, Any]
    blocks_before: int
    blocks_after: int
    documents_before: int
    documents_after: int
    attempts: int
    minimal: bool  # False when the limit of attempts ended the search

    def to_dict(self) -> dict[str, Any]:
        """What the interface needs: the case, and [before, after] of its size."""
        return {
            "case": self.case,
            "blocks": [self.blocks_before, self.blocks_after],
            "documents": [self.documents_before, self.documents_after],
            "minimal": self.minimal,
        }


def _restrict(suite: Suite, keep: dict[str, list[int]]) -> Suite:
    """Keep only the listed blocks of the listed documents; drop facts no longer placed."""
    documents = [
        replace(document, blocks=tuple(document.blocks[i] for i in keep[document.id]))
        for document in suite.documents
        if keep.get(document.id)
    ]
    reduced = suite.with_documents(documents)
    placed = {f for d in reduced.documents for b in d.blocks for f in b.placeholders()}
    facts = {k: v for k, v in suite.facts.items() if k in placed}
    questions = tuple(q for q in suite.questions if q.fact in placed)
    return replace(reduced, facts=facts, questions=questions)


def _signature(result: Outcome) -> Signature:
    return result.diagnosis.failed_stage, result.diagnosis.answer.verdict


class _Search:
    """What is left of the documents, and the attempts to leave out more."""

    def __init__(self, case: dict[str, Any], max_attempts: int) -> None:
        self.suite = Suite.from_dict(case["suite"])
        self.variant = Variant.from_dict(case["variant"])
        self.question = case["question"]["id"]
        self.spec = TargetSpec.from_dict(case["target"]["spec"])
        self.wanted: Signature = (case["diagnosis"]["failed_stage"], case["diagnosis"]["verdict"])
        home, block, _ = self.suite.placement(self.suite.question(self.question).fact)
        self.fact_block = (self.suite.documents[home].id, block)
        self.keep = {d.id: list(range(len(d.blocks))) for d in self.suite.documents}
        self.max_attempts = max_attempts
        self.attempts = 0
        self.last: Outcome | None = None

    def fails_the_same(self, keep: dict[str, list[int]]) -> Outcome | None:
        self.attempts += 1
        try:
            prepared = prepare(_restrict(self.suite, keep), self.variant).only(self.question)
        except (EditError, KeyError, ValueError):
            return None
        (result,) = run_prepared(prepared, self.spec.build, self.spec.id)
        return result if _signature(result) == self.wanted else None

    def leave_out(self, document: str, blocks: list[int]) -> bool:
        """Leave these blocks out for good if the case still fails the same way."""
        if not blocks or self.attempts >= self.max_attempts:
            return False
        rest = [i for i in self.keep[document] if i not in blocks]
        candidate = {**self.keep, document: rest}
        result = self.fails_the_same(candidate)
        if result is None:
            return False
        self.keep, self.last = candidate, result
        return True

    def sweep(self, document: str, size: int) -> bool:
        """Try to leave out ``size`` neighbouring blocks at a time; was anything removed?"""
        removed, start = False, 0
        while start < len(self.keep[document]):
            chunk = self.keep[document][start : start + size]
            if self.leave_out(document, [i for i in chunk if (document, i) != self.fact_block]):
                removed = True
            else:
                start += size
        return removed


def shrink(
    case: dict[str, Any],
    max_attempts: int = 300,
    progress: Callable[[str], None] | None = None,
) -> ShrinkResult:
    if case.get("format") != CASE_FORMAT:
        raise ValueError("Not a DocStress case")
    if case["diagnosis"]["failed_stage"] is None:
        raise ValueError("The case passed; there is nothing to shrink")
    search = _Search(case, max_attempts)
    suite = search.suite

    # 1. whole documents
    for document in suite.documents:
        if document.id == search.fact_block[0]:
            continue
        if search.leave_out(document.id, search.keep[document.id]) and progress:
            progress(f"removed document {document.filename}")

    # 2. blocks: chunks of half the document, then a quarter, ... then single blocks
    for document in suite.documents:
        size = len(search.keep[document.id]) // 2
        while size > 1:
            search.sweep(document.id, size)
            size //= 2
        search.sweep(document.id, 1)

    # 3. single blocks again, until a whole round removes nothing
    while any([search.sweep(document.id, 1) for document in suite.documents]):
        pass
    minimal = search.attempts < max_attempts

    last = search.last or search.fails_the_same(search.keep)  # nothing removed: a fresh record
    if last is None:
        raise RuntimeError("The case no longer fails the same way; replay it first")
    reduced = _restrict(suite, search.keep)
    prepared = prepare(reduced, search.variant)
    documents = {d.filename: d.sha256 for d in prepared.rendered.documents}
    shrunk = make_case(reduced, search.spec, case["target"].get("describe", {}), last, documents)
    blocks_before = sum(len(d.blocks) for d in suite.documents)
    shrunk["shrunk_from"] = {
        "id": case.get("id"),
        "documents": len(suite.documents),
        "blocks": blocks_before,
    }
    return ShrinkResult(
        case=shrunk,
        blocks_before=blocks_before,
        blocks_after=sum(len(d.blocks) for d in reduced.documents),
        documents_before=len(suite.documents),
        documents_after=len(reduced.documents),
        attempts=search.attempts,
        minimal=minimal,
    )
