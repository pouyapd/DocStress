"""Compare two reports of one suite: what a new version of a system breaks, and what it fixes.

Both runs put the same questions to the same documents, so a test of the new report has a partner
in the old one: the same variant and the same question. A *new failure* passed before and fails
now; a *fix* is the reverse.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from docstress.stats import mcnemar_exact
from docstress.wording import count


@dataclass(frozen=True, slots=True)
class Comparison:
    """One system in two reports. The lists hold the results of the new report."""

    old_name: str
    name: str
    passed_both: int
    failed_both: int
    fixed: list[dict[str, Any]]
    broken: list[dict[str, Any]]
    unpaired: int  # tests that only one of the reports has

    @property
    def tests(self) -> int:
        return self.passed_both + self.failed_both + len(self.fixed) + len(self.broken)

    @property
    def p(self) -> float:
        return mcnemar_exact(len(self.broken), len(self.fixed))


def _systems(old: dict[str, Any], new: dict[str, Any]) -> list[tuple[str, str]]:
    """The systems to compare: those with the same name, or the only one of each report."""
    before, after = list(old["targets"]), list(new["targets"])
    shared = [(name, name) for name in after if name in before]
    if not shared and len(before) == len(after) == 1:
        return [(before[0], after[0])]
    if not shared:
        raise ValueError(
            f"The reports have no system in common ({', '.join(before)}; {', '.join(after)})"
        )
    return shared


def _tests(report: dict[str, Any], system: str) -> dict[tuple[str, str], dict[str, Any]]:
    return {(r["variant"], r["question"]): r for r in report["results"] if r["target"] == system}


def compare(old: dict[str, Any], new: dict[str, Any]) -> list[Comparison]:
    """Compare every system that both reports have; ValueError when nothing can be compared."""
    if old["suite_source"] != new["suite_source"]:
        ids = (old["suite"]["id"], new["suite"]["id"])
        raise ValueError(
            f"The reports are of two versions of the suite {ids[0]}"
            if ids[0] == ids[1]
            else f"The reports are of different suites ({ids[0]}, {ids[1]})"
        )
    comparisons = []
    for old_name, name in _systems(old, new):
        before, after = _tests(old, old_name), _tests(new, name)
        shared = [key for key in after if key in before]
        if not shared:
            raise ValueError(f"The reports have no test of {name} in common")
        outcomes = [(before[key]["passed"], after[key]) for key in shared]
        comparisons.append(
            Comparison(
                old_name,
                name,
                passed_both=sum(was and now["passed"] for was, now in outcomes),
                failed_both=sum(not was and not now["passed"] for was, now in outcomes),
                fixed=[now for was, now in outcomes if now["passed"] and not was],
                broken=[now for was, now in outcomes if was and not now["passed"]],
                unpaired=len(before) + len(after) - 2 * len(shared),
            )
        )
    return comparisons


def format_comparison(comparison: Comparison) -> str:
    c = comparison
    name = c.name if c.name == c.old_name else f"{c.old_name} -> {c.name}"
    lines = [
        f"{name}: {count(c.tests, 'test')} in both reports",
        f"  passed in both {c.passed_both}, failed in both {c.failed_both}, "
        f"{count(len(c.fixed), 'fix', 'fixes')}, {count(len(c.broken), 'new failure')} "
        f"(exact McNemar p = {c.p:.3g})",
    ]
    if c.unpaired:
        lines.append(f"  left out: {count(c.unpaired, 'test')} that only one report has")
    for result in c.broken:
        diagnosis = result["diagnosis"]
        stage = diagnosis["failed_stage"]
        reason = next(s["reason"] for s in diagnosis["stages"] if s["stage"] == stage)
        lines.append(f"  new failure: {result['variant']}, {result['question']}")
        lines.append(f"    {stage}: {reason}")
    return "\n".join(lines)
