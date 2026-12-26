"""Run a suite against targets: every variant, every affected question, every target.

Each variant is rendered once and given to a fresh instance of every target, so no index or
cache carries over from one variant to the next. A test on an edited variant is *paired* with
the same question on the original documents: a *flip* is a question the target answered
correctly before the edit and fails after it. Flips are the robustness measure; failures on the
original documents are reported apart, as baseline failures.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from typing import Any

from docstress import __version__
from docstress.edits import ORIGINAL, Expectation, Prepared, Variant, generate_variants, prepare
from docstress.model import Question, Suite
from docstress.targets import TARGETS, Target, target_factory
from docstress.targets.base import Observation, TargetError
from docstress.trace import Diagnosis, diagnose

# A name for a system in the results: it goes into result keys ("name::variant::question") and
# file names, and must not look like a built-in target.
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._+-]{0,39}")


@dataclass(frozen=True, slots=True)
class TargetSpec:
    name: str
    options: dict[str, Any] = field(default_factory=dict, hash=False)
    # The name in the results, when one run compares several systems of the same kind (HTTP).
    label: str | None = None

    def __post_init__(self) -> None:
        if self.label is None:
            return
        if not LABEL.fullmatch(self.label):
            raise ValueError(
                f"{self.label!r} cannot name a system: use up to 40 letters, digits, spaces "
                "and . _ + -"
            )
        if self.label in TARGETS or self.label.startswith(("reference", "planted")):
            raise ValueError(f"{self.label!r} is the name of a built-in target")

    @property
    def id(self) -> str:
        """The name under which the results are reported."""
        return self.label or self.name

    def build(self) -> Target:
        return target_factory(self.name, **self.options)()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "options": dict(self.options),
            **({"label": self.label} if self.label else {}),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TargetSpec:
        return cls(data["name"], dict(data.get("options", {})), data.get("label"))


@dataclass(slots=True)
class Outcome:
    target: str
    variant: Variant
    question: Question
    expectation: Expectation
    observation: Observation
    diagnosis: Diagnosis
    baseline_passed: bool | None = None  # the same question on the original documents

    @property
    def flipped(self) -> bool:
        return (
            self.variant.family != "original"
            and bool(self.baseline_passed)
            and not (self.diagnosis.passed)
        )

    @property
    def key(self) -> str:
        return f"{self.target}::{self.variant.id}::{self.question.id}"


@dataclass(slots=True)
class RunResult:
    suite: Suite
    targets: dict[str, dict[str, Any]]  # name -> {"spec": ..., "describe": ...}
    variants: list[Variant]
    results: list[Outcome]
    documents: dict[str, dict[str, str]]  # variant id -> filename -> sha256
    pages: dict[str, dict[str, list[str]]] = field(default_factory=dict)  # variant -> file -> text
    version: str = __version__


def _ask(target: Target, question: str) -> Observation:
    try:
        return target.ask(question)
    except TargetError as error:
        return Observation(None, False, error=str(error))


def run_prepared(prepared: Prepared, build: Callable[[], Target], name: str) -> list[Outcome]:
    """Every question of one variant, asked to a fresh target.

    A target that breaks fails the test (verdict ``error``); one that cannot even read the
    documents fails all tests of the variant.
    """
    results: list[Outcome] = []
    with build() as target:
        if getattr(target, "needs_truth", False):
            target.bind_truth(prepared)  # type: ignore[attr-defined]
        extracted: dict[str, list[str]] | None = None
        broken: str | None = None
        try:
            target.open(prepared.rendered.documents)
            extracted = target.extracted_pages()
        except TargetError as error:
            broken = str(error)
        for question in prepared.questions:
            expectation = prepared.expectations[question.id]
            observation = (
                Observation(None, False, error=broken) if broken else _ask(target, question.text)
            )
            results.append(
                Outcome(
                    name,
                    prepared.variant,
                    question,
                    expectation,
                    observation,
                    diagnose(expectation, observation, extracted),
                )
            )
    return results


def run_suite(
    suite: Suite,
    targets: Sequence[TargetSpec],
    variants: Sequence[Variant] | None = None,
    progress: Callable[[str], None] | None = None,
    facts: Collection[str] | None = None,
    on_variant: Callable[[Variant, list[Outcome]], None] | None = None,
) -> RunResult:
    """Run every target on the original documents and on each variant.

    ``facts`` limits the run to those facts: their variants, and only their questions on the
    original documents (the baseline for flips). ``on_variant`` receives each variant's outcomes
    as soon as every target has answered (for live progress; raising from it stops the run).

    A target that answers none of the questions on the original documents stops the run with a
    ``TargetError``: it is not running or not reachable, and there is nothing to measure.
    """
    names = [spec.id for spec in targets]
    if len(set(names)) != len(names):
        raise ValueError("Two targets of a run need different names")
    chosen = [ORIGINAL, *(variants if variants is not None else generate_variants(suite))]
    if facts:
        chosen = [v for v in chosen if v.fact is None or v.fact in facts]
    results: list[Outcome] = []
    described: dict[str, dict[str, Any]] = {}
    documents: dict[str, dict[str, str]] = {}
    pages: dict[str, dict[str, list[str]]] = {}
    for index, variant in enumerate(chosen, start=1):
        prepared = prepare(suite, variant)
        if facts:
            prepared = prepared.for_facts(facts)
        documents[variant.id] = {d.filename: d.sha256 for d in prepared.rendered.documents}
        pages[variant.id] = {d.filename: list(d.pages) for d in prepared.rendered.documents}
        outcomes: list[Outcome] = []
        for spec in targets:
            if spec.id not in described:
                with spec.build() as probe:
                    described[spec.id] = {"spec": spec.to_dict(), "describe": probe.describe()}
            answered = run_prepared(prepared, spec.build, spec.id)
            if variant.family == "original" and all(o.observation.error for o in answered):
                raise TargetError(f"{spec.id}: {answered[0].observation.error}")
            outcomes.extend(answered)
        results.extend(outcomes)
        if on_variant:
            on_variant(variant, outcomes)
        if progress:
            progress(f"[{index}/{len(chosen)}] {variant.id}")
    baseline = {
        (r.target, r.question.id): r.diagnosis.passed
        for r in results
        if r.variant.family == "original"
    }
    for result in results:
        result.baseline_passed = baseline.get((result.target, result.question.id))
    return RunResult(suite, described, chosen, results, documents, pages=pages)
