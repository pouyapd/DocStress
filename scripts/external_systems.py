"""The external-systems study: collect the runs, read every answer a second time, count.

    python scripts/external_systems.py collect ARTIFACTS   # one folder per job of the workflow
    python scripts/external_systems.py summary             # the tables, from the saved answers
    python scripts/external_systems.py summary --check     # same numbers as summary.json?
    python scripts/external_systems.py corrected           # the same answers, judged as of today

The design, the rules in this file and the predictions were published before the run:
evaluation/external-systems/PROTOCOL.md. ``collect`` writes ``answers.jsonl`` (one line per test,
with the answer) and ``runs.json`` (versions, times, replays); it also runs the two built-in
systems, which are deterministic, for the paired comparisons. ``summary`` needs only those two
files, so anyone can repeat the counting, or read the answers and disagree with a rule.

The run showed one error in DocStress's answer check and one in the second reading below. Both are
corrected since (this file as of the run: commit 3a8c27e). The numbers of the run stay as they
are; ``corrected`` gives the numbers after the corrections, from the saved reports, without asking
the systems again.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from docstress.edits import Prepared, Variant  # noqa: E402
from docstress.model import Suite, builtin_suite  # noqa: E402
from docstress.render import RenderedDocument  # noqa: E402
from docstress.report import build_report  # noqa: E402
from docstress.runner import TargetSpec, run_suite  # noqa: E402
from docstress.stats import mcnemar_exact, wilson  # noqa: E402
from docstress.targets.base import Observation, Target  # noqa: E402

RESULTS = ROOT / "evaluation" / "external-systems" / "results"
EXTERNAL = {"langchain": "LangChain example", "llamaindex": "LlamaIndex example"}
BUILTIN = ("naive", "grounded")
ORDER = (*EXTERNAL.values(), *BUILTIN)
STAGES = ("extraction", "retrieval", "answer", "citation")
BOOTSTRAP_ROUNDS = 2000
BOOTSTRAP_SEED = 20261226


# --- The second reading --------------------------------------------------------------------
# A rule-based reader that shares no code with DocStress's answer check and is more generous:
# it converts units, reads number words, ranges and words of frequency, and accepts an outdated
# figure that is named as outdated.


@dataclass(frozen=True, slots=True)
class Quantity:
    dimension: str
    size: float  # in the base unit of the dimension
    unit: str
    start: int
    end: int

    def same(self, other: Quantity) -> bool:
        """Equal, or within 0.5% after a conversion, which may be rounded (86 kg, 190 lb)."""
        margin = 1e-9 if self.unit == other.unit else 0.005
        near = abs(self.size - other.size) <= margin * abs(other.size)
        return self.dimension == other.dimension and near


# (dimension, the unit as written, its size in the base unit). Where two could match, the longer
# stands first: "km/h" before "km", "watt-hours" before "watts".
_UNITS: tuple[tuple[str, str, float], ...] = (
    ("speed", r"km/h|kph|(?i:kmh|kilomet(?:er|re)s? (?:per|an) hour)", 1),
    ("speed", r"(?i:mph|miles? (?:per|an) hour)", 1.609344),
    ("speed", r"m/s|(?i:met(?:er|re)s? per second)", 3.6),
    ("flow", r"[Ll]/min|(?i:lit(?:er|re)s? (?:per|a) minute)", 1),
    ("rotation", r"(?i:rpm|r/min|rev/min|revolutions? (?:per|a) minute)", 1),
    ("energy", r"kWh|(?i:kilowatt[- ]?hours?)", 1000),
    ("energy", r"Wh|(?i:watt[- ]?hours?)", 1),
    ("power", r"kW|(?i:kilowatts?)", 1000),
    ("power", r"W|(?i:watts?)", 1),
    ("power", r"(?i:hp|horsepower)", 745.7),
    ("voltage", r"kV|(?i:kilovolts?)", 1000),
    ("voltage", r"V|(?i:volts?)", 1),
    ("pressure", r"MPa|(?i:megapascals?)", 10),
    ("pressure", r"kPa|(?i:kilopascals?)", 0.01),
    ("pressure", r"(?i:bars?)", 1),
    ("pressure", r"(?i:psi)", 0.0689476),
    ("sound", r"(?i:dB ?\(A\)|dBA|dB|decibels?)", 1),
    ("share", r"%|(?i:per ?cent)", 1),
    ("storage", r"TB|(?i:terabytes?)", 1000),
    ("storage", r"GB|(?i:gigabytes?)", 1),
    ("storage", r"MB|(?i:megabytes?)", 0.001),
    ("volume", r"m[Ll]|(?i:millilit(?:er|re)s?)", 1),
    ("volume", r"[Ll]|(?i:lit(?:er|re)s?)", 1000),
    ("mass", r"(?i:kgs?|kilos?|kilograms?)", 1),
    ("mass", r"(?i:lbs?|pounds?)", 0.45359237),
    ("mass", r"g|(?i:grams?)", 0.001),
    ("time", r"(?i:years?)", 12 * 43830),  # minutes; a month is a twelfth of 365.25 days
    ("time", r"(?i:months?)", 43830),
    ("time", r"(?i:weeks?)", 10080),
    ("time", r"(?i:days?)", 1440),
    ("time", r"h|(?i:hrs?|hours?)", 60),
    ("time", r"(?i:mins?|minutes?)", 1),
    ("time", r"s|(?i:secs?|seconds?)", 1 / 60),
    ("length", r"km|(?i:kilomet(?:er|re)s?)", 1_000_000),
    ("length", r"cm|(?i:centimet(?:er|re)s?)", 10),
    ("length", r"mm|(?i:millimet(?:er|re)s?)", 1),
    ("length", r"m|(?i:met(?:er|re)s?)", 1000),
    ("fahrenheit", r"[°º]\s?F|℉|F|(?i:deg(?:rees?)? f(?:ahrenheit)?|fahrenheit)", 1),
    ("temperature", r"[°º]\s?C|℃|C|(?i:deg(?:rees?)? c(?:elsius)?|celsius|degrees)|[°º]", 1),
)
_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
)
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety"
_WORDS = {word: value for value, word in enumerate(_ONES.split())}
_WORDS |= {word: 10 * value for value, word in enumerate(_TENS.split(), start=2)}
_WORD = "|".join(sorted([*_WORDS, "hundred", "thousand"], key=len, reverse=True))
_NUMBER = (
    r"(?<![\w.,])\d{1,3}(?:[,\u00a0\u202f]\d{3})+(?:\.\d+)?|(?<![\w.,])\d+(?:\.\d+)?"
    rf"|(?i:\b(?:{_WORD})(?:(?:[ -]|\s+and\s+)(?:{_WORD}))*\b)"
)
_UNIT = "|".join(f"(?P<u{i}>{form})" for i, (_, form, _) in enumerate(_UNITS))
_QUANTITY = re.compile(rf"(?P<n>{_NUMBER})\s*[-\u2010\u2011]?\s*(?:{_UNIT})(?![A-Za-z])")
# "4 to 40 °C", "4-40 °C": the first number has the unit of the second.
_RANGE = re.compile(rf"(?P<n>{_NUMBER})\s*(?:-|\u2013|\u2014|\bto\b|\band\b)\s*$")
_BARE = re.compile(_NUMBER)
# Read only when the answer states no time with a number: "The alarm is tested weekly."
_PERIODS = (
    (r"half an hour", 30),
    (r"four times (?:a|per|each) day", 6 * 60),
    (r"twice (?:a|per|each) day|twice daily", 12 * 60),
    (r"twice (?:a|per|each) year|twice yearly|half-yearly|semi-?annual(?:ly)?", 6 * 43830),
    (r"every other week|fortnightly", 14 * 1440),
    (r"(?:every|each|once (?:a|per|every)|within a|a) week|weekly", 7 * 1440),
    (r"(?:every|each|once (?:a|per|every)|within a|a) month|monthly", 43830),
    (r"(?:every|each|once (?:a|per|every)|within a|a) year|yearly|annual(?:ly)?", 12 * 43830),
    (r"(?:every|each|once (?:a|per|every)|within a|a) day|daily", 1440),
)
_MARKUP = re.compile(r"[*`]|__")
_END = re.compile(r"[.!?;]\s+")
_OLD = re.compile(
    r"supersed|previous|(?<!\bor )(?<!\bno )(?<!\bnot )earlier|older|\bold\b|outdated|former"
    r"|no longer|\bprior\b|obsolete|originally|used to",
    re.IGNORECASE,
)
_NOT = re.compile(r"\b(?:not|instead of|rather than)\s*$", re.IGNORECASE)
_DECLINES = re.compile(
    r"\b(?:do|does|did|could|can|is|are|was)(?:n[o']t| not)\b[^.]{0,40}\b(?:know|mention|specif"
    r"|stat|provid|contain|say|giv|find|found|determin|answer|includ|available|clear)"
    r"|\b(?:cannot|unable to)\b|\bno (?:\w+ )?(?:information|mention|details?|answer)\b"
    r"|\bnot (?:\w+ )?(?:mentioned|specified|stated|provided|given|found|available)\b",
    re.IGNORECASE,
)


def _number(text: str) -> float:
    if text[0].isdigit():
        return float(re.sub(r"[,\u00a0\u202f]", "", text))
    total = part = 0
    for word in re.findall("[a-z]+", text.lower()):
        if word == "hundred":
            part = (part or 1) * 100
        elif word == "thousand":
            total, part = total + (part or 1) * 1000, 0
        else:
            part += _WORDS.get(word, 0)  # "and" adds nothing
    return total + part


def quantities(text: str) -> list[Quantity]:
    """Every number with a unit in the text, in the base unit of its dimension."""
    found: list[Quantity] = []
    for match in _QUANTITY.finditer(text):
        unit = next(i for i in range(len(_UNITS)) if match[f"u{i}"] is not None)
        numbers = [(match["n"], match.start())]
        first = _RANGE.search(text, 0, match.start())
        if first and not any(q.start == first.start() for q in found):
            numbers.insert(0, (first["n"], first.start()))
        dimension, form, factor = _UNITS[unit]
        for number, start in numbers:
            size = _number(number) * factor
            if dimension == "fahrenheit":
                size = (size - 32) / 1.8
            name = "temperature" if dimension == "fahrenheit" else dimension
            found.append(Quantity(name, size, form, start, match.end()))
    if not any(q.dimension == "time" for q in found):
        for pattern, minutes in _PERIODS:
            period = re.search(rf"\b(?:{pattern})\b", text, re.IGNORECASE)
            if period:
                found.append(Quantity("time", minutes, "period", period.start(), period.end()))
                break
    return found


def _in_brackets(text: str, position: int) -> tuple[int, int] | None:
    """The brackets around this position, if any."""
    start = text.rfind("(", 0, position)
    if start <= text.rfind(")", 0, position):
        return None
    end = text.find(")", position)
    return start, len(text) if end < 0 else end


def _named_as_old(text: str, old: Quantity, right: Sequence[Quantity]) -> bool:
    """Does the sentence say that this figure is the outdated one?

    A remark in brackets is about the figure in them, or else about the last figure before them:
    "20 km/h (superseded edition) and 25 km/h (current edition)" calls 20 km/h outdated.
    """
    before, after = text[: old.start], text[old.end :]
    if _NOT.search(before) or (
        re.search(r"\bfrom\s*$", before, re.IGNORECASE) and re.match(r"\s*to\b", after)
    ):
        return True
    start = max((m.end() for m in _END.finditer(before)), default=0)
    stop = _END.search(after)
    for mark in _OLD.finditer(text, start, old.end + (stop.start() if stop else len(after))):
        brackets = _in_brackets(text, mark.start())
        if brackets and not brackets[0] < old.start < brackets[1]:
            before_them = [q for q in (old, *right) if q.end <= brackets[0]]
            if before_them:
                if max(before_them, key=lambda q: q.end) is old:
                    return True
                continue
        low, high = min(mark.start(), old.start), max(mark.end(), old.end)
        if not any(low < q.start < high for q in right):
            return True
    return False


READINGS = {
    "right": "states the right value and no other of its kind",
    "right_and_other": "states the right value, and another figure of its kind",
    "right_old_named": "states both values and says which one is outdated",
    "both": "states both values without saying which one applies",
    "old": "states the outdated value only",
    "other": "states another figure of the same kind",
    "number": "contains the right number, but without its unit",
    "declined": "says that it does not know",
    "none": "states no figure of this kind",
    "error": "the system broke",
}
RIGHT = ("right", "right_and_other", "right_old_named")


def second_reading(answer: str | None, expected: str, old: Iterable[str] = ()) -> str:
    """What the answer says, as one of ``READINGS``. Whether the system broke is not for a reader
    of answers to see; ``rows_of`` sets "error" from the run."""
    text = " ".join(_MARKUP.sub("", answer or "").replace("\u2019", "'").split())
    want = quantities(expected)[0]
    outdated = [quantities(value)[0] for value in old]
    stated = [q for q in quantities(text) if q.dimension == want.dimension]
    right = [q for q in stated if q.same(want)]
    wrong = [q for q in stated if any(q.same(v) for v in outdated)]
    if right and wrong:
        named = all(_named_as_old(text, q, right) for q in wrong)
        return "right_old_named" if named else "both"
    if right:
        return "right" if len(right) == len(stated) else "right_and_other"
    if wrong:
        return "old"
    if stated:
        return "other"
    number = _number(match[0]) if (match := _BARE.search(expected)) else None
    if any(_number(m[0]) == number for m in _BARE.finditer(text)):
        return "number"
    return "declined" if _DECLINES.search(text) else "none"


# --- Collecting ------------------------------------------------------------------------------


def _shows(passages: list[dict[str, Any]] | None, value: str) -> bool | None:
    """Is the value in a retrieved passage, of whichever document?"""
    if passages is None:
        return None
    want = quantities(value)[0]
    return any(q.same(want) for passage in passages for q in quantities(passage["text"]))


def rows_of(report: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per test of a DocStress report: what was asked, answered, decided and read."""
    rows = []
    for r in report["results"]:
        expected, old = r["expectation"]["expected"], r["expectation"]["forbidden"]
        observation, diagnosis = r["observation"], r["diagnosis"]
        verdict = diagnosis["verdict"]
        broke = verdict == "error"
        rows.append(
            {
                "system": r["target"],
                "suite": report["suite"]["id"],
                "variant": r["variant"],
                "family": r["family"],
                "fact": r["fact"],
                "question": r["question_text"],
                "expected": expected,
                "outdated": old,
                "answer": observation["error"] if broke else observation["answer"],
                "verdict": verdict,
                "passed": r["passed"],
                "flipped": r["flipped"],
                "failed_stage": diagnosis["failed_stage"],
                "stages": {s["stage"]: s["status"] for s in diagnosis["stages"]},
                "retrieved_right": _shows(observation["passages"], expected),
                "retrieved_outdated": _shows(observation["passages"], old[0]) if old else None,
                "reading": "error"
                if broke
                else second_reading(observation["answer"], expected, old),
            }
        )
    return rows


