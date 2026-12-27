"""The results in the README are the saved results.

Other tests tie the results pages to the runs. The README repeats the main figures by hand, so
without these tests a correction could change a page and leave the README behind.
"""

from __future__ import annotations

import json
import re
from typing import Any

from tests.conftest import REPO_ROOT

README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
TEXT = " ".join(README.split())
STUDY = "evaluation/external-systems/results"


def saved(path: str) -> Any:
    return json.loads((REPO_ROOT / path).read_text(encoding="utf-8"))


def table(header: str) -> list[list[str]]:
    """The rows of the table with this header, without the cell that names the row."""
    _, found, after = README.partition(f"{header}\n")
    assert found, f"no table {header}"
    rows = after.split("\n\n")[0].splitlines()[1:]
    return [row.strip("| ").split(" | ")[1:] for row in rows]


def rows_of(*columns: list[str]) -> list[list[str]]:
    return [list(cells) for cells in zip(*columns, strict=True)]


def share(k: int, n: int) -> str:
    return f"{k} / {n} ({k / n:.1%})"


def test_two_systems_with_a_language_model() -> None:
    langchain, llamaindex = "LangChain example", "LlamaIndex example"
    run = saved(f"{STUDY}/summary.json")
    corrected = saved(f"{STUDY}/summary-corrected.json")

    def column(summary: dict[str, Any], name: str) -> list[str]:
        system = summary["systems"][name]
        edited = [kind for family, kind in system["by_family"].items() if family != "original"]
        flips = [sum(kind[key] for kind in edited) for key in ("flipped", "eligible")]
        original, _, outdated, breaks, *_ = (p["measured"] for p in summary["predictions"])
        return [
            "{} / {}".format(*original[name]),
            share(system["right"]["k"], system["tests"]),
            share(*flips),
            "{} / {}".format(*outdated[name]),
            "{} / {}".format(*breaks[name]),
        ]

    assert table(f"| | {langchain} | {llamaindex} | {llamaindex}, corrected |") == rows_of(
        column(run, langchain), column(run, llamaindex), column(corrected, llamaindex)
    )
    assert "for the LangChain example the numbers stay the same" in TEXT
    assert column(run, langchain) == column(corrected, langchain)
    right = [summary["systems"][llamaindex]["right"]["k"] for summary in (run, corrected)]
    assert f"It failed {right[1] - right[0]} right answers of the {llamaindex}" in TEXT
    same, replayed = run["predictions"][5]["measured"]["both"]
    assert f"{same} of the {replayed} failures came back" in TEXT

    # The figures it made up after a page break.
    answers = (REPO_ROOT / STUDY / "answers.jsonl").read_text(encoding="utf-8").splitlines()
    broken = [
        (r["expected"], r["answer"])
        for r in map(json.loads, answers)
        if r["system"] == llamaindex and r["flipped"] and "/page_split" in r["variant"]
    ]
    examples = re.findall(r"(\d+ \w+) for (\d+ \w+)", TEXT.split("a made-up one: ")[1][:60])
    assert len(examples) == 3
    for stated, expected in examples:
        assert any(e == expected and stated in answer for e, answer in broken), stated
    page = (REPO_ROOT / "docs/docstress/EXTERNAL_SYSTEMS.md").read_text(encoding="utf-8")
    (made_up,) = re.findall(r"In (\d+) of its \d+ flips by page breaks", " ".join(page.split()))
    assert f"In {made_up} tests its figure was in none of the passages" in TEXT


def test_two_systems_without_one() -> None:
    benchmark = saved("docs/docstress/benchmark.json")
    pooled = benchmark["pooled"]

    def column(target: str) -> list[str]:
        numbers = pooled[target]
        suites = [suite["targets"][target]["by_family"] for suite in benchmark["suites"]]
        outdated = [families["superseded_edition"]["pass"] for families in suites]
        return [
            share(numbers["pass"]["k"], numbers["pass"]["n"]),
            share(numbers["flip"]["k"], numbers["flip"]["n"]),
            f"{sum(p['k'] for p in outdated)} / {sum(p['n'] for p in outdated)}",
            ", ".join(f"{stage} {n}" for stage, n in numbers["failed_stage"].items() if n),
        ]

    assert table("| | baseline | GroundedAI |") == rows_of(column("naive"), column("grounded"))
    reference = pooled["reference"]["pass"]
    assert f"the reference control passes {reference['k']} of {reference['n']}," in TEXT
    naive, grounded = (pooled[target]["failed_stage"] for target in ("naive", "grounded"))
    assert (
        f"(GroundedAI {grounded['answer']} of its {sum(grounded.values())} failures, the baseline "
        f"{naive['answer']} of {sum(naive.values())}). The baseline also fails at retrieval "
        f"({naive['retrieval']}) and citation ({naive['citation']})." in TEXT
    )
    low, high = (100 * bound for bound in pooled["fact_clustered"]["difference_ci95"])
    assert f"p = {pooled['comparison']['mcnemar_p']:.2f}, and the fact-level bootstrap" in TEXT
    assert f"interval for the difference ({low:+.1f} to {high:+.1f} points) contains zero" in TEXT


def test_accuracy_of_docstress() -> None:
    heldout = saved("evaluation/docstress-diagnostics/results/heldout.json")
    counts, measures = heldout["counts"], heldout["measures"]
    clean = heldout["system_level"]["clean_system_suite_pairs"] // len(heldout["suites"])
    assert f"{len(heldout['by_system']) - clean} systems with injected defects" in TEXT
    assert f"and {clean} clean systems" in TEXT
    assert (measures["precision"], measures["recall"], counts["clean_fp"]) == (1.0, 1.0, 0)
    assert (
        f"DocStress found all {counts['tp']:,} defective outputs and raised no false alarm on "
        f"{counts['clean_tests']:,} tests of clean systems (precision and recall 1.000), and named "
        f"the right stage for {counts['attr_ok']:,} of {counts['attr_n']:,}." in TEXT
    )
    assert f"the held-out split has only {heldout['facts']} facts" in TEXT
