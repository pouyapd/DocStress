"""Turn a run into the report the CLI prints and the report explorer reads (plain JSON).

Rates come with 95% Wilson intervals. Two targets are compared on the tests both ran (same
variant, same question) with an exact McNemar test on the discordant pairs.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
from typing import Any

from docstress import __version__
from docstress.case import CASE_FORMAT, expectation_to_dict
from docstress.runner import Outcome, RunResult
from docstress.stats import mcnemar_exact, wilson
from docstress.trace import STAGES
from docstress.wording import count

REPORT_FORMAT = "docstress-report/1"


def setting(result: Outcome) -> str:
    """The edit setting without the fact: 'original', 'value_change', 'filler_300', ..."""
    return result.variant.setting


def rate(k: int, n: int) -> dict[str, Any]:
    interval = wilson(k, n)
    return {
        "k": k,
        "n": n,
        "rate": k / n if n else None,
        "ci95": list(interval) if interval else None,
    }


def _summary(results: list[Outcome]) -> dict[str, Any]:
    failures = [r for r in results if not r.diagnosis.passed]
    edited = [r for r in results if r.variant.family != "original"]
    eligible = [r for r in edited if r.baseline_passed]
    stages = Counter(r.diagnosis.failed_stage for r in failures)
    attributions = Counter(r.diagnosis.attribution for r in failures)
    verdicts = Counter(r.diagnosis.answer.verdict for r in results)
    latent = Counter(stage for r in results for stage in r.diagnosis.latent)
    ambiguous = [r for r in results if r.diagnosis.answer.verdict == "ambiguous"]
    return {
        "tests": len(results),
        "failures": len(failures),
        "pass": rate(len(results) - len(failures), len(results)),
        "flip": rate(sum(r.flipped for r in eligible), len(eligible)),
        "failed_stage": {stage: stages.get(stage, 0) for stage in STAGES},
        "unattributed": stages.get(None, 0),
        "upstream_unobservable": attributions.get("upstream_unobservable", 0),
        "verdicts": dict(verdicts),
        "ambiguous_warned": sum(bool(r.diagnosis.warned) for r in ambiguous),
        "latent": {stage: latent.get(stage, 0) for stage in STAGES if latent.get(stage)},
    }


def compare_targets(passed: dict[str, dict[tuple[str, str], bool]]) -> list[dict[str, Any]]:
    """Every pair of targets on the tests both ran; a test is a (variant, question)."""
    comparisons = []
    for a, b in combinations(passed, 2):
        shared = set(passed[a]) & set(passed[b])
        only_a = sum(passed[a][test] and not passed[b][test] for test in shared)
        only_b = sum(passed[b][test] and not passed[a][test] for test in shared)
        comparisons.append(
            {
                "a": a,
                "b": b,
                "paired_tests": len(shared),
                "only_a_passed": only_a,
                "only_b_passed": only_b,
                "mcnemar_p": mcnemar_exact(only_a, only_b),
            }
        )
    return comparisons


def build_report(run: RunResult) -> dict[str, Any]:
    by_target: dict[str, list[Outcome]] = defaultdict(list)
    for result in run.results:
        by_target[result.target].append(result)

    targets: dict[str, Any] = {}
    for name, results in by_target.items():
        families: dict[str, list[Outcome]] = defaultdict(list)
        settings: dict[str, list[Outcome]] = defaultdict(list)
        for result in results:
            families[result.variant.family].append(result)
            settings[setting(result)].append(result)
        targets[name] = {
            **run.targets[name],
            "overall": _summary(results),
            "by_family": {family: _summary(rs) for family, rs in families.items()},
            "by_setting": {key: _summary(rs) for key, rs in settings.items()},
        }

    return {
        "format": REPORT_FORMAT,
        "docstress": __version__,
        "suite": {
            "id": run.suite.id,
            "title": run.suite.title,
            "description": run.suite.description,
            "facts": {
                fact.id: {"label": fact.label, "document": fact.document, "value": fact.value.text}
                for fact in run.suite.facts.values()
            },
        },
        "suite_source": run.suite.to_dict(),
        "variants": [variant.to_dict() for variant in run.variants],
        "documents": run.documents,
        # The rendered page text of the original documents and of every variant in which some
        # test failed (for the viewer, which compares the two).
        "pages": {
            variant: pages
            for variant, pages in run.pages.items()
            if variant == "original"
            or variant in {r.variant.id for r in run.results if not r.diagnosis.passed}
        },
        "targets": targets,
        "comparisons": compare_targets(
            {
                name: {(r.variant.id, r.question.id): r.diagnosis.passed for r in results}
                for name, results in by_target.items()
            }
        ),
        "results": [
            {
                "key": r.key,
                "target": r.target,
                "variant": r.variant.id,
                "family": r.variant.family,
                "setting": setting(r),
                "fact": r.expectation.fact,
                "question": r.question.id,
                "question_text": r.question.text,
                "passed": r.diagnosis.passed,
                "baseline_passed": r.baseline_passed,
                "flipped": r.flipped,
                "expectation": expectation_to_dict(r.expectation),
                "observation": r.observation.to_dict(),
                "diagnosis": r.diagnosis.to_dict(),
            }
            for r in run.results
        ],
    }


def format_summary(report: dict[str, Any]) -> str:
    """A short plain-text table for the terminal."""

    def pct(entry: dict[str, Any]) -> str:
        if not entry["n"]:
            return "-"
        low, high = entry["ci95"]
        return f"{entry['rate']:.0%} [{low:.0%}-{high:.0%}] ({entry['k']}/{entry['n']})"

    lines = [f"Suite {report['suite']['id']}: {count(len(report['variants']), 'variant')}"]
    for name, data in report["targets"].items():
        overall = data["overall"]
        lines.append("")
        lines.append(
            f"{name}: {count(overall['failures'], 'failure')} in {count(overall['tests'], 'test')}"
        )
        passed = {family: pct(summary["pass"]) for family, summary in data["by_family"].items()}
        names = max(map(len, passed), default=0)
        rates = max(map(len, passed.values()), default=0)
        for family, summary in data["by_family"].items():
            flip = "" if family == "original" else f"flip {pct(summary['flip'])}"
            lines.append(f"  {family:<{names}}  pass {passed[family]:<{rates}}  {flip}".rstrip())
        stages = ", ".join(f"{s} {n}" for s, n in overall["failed_stage"].items() if n)
        if stages:
            lines.append(f"  failed at: {stages}")
        hidden = overall["upstream_unobservable"]
        if hidden:
            follow = "follows" if hidden == 1 else "follow"
            lines.append(f"  {count(hidden, 'failure')} {follow} an unobservable stage")
        warned = overall["ambiguous_warned"]
        if warned:
            lines.append(
                f"  {count(warned, 'answer')} stated both values but warned that the sources "
                "disagree"
            )
        errors = overall["verdicts"].get("error", 0)
        if errors:
            lines.append(f"  {count(errors, 'test')} got an error instead of an answer")
    for comparison in report["comparisons"]:
        lines.append("")
        lines.append(
            f"{comparison['a']} vs {comparison['b']}: "
            f"{count(comparison['paired_tests'], 'paired test')},"
            f" only {comparison['a']} passed {comparison['only_a_passed']},"
            f" only {comparison['b']} passed {comparison['only_b_passed']},"
            f" exact McNemar p = {comparison['mcnemar_p']:.3g}"
        )
    return "\n".join(lines)


def case_from_report(report: dict[str, Any], key: str) -> dict[str, Any]:
    """The case file of one test, assembled from a report (the report viewer does the same)."""
    result = next(r for r in report["results"] if r["key"] == key)
    variant = next(v for v in report["variants"] if v["id"] == result["variant"])
    target = report["targets"][result["target"]]
    return {
        "format": CASE_FORMAT,
        "docstress": report["docstress"],
        "id": key,
        "suite": report["suite_source"],
        "variant": variant,
        "question": {"id": result["question"], "text": result["question_text"]},
        "target": {"spec": target["spec"], "describe": target["describe"]},
        "documents": report["documents"][result["variant"]],
        "expectation": result["expectation"],
        "observation": result["observation"],
        "diagnosis": result["diagnosis"],
        "baseline_passed": result["baseline_passed"],
    }
