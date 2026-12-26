"""Failure cases: one test, saved so that anyone can run it again and get the same result.

A case file is self-contained JSON: the whole suite (documents as source text), the variant's
edits, the question, the target and its settings, the SHA-256 of every rendered PDF, what the
target answered and the diagnosis. ``replay`` renders the documents again, checks that the PDFs
are byte-identical, asks a fresh target the same question and compares the new diagnosis with
the saved one.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from docstress import __version__
from docstress.edits import Expectation, Variant, prepare
from docstress.model import Suite
from docstress.runner import Outcome, TargetSpec, run_prepared

CASE_FORMAT = "docstress-case/1"


def expectation_to_dict(expectation: Expectation) -> dict[str, Any]:
    location = expectation.location
    return {
        "fact": expectation.fact,
        "expected": expectation.expected.text,
        "forbidden": [value.text for value in expectation.forbidden],
        "location": {
            "filename": location.filename,
            "sentence": location.sentence,
            "pages": list(location.pages),
            "value_page": location.value_page,
            "fragments": [[page, text] for page, text in location.fragments],
        },
    }


def make_case(
    suite: Suite,
    spec: TargetSpec,
    describe: dict[str, Any],
    result: Outcome,
    documents: dict[str, str],
) -> dict[str, Any]:
    return {
        "format": CASE_FORMAT,
        "docstress": __version__,
        "id": result.key,
        "suite": suite.to_dict(),
        "variant": result.variant.to_dict(),
        "question": {"id": result.question.id, "text": result.question.text},
        "target": {"spec": spec.to_dict(), "describe": describe},
        "documents": documents,
        "expectation": expectation_to_dict(result.expectation),
        "observation": result.observation.to_dict(),
        "diagnosis": result.diagnosis.to_dict(),
        "baseline_passed": result.baseline_passed,
    }


def save_case(case: dict[str, Any], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(case, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def load_case(path: str | Path) -> dict[str, Any]:
    case = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(case, dict) or case.get("format") != CASE_FORMAT:
        raise ValueError(f"it is not in the format {CASE_FORMAT}")
    parts = ("suite", "variant", "question", "documents", "target", "diagnosis")
    missing = [part for part in parts if part not in case]
    if missing:
        raise ValueError(f"it has no {', '.join(missing)}")
    return case


def _signature(diagnosis: dict[str, Any]) -> dict[str, Any]:
    """What must be identical for a case to count as reproduced."""
    return {
        "passed": diagnosis["passed"],
        "verdict": diagnosis["verdict"],
        "failed_stage": diagnosis["failed_stage"],
        "attribution": diagnosis["attribution"],
        "stages": {s["stage"]: s["status"] for s in diagnosis["stages"]},
    }


@dataclass(slots=True)
class Replay:
    reproduced: bool
    documents_identical: bool
    differences: list[str] = field(default_factory=list)
    diagnosis: dict[str, Any] = field(default_factory=dict)
    observation: dict[str, Any] = field(default_factory=dict)


def replay(case: dict[str, Any]) -> Replay:
    suite = Suite.from_dict(case["suite"])
    variant = Variant.from_dict(case["variant"])
    prepared = prepare(suite, variant)
    differences: list[str] = []
    rendered = {d.filename: d.sha256 for d in prepared.rendered.documents}
    for filename, digest in case["documents"].items():
        if rendered.get(filename) != digest:
            differences.append(f"{filename}: the rendered PDF differs from the saved one")
    documents_identical = not differences and set(rendered) == set(case["documents"])

    question_id = case["question"]["id"]
    one = prepared.only(question_id)
    spec = TargetSpec.from_dict(case["target"]["spec"])
    (result,) = run_prepared(one, spec.build, spec.id)
    new = result.diagnosis.to_dict()
    saved_signature, new_signature = _signature(case["diagnosis"]), _signature(new)
    if result.observation.error and case["diagnosis"]["verdict"] != "error":
        # It is probably not running: the reason helps, a list of changed stages does not.
        differences.append(f"the system broke: {result.observation.error}")
    else:
        for key, saved in saved_signature.items():
            if saved != new_signature[key]:
                differences.append(f"{key}: saved {saved!r}, now {new_signature[key]!r}")
    return Replay(
        reproduced=not differences,
        documents_identical=documents_identical,
        differences=differences,
        diagnosis=new,
        observation=result.observation.to_dict(),
    )