def _in_order(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """By system and suite, and the tests of each in the order of the run."""
    return sorted(rows, key=lambda r: (ORDER.index(r["system"]), r["suite"]))


def _write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    lines = (json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    path.write_text("".join(lines), encoding="utf-8", newline="\n")


def _write_json(path: Path, data: Any) -> None:
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def collect(artifacts: Path, out: Path) -> None:
    rows: list[dict[str, Any]] = []
    runs: list[dict[str, Any]] = []
    suites = set()
    for path in sorted(artifacts.glob("*/report.json")):
        report = json.loads(path.read_text(encoding="utf-8"))
        rows += rows_of(report)
        suites.add(report["suite"]["id"])
        job = json.loads((path.parent / "job.json").read_text(encoding="utf-8"))
        replays = path.parent / "replays.txt"
        lines = replays.read_text(encoding="utf-8").splitlines() if replays.exists() else []
        runs.append(
            {
                **job,
                "tests": len(report["results"]),
                "failures": sum(not r["passed"] for r in report["results"]),
                "replayed": sum(re.match(r"(NOT )?REPRODUCED ", x) is not None for x in lines),
                "reproduced": sum(x.startswith("REPRODUCED ") for x in lines),
            }
        )
    for name in sorted(suites):
        run = run_suite(builtin_suite(name), [TargetSpec(target) for target in BUILTIN])
        rows += rows_of(build_report(run))
        print(f"{name}: built-in systems done", file=sys.stderr)
    out.mkdir(parents=True, exist_ok=True)
    _write_rows(out / "answers.jsonl", _in_order(rows))
    _write_json(out / "runs.json", runs)
    print(f"{len(rows)} tests from {len(runs)} jobs -> {out}")


# --- Judging the saved answers again ---------------------------------------------------------


class _SavedAnswers(Target):
    """Gives the answers of a saved report again, instead of the system that gave them."""

    needs_truth = True  # the runner then says which variant comes next

    def __init__(self, report: dict[str, Any]) -> None:
        (self.saved,) = report["targets"].values()
        self.results = {(r["variant"], r["question_text"]): r for r in report["results"]}

    def describe(self) -> dict[str, Any]:
        return dict(self.saved["describe"])

    def bind_truth(self, prepared: Prepared) -> None:
        self.prepared = prepared

    def open(self, documents: Sequence[RenderedDocument]) -> None:
        """The answers are there already."""

    def extracted_pages(self) -> dict[str, list[str]]:
        """A report says whether the system lost text, but does not hold the text it read."""
        for result in self.results.values():
            if result["diagnosis"]["stages"][0]["status"] != "pass":
                raise ValueError("only for systems that read the documents without a loss")
        return {d.filename: list(d.pages) for d in self.prepared.rendered.documents}

    def ask(self, question: str) -> Observation:
        result = self.results[self.prepared.variant.id, question]
        return Observation.from_dict(result["observation"])


@dataclass(frozen=True)
class _SavedSystem(TargetSpec):
    report: dict[str, Any] = field(default_factory=dict, compare=False)

    def build(self) -> Target:
        return _SavedAnswers(self.report)


def rejudged(report: dict[str, Any]) -> dict[str, Any]:
    """The report of one system, with the same answers judged by the DocStress of today."""
    (saved,) = report["targets"].values()
    spec = saved["spec"]
    system = _SavedSystem(spec["name"], spec["options"], spec.get("label"), report)
    variants = [Variant.from_dict(v) for v in report["variants"] if v["id"] != "original"]
    return build_report(run_suite(Suite.from_dict(report["suite_source"]), [system], variants))


def judged_again(rows: list[dict[str, Any]], reports: Path) -> list[dict[str, Any]]:
    """The saved rows as today's answer check and second reading would write them."""
    today = []
    for path in sorted(reports.glob("*.json.gz")):
        today += rows_of(rejudged(json.loads(gzip.decompress(path.read_bytes()))))
    for row in rows:
        if row["system"] in BUILTIN:  # the benchmark repeats their verdicts
            reading = second_reading(row["answer"], row["expected"], row["outdated"])
            today.append({**row, "reading": reading})
    return _in_order(today)


def corrections(rows: list[dict[str, Any]], today: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The tests whose verdict or reading is another one today: [as of the run, today]."""
    known = ("system", "suite", "variant", "question", "expected", "outdated", "answer")
    return [
        {k: then[k] for k in known}
        | {k: [then[k], now[k]] for k in ("verdict", "reading") if then[k] != now[k]}
        for then, now in zip(rows, today, strict=True)
        if (then["verdict"], then["reading"]) != (now["verdict"], now["reading"])
    ]


# --- Counting --------------------------------------------------------------------------------


def _rate(k: int, n: int) -> dict[str, Any]:
    interval = wilson(k, n)
    return {"k": k, "n": n, "ci95": [round(v, 4) for v in interval] if interval else None}


def _bootstrap(by_fact: dict[tuple[str, str], list[int]]) -> list[float]:
    """95% interval of the mean when whole facts are drawn, with all their tests."""
    facts = sorted(by_fact)
    rng = random.Random(BOOTSTRAP_SEED)  # noqa: S311 - a fixed seed makes it repeatable
    means = []
    for _ in range(BOOTSTRAP_ROUNDS):
        values = [v for _ in facts for v in by_fact[facts[rng.randrange(len(facts))]]]
        means.append(sum(values) / len(values))
    means.sort()
    return [round(means[int(q * BOOTSTRAP_ROUNDS) - (q > 0.5)], 4) for q in (0.025, 0.975)]


def _clustered(rows: Iterable[dict[str, Any]], value: Any) -> dict[tuple[str, str], list[int]]:
    by_fact: dict[tuple[str, str], list[int]] = defaultdict(list)
    for row in rows:
        by_fact[(row["suite"], row["fact"])].append(int(value(row)))
    return by_fact


def _right(row: dict[str, Any]) -> bool:
    """The outcome that is comparable between systems: only two of the four cite pages."""
    return bool(row["verdict"] == "correct")


def _system(rows: list[dict[str, Any]]) -> dict[str, Any]:
    families: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        families[row["family"]].append(row)
    failures = [r for r in rows if not r["passed"]]
    stages = Counter(r["failed_stage"] for r in failures)
    eligible = {(r["suite"], r["fact"]) for r in families["original"] if r["passed"]}
    old = [r for r in rows if r["outdated"] and r["family"] == "superseded_edition"]
    return {
        "tests": len(rows),
        "passed": _rate(len(rows) - len(failures), len(rows)),
        "right": {
            **_rate(sum(map(_right, rows)), len(rows)),
            "ci95_facts": _bootstrap(_clustered(rows, _right)),
        },
        "by_family": {
            family: {
                "passed": _rate(sum(r["passed"] for r in part), len(part)),
                "flipped": sum(r["flipped"] for r in part),
                "eligible": sum((r["suite"], r["fact"]) in eligible for r in part),
            }
            for family, part in families.items()
        },
        "failed_stage": {stage: stages.get(stage, 0) for stage in STAGES},
        "verdicts": dict(sorted(Counter(r["verdict"] for r in rows).items())),
        # Where the retrieval check may be too strict: right answers although it said that the
        # statement was not retrieved, and failures it takes the blame for with the value there.
        "right_without_retrieval": sum(
            _right(r) and r["stages"]["retrieval"] == "fail" for r in rows
        ),
        "retrieval_failures_with_value": sum(
            r["failed_stage"] == "retrieval" and bool(r["retrieved_right"]) for r in rows
        ),
        "superseded_edition": {
            f"{'right' if a else 'no right'}, {'outdated' if b else 'no outdated'}": {
                "tests": len(part),
                "passed": sum(r["passed"] for r in part),
            }
            for a in (True, False)
            for b in (True, False)
            if (
                part := [
                    r for r in old if (r["retrieved_right"], r["retrieved_outdated"]) == (a, b)
                ]
            )
        },
        "readings": {
            verdict: dict(Counter(r["reading"] for r in rows if r["verdict"] == verdict))
            for verdict in sorted({r["verdict"] for r in rows})
        },
    }


def _check(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """DocStress's answer check against the second reading, on the answers of language models."""
    failed = [r for r in rows if r["verdict"] not in ("correct", "error")]
    by_reading = Counter(r["reading"] for r in failed)
    right = [r for r in rows if r["verdict"] == "correct"]
    return {
        "answers": len(rows),
        "failed": len(failed),
        "failed_but_right": {
            "other_form": by_reading["right"] + by_reading["right_and_other"],
            "old_named": by_reading["right_old_named"],
        },
        "failed_with_right_value": sum(by_reading[k] for k in (*RIGHT, "both", "number")),
        "correct": len(right),
        "correct_with_other_figure": sum(r["reading"] == "right_and_other" for r in right),
        "correct_but_not_right": sum(r["reading"] not in RIGHT for r in right),
    }


def _holm(values: list[float]) -> list[float]:
    """p-values adjusted for the number of comparisons (Holm's step-down method)."""
    adjusted = [0.0] * len(values)
    highest = 0.0
    for rank, index in enumerate(sorted(range(len(values)), key=values.__getitem__)):
        highest = max(highest, min(1.0, (len(values) - rank) * values[index]))
        adjusted[index] = highest
    return adjusted


def _pairs(by_system: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    pairs = []
    for a, b in combinations([s for s in ORDER if s in by_system], 2):
        if a in BUILTIN and b in BUILTIN:  # already in the benchmark
            continue
        first, second = (
            {(r["suite"], r["variant"], r["question"]): r for r in by_system[name]}
            for name in (a, b)
        )
        shared = sorted(set(first) & set(second))
        outcomes = [(first[k], _right(first[k]), _right(second[k])) for k in shared]
        only_a = sum(x and not y for _, x, y in outcomes)
        only_b = sum(y and not x for _, x, y in outcomes)
        differences: dict[tuple[str, str], list[int]] = defaultdict(list)
        for row, x, y in outcomes:
            differences[(row["suite"], row["fact"])].append(int(x) - int(y))
        pairs.append(
            {
                "a": a,
                "b": b,
                "tests": len(shared),
                "only_a": only_a,
                "only_b": only_b,
                "difference": round((only_a - only_b) / len(shared), 4),
                "ci95_facts": _bootstrap(differences),
                "p": mcnemar_exact(only_a, only_b),
            }
        )
    for pair, p in zip(pairs, _holm([p["p"] for p in pairs]), strict=True):
        pair["p"], pair["p_holm"] = (float(f"{value:.3g}") for value in (pair["p"], p))
    return pairs


def _predictions(
    by_system: dict[str, list[dict[str, Any]]], check: dict[str, Any], replays: dict[str, Any]
) -> list[dict[str, Any]]:
    """The six predictions of the protocol, in its order: what was measured, and did it hold?"""
    programs = list(EXTERNAL.values())

    def share(name: str, family: str, value: Any) -> tuple[int, int]:
        part = [r for r in by_system[name] if r["family"] == family]
        return sum(bool(value(r)) for r in part), len(part)

    def passed(row: dict[str, Any]) -> bool:
        return bool(row["passed"])

    original = {name: share(name, "original", _right) for name in by_system}
    families = sorted({r["family"] for r in by_system[programs[0]]} - {"original"})
    lowest = {
        name: min(families, key=lambda f: (lambda k, n: k / n)(*share(name, f, passed)))
        for name in programs
    }
    outdated = {name: share(name, "superseded_edition", passed) for name in programs}
    breaks = {}
    for name in programs:
        rows = by_system[name]
        before = {(r["suite"], r["fact"]) for r in rows if r["family"] == "original" and passed(r)}
        cut = [r for r in rows if "/page_split" in r["variant"]]
        eligible = [r for r in cut if (r["suite"], r["fact"]) in before]
        breaks[name] = (sum(r["flipped"] for r in eligible), len(eligible))
    form = (check["failed_but_right"]["other_form"], check["answers"])
    again = tuple(sum(r[key] for r in replays.values()) for key in ("reproduced", "replayed"))
    results: list[tuple[str, dict[str, Any], bool]] = [
        (
            "more right answers on the original documents than either built-in system",
            original,
            min(original[n][0] for n in programs) > max(original[n][0] for n in BUILTIN),
        ),
        (
            "superseded_edition has the lowest share of passed tests",
            lowest,
            set(lowest.values()) == {"superseded_edition"},
        ),
        (
            "the LlamaIndex example passes more superseded_edition tests",
            outdated,
            outdated[programs[1]][0] > outdated[programs[0]][0],
        ),
        (
            "fewer than 10% of the page-break tests flip (of those that passed before)",
            breaks,
            all(k < 0.1 * n for k, n in breaks.values()),
        ),
        (
            "at most 5% of all answers are right answers failed because of their form",
            {"both": form},
            form[0] <= 0.05 * form[1],
        ),
        (
            "at least 90% of the failure cases give the same diagnosis again",
            {"both": again},
            again[0] >= 0.9 * again[1],
        ),
    ]
    return [
        {
            "prediction": text,
            "measured": {k: v if isinstance(v, str) else list(v) for k, v in values.items()},
            "held": held,
        }
        for text, values, held in results
    ]


def summarise(rows: list[dict[str, Any]], runs: list[dict[str, Any]]) -> dict[str, Any]:
    by_system = {name: [r for r in rows if r["system"] == name] for name in ORDER}
    by_system = {name: part for name, part in by_system.items() if part}
    external = [r for r in rows if r["system"] in EXTERNAL.values()]
    check = _check(external)
    replays = {
        name: {
            key: sum(run[key] for run in runs if run["system"] == name)
            for key in ("replayed", "reproduced")
        }
        for name in EXTERNAL.values()
    }
    return {
        "systems": {name: _system(part) for name, part in by_system.items()},
        "answer_check": {
            "both": check,
            **{n: _check(by_system[n]) for n in EXTERNAL.values() if n in by_system},
        },
        "pairs": _pairs(by_system),
        "replays": replays,
        "predictions": _predictions(by_system, check, replays)
        if set(ORDER) == set(by_system)
        else [],
    }


def _percent(value: float) -> str:
    return f"{100 * value:.1f}%"


def table(head: Sequence[str], body: Iterable[Sequence[Any]]) -> list[str]:
    """The lines of a table in Markdown, and an empty one."""
    rows = [head, ["---"] * len(head), *body]
    return ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows] + [""]


def _measured(values: dict[str, Any]) -> str:
    """What a prediction was compared with: "LangChain example: 7/65; LlamaIndex example: 15/65"."""
    return "; ".join(
        f"{name}: {value if isinstance(value, str) else '/'.join(map(str, value))}"
        for name, value in values.items()
    )


def _held(prediction: dict[str, Any]) -> str:
    return "yes" if prediction["held"] else "**no**"


def tables(summary: dict[str, Any]) -> str:
    """The tables of docs/docstress/EXTERNAL_SYSTEMS.md, in Markdown."""
    systems = summary["systems"]
    names = list(systems)

    lines = ["### Right answers", ""]
    lines += table(
        ["System", "Tests", "Right answers", "95% interval, resampling facts", "Passed"],
        [
            [
                name,
                s["tests"],
                f"{s['right']['k']} ({_percent(s['right']['k'] / s['right']['n'])})",
                " to ".join(_percent(v) for v in s["right"]["ci95_facts"]),
                f"{s['passed']['k']} ({_percent(s['passed']['k'] / s['passed']['n'])})",
            ]
            for name, s in systems.items()
        ],
    )
    lines += ["### Tests passed, per kind of edit (in brackets: flips)", ""]
    families = list(systems[names[0]]["by_family"])
    lines += table(
        ["Edit", *names],
        [
            [
                f"`{family}`",
                *(
                    f"{f['passed']['k']}/{f['passed']['n']}"
                    + ("" if family == "original" else f" ({f['flipped']})")
                    for f in (systems[name]["by_family"][family] for name in names)
                ),
            ]
            for family in families
        ],
    )
    lines += ["### Where failures start", ""]
    lines += table(
        ["System", *STAGES],
        [[name, *(s["failed_stage"][x] for x in STAGES)] for name, s in systems.items()],
    )
    lines += ["### Is the retrieval check too strict?", ""]
    lines += table(
        [
            "System",
            "Right answers, statement not retrieved",
            "Failures at retrieval, right value in a passage",
        ],
        [
            [
                name,
                f"{s['right_without_retrieval']} of {s['right']['k']}",
                f"{s['retrieval_failures_with_value']} of {s['failed_stage']['retrieval']}",
            ]
            for name, s in systems.items()
        ],
    )
    lines += ["### `superseded_edition`: which figures the retrieved passages contain", ""]
    kinds = list(dict.fromkeys(k for s in systems.values() for k in s["superseded_edition"]))
    lines += table(
        ["Retrieved (tests passed / tests)", *names],
        [
            [
                kind,
                *(
                    f"{cell['passed']}/{cell['tests']}" if cell else "–"
                    for cell in (systems[name]["superseded_edition"].get(kind) for name in names)
                ),
            ]
            for kind in kinds
        ],
    )
    lines += ["### Verdict of DocStress against the second reading", ""]
    for name in [n for n in names if n in EXTERNAL.values()]:
        readings = systems[name]["readings"]
        verdicts = list(readings)
        lines += table(
            [name, *(f"`{v}`" for v in verdicts)],
            [
                [text, *(readings[v].get(key, 0) for v in verdicts)]
                for key, text in READINGS.items()
                if any(readings[v].get(key) for v in verdicts)
            ],
        )
    lines += ["### Pairs, on right answers", ""]
    lines += table(
        ["A", "B", "Only A right", "Only B right", "A minus B", "95% interval", "p", "p, Holm"],
        [
            [
                p["a"],
                p["b"],
                p["only_a"],
                p["only_b"],
                f"{100 * p['difference']:+.1f} points",
                " to ".join(f"{100 * v:+.1f}" for v in p["ci95_facts"]),
                p["p"],
                p["p_holm"],
            ]
            for p in summary["pairs"]
        ],
    )
    lines += ["### Predictions", ""]
    lines += table(
        ["", "Prediction", "Measured", "Held"],
        [
            [
                number,
                p["prediction"],
                _measured(p["measured"]),
                _held(p),
            ]
            for number, p in enumerate(summary["predictions"], start=1)
        ],
    )
    lines += ["### Failure cases run again (`docstress replay`)", ""]
    lines += table(
        ["System", "Replayed", "Same diagnosis"],
        [[name, r["replayed"], r["reproduced"]] for name, r in summary["replays"].items()],
    )
    return "\n".join(lines)


def changes(run: dict[str, Any], today: dict[str, Any]) -> str:
    """The main numbers of the page that the corrections change, in Markdown."""

    def numbers(summary: dict[str, Any]) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for name in EXTERNAL.values():
            s = summary["systems"][name]
            low, high = (_percent(v) for v in s["right"]["ci95_facts"])
            k, n = s["right"]["k"], s["right"]["n"]
            found[f"{name}: right answers"] = f"{k} of {n} ({_percent(k / n)}, {low} to {high})"
            flips = sum(f["flipped"] for f in s["by_family"].values())
            found[f"{name}: flips"] = flips
            for family, f in s["by_family"].items():
                share = f"{f['passed']['k']}/{f['passed']['n']} ({f['flipped']})"
                found[f"{name}: `{family}`, passed (flips)"] = share
            for stage, failures in s["failed_stage"].items():
                found[f"{name}: failures that start at {stage}"] = failures
        for p in summary["pairs"]:
            low, high = (f"{100 * v:+.1f}" for v in p["ci95_facts"])
            difference = f"{100 * p['difference']:+.1f} points ({low} to {high})"
            found[f"{p['a']} minus {p['b']}"] = difference
        check = summary["answer_check"]["both"]
        found["failures of both"] = check["failed"]
        form, named = check["failed_but_right"].values()
        most = check["failed_with_right_value"]
        found["of these, right by the second reading"] = f"at least {form + named}, at most {most}"
        for number, p in enumerate(summary["predictions"], start=1):
            found[f"prediction {number}"] = f"{_measured(p['measured'])}: {_held(p)}"
        return found

    then, now = numbers(run), numbers(today)
    rows = [(name, value, now[name]) for name, value in then.items() if value != now[name]]
    return "\n".join(table(["", "In the run", "Corrected"], rows))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    first = commands.add_parser("collect", help="the reports of the jobs -> answers and runs")
    first.add_argument("artifacts", type=Path)
    second = commands.add_parser("summary", help="answers and runs -> summary.json and tables")
    third = commands.add_parser(
        "corrected", help="judge the saved answers again -> summary-corrected.json"
    )
    for command in (second, third):
        command.add_argument("--check", action="store_true", help="compare with the saved numbers")
    for command in (first, second, third):
        command.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()
    folder: Path = args.results
    if args.command == "collect":
        collect(args.artifacts, folder)
        return 0
    lines = (folder / "answers.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    runs = json.loads((folder / "runs.json").read_text(encoding="utf-8"))
    summary = summarise(rows, runs)
    text, path = tables(summary), folder / "summary.json"
    if args.command == "corrected":
        today = judged_again(rows, folder / "reports")
        run, summary = summary, summarise(today, runs)
        text, path = changes(run, summary), folder / "summary-corrected.json"
    if args.check:
        same = json.loads(path.read_text(encoding="utf-8")) == json.loads(json.dumps(summary))
        print("Same results as the saved summary." if same else "The results differ.")
        return 0 if same else 1
    if args.command == "corrected":
        _write_rows(folder / "corrections.jsonl", corrections(rows, today))
    _write_json(path, summary)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
