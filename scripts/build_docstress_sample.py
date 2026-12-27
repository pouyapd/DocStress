"""Write the files the DocStress browser demo opens with, in frontend/public/:

    python scripts/build_docstress_sample.py
    python scripts/build_docstress_sample.py --suite arden_hx200   # one suite only

* ``docstress-samples/<suite>.json``: for every built-in suite, a full run on the reference
  control, the naive baseline and the frozen GroundedAI system, made by the same code as
  ``docstress run``, and next to them the recorded answers of two systems with a language model
  (the external-systems study, ``docs/docstress/EXTERNAL_SYSTEMS.md``), judged by the same code.
  The page loads the sample of a suite when that suite is first shown, so visitors see real
  results at once and can run tests themselves in the page.
* ``docstress-catalog.json``: the suites, targets and edit families (``docstress.catalog.info``),
  so the page can show them before the Python runtime has started.

All are generated and git-ignored; the runs are deterministic and the recorded ones are files of
this repository, so running this again gives the same reports.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]

from external_systems import rejudged  # noqa: E402

from docstress.catalog import info  # noqa: E402
from docstress.edits import generate_variants  # noqa: E402
from docstress.model import BUILTIN_SUITES, builtin_suite  # noqa: E402
from docstress.report import build_report, compare_targets, format_summary  # noqa: E402
from docstress.runner import TargetSpec, run_suite  # noqa: E402

PUBLIC = ROOT / "frontend" / "public"
SAMPLES = PUBLIC / "docstress-samples"
CATALOG = PUBLIC / "docstress-catalog.json"
TARGETS = ("reference", "naive", "grounded")
# A model of 4.9 GB runs neither in the page nor while the page is built, so the systems that use
# one answered these tests once, in the external-systems study.
RECORDED = ROOT / "evaluation" / "external-systems" / "results" / "reports"
RECORDED_ON = "2026-12-26"
RECORDED_SYSTEMS = {
    "langchain": "LangChain's documented question answering over PDFs, with Llama 3.1 (8B).",
    "llamaindex": "LlamaIndex's starter tutorial with local models, with Llama 3.1 (8B).",
}


def add_recorded(report: dict[str, Any], folder: Path = RECORDED) -> None:
    """Put the recorded answers for a suite next to the systems that ran just now."""
    for system, detail in RECORDED_SYSTEMS.items():
        path = folder / f"{system}-{report['suite']['id']}.json.gz"
        recorded = json.loads(gzip.decompress(path.read_bytes()))
        for part in ("suite_source", "documents"):  # the same tests on byte-identical PDFs
            if recorded[part] != report[part]:
                raise SystemExit(f"{path.name} was recorded on another version of the {part}")
        recorded = rejudged(recorded)
        for target in recorded["targets"].values():
            target["describe"] |= {"detail": detail, "recorded": RECORDED_ON}
        report["targets"] |= recorded["targets"]
        report["pages"] |= recorded["pages"]
        report["results"] += recorded["results"]  # last, so the failures before keep their numbers
    passed: dict[str, dict[tuple[str, str], bool]] = {name: {} for name in report["targets"]}
    for r in report["results"]:
        passed[r["target"]][(r["variant"], r["question"])] = r["passed"]
    report["comparisons"] = compare_targets(passed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--suite", action="append", help="only these suites (repeatable)")
    parser.add_argument("--out", type=Path, default=SAMPLES, help="folder for the sample reports")
    parser.add_argument(
        "--recorded", type=Path, default=RECORDED, help="folder of the recorded reports"
    )
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    names = args.suite or [path.stem for path in sorted(BUILTIN_SUITES.glob("*.json"))]
    args.out.mkdir(parents=True, exist_ok=True)
    total = 0
    for name in names:
        suite = builtin_suite(name)
        run = run_suite(suite, [TargetSpec(t) for t in TARGETS], generate_variants(suite))
        report = build_report(run)
        add_recorded(report, args.recorded)
        text = json.dumps(report, separators=(",", ":"), ensure_ascii=False) + "\n"
        (args.out / f"{suite.id}.json").write_text(text, encoding="utf-8", newline="\n")
        size = len(text.encode())
        total += size
        if not args.quiet:
            print(format_summary(report))
        print(f"Wrote {suite.id}.json ({size / 1e6:.1f} MB)")
    catalog = json.dumps(info(), separators=(",", ":"), ensure_ascii=False) + "\n"
    CATALOG.write_text(catalog, encoding="utf-8", newline="\n")
    legacy = PUBLIC / "sample-report.json"  # the single sample of earlier versions
    legacy.unlink(missing_ok=True)
    print(f"{len(names)} samples, {total / 1e6:.1f} MB in {args.out}; catalog {CATALOG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
