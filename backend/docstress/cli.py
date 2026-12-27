"""Command line: run, compare, replay, shrink, validate, serve, ui, suites."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from docstress import __version__
from docstress.case import load_case, make_case, replay, save_case
from docstress.compare import compare, format_comparison
from docstress.edits import FAMILIES, generate_variants
from docstress.model import BUILTIN_SUITES, Suite, builtin_suite, load_suite
from docstress.report import REPORT_FORMAT, build_report, format_summary
from docstress.runner import TargetSpec, run_suite
from docstress.targets import TARGETS, TargetError
from docstress.targets.http import check_url
from docstress.wording import count


def _suite(name: str) -> Suite:
    """A built-in suite by its name, or a suite file."""
    builtin = sorted(path.stem for path in BUILTIN_SUITES.glob("*.json"))
    if name in builtin:
        return builtin_suite(name)
    if not name.endswith(".json"):
        raise SystemExit(f"No built-in suite {name!r}: use {', '.join(builtin)} or a .json file")
    try:
        return load_suite(name)
    except KeyError as error:
        raise SystemExit(f"{name} is not a suite: it has no {error}") from error
    except (OSError, TypeError, ValueError) as error:
        raise SystemExit(f"{name} is not a readable suite: {error}") from error


def _case(name: str) -> dict[str, Any]:
    try:
        return load_case(name)
    except (OSError, ValueError) as error:
        raise SystemExit(f"{name} is not a readable case: {error}") from error


def _port(text: str) -> int:
    if not text.isdigit() or int(text) > 65535:
        raise argparse.ArgumentTypeError("a port is a number from 0 to 65535")
    return int(text)


def _case_filename(key: str) -> str:
    return key.replace("::", "__").replace("/", "_") + ".json"


def _specs(args: argparse.Namespace) -> list[TargetSpec]:
    """The systems of a run: ``--target NAME`` and ``--system NAME=URL``, in that order."""
    wait = {} if args.timeout is None else {"timeout": args.timeout}
    specs = []
    for name in args.target or ():
        if name == "http" and not args.url:
            raise SystemExit("--url is required for the http target")
        specs.append(TargetSpec(name, {"url": args.url, **wait} if name == "http" else {}))
    for entry in args.system or ():
        label, separator, url = entry.partition("=")
        if not separator:
            raise SystemExit(f"--system needs NAME=URL, not {entry!r}")
        try:
            specs.append(TargetSpec("http", {"url": check_url(url), **wait}, label.strip()))
        except ValueError as error:
            raise SystemExit(f"--system {entry}: {error}") from error
    if not specs:
        raise SystemExit("Name at least one system: --target NAME or --system NAME=URL")
    return specs


def _run(args: argparse.Namespace) -> int:
    suite = _suite(args.suite)
    unknown = [fact for fact in args.fact or () if fact not in suite.facts]
    if unknown:
        raise SystemExit(f"{suite.id} has no fact {unknown[0]!r}: use {', '.join(suite.facts)}")
    families = tuple(args.family) if args.family else FAMILIES
    variants = generate_variants(suite, families=families)
    if args.fact:
        variants = [v for v in variants if v.fact in set(args.fact)]
    specs = _specs(args)
    out = Path(args.out)
    created = not out.exists()
    try:  # before the run: with a language model its answers can take hours
        out.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise SystemExit(f"Cannot write to {out}: {error.strerror}") from error
    progress = None if args.quiet else (lambda m: print(m, file=sys.stderr))
    try:
        run = run_suite(suite, specs, variants, progress=progress, facts=args.fact or None)
    except (TargetError, ValueError) as error:
        if created:
            out.rmdir()
        raise SystemExit(f"The run stopped: {error}") from error
    report = build_report(run)
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    saved = 0
    for result in run.results:
        if result.diagnosis.passed:
            continue
        spec = next(s for s in specs if s.id == result.target)
        case = make_case(
            suite,
            spec,
            run.targets[spec.id]["describe"],
            result,
            run.documents[result.variant.id],
        )
        save_case(case, out / "cases" / _case_filename(result.key))
        saved += 1
    print(format_summary(report))
    print(f"\nReport: {out / 'report.json'}; {count(saved, 'failure case')} in {out / 'cases'}")
    if args.fail_under is None:
        return 0
    low = {
        name: 100 * target["overall"]["pass"]["rate"]
        for name, target in report["targets"].items()
        if 100 * target["overall"]["pass"]["rate"] < args.fail_under
    }
    for name, passed in low.items():
        print(f"{name} passed {passed:.1f}% of its tests, less than {args.fail_under:g}%")
    return 1 if low else 0


def _report(name: str) -> dict[str, Any]:
    """A saved report, by its file or by the folder of the run."""
    path = Path(name)
    path = path / "report.json" if path.is_dir() else path
    try:
        report: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"{path} is not a readable report: {error}") from error
    if not isinstance(report, dict) or report.get("format") != REPORT_FORMAT:
        raise SystemExit(f"{path} is not a DocStress report")
    return report


def _compare(args: argparse.Namespace) -> int:
    old, new = _report(args.old), _report(args.new)
    try:
        comparisons = compare(old, new)
    except ValueError as error:
        raise SystemExit(f"Nothing to compare: {error}") from error
    print("\n\n".join(format_comparison(c) for c in comparisons))
    return 1 if any(len(c.broken) > args.max_new_failures for c in comparisons) else 0


def _replay(args: argparse.Namespace) -> int:
    failed = 0
    for path, case in [(path, _case(path)) for path in args.case]:
        result = replay(case)
        state = "REPRODUCED" if result.reproduced else "NOT REPRODUCED"
        print(f"{state}  {path}")
        for difference in result.differences:
            print(f"  - {difference}")
        failed += not result.reproduced
    return 1 if failed else 0


def _shrink(args: argparse.Namespace) -> int:
    from docstress.shrink import shrink

    try:
        result = shrink(_case(args.case), max_attempts=args.max_attempts)
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
    out = Path(args.out) if args.out else Path(args.case).with_suffix(".min.json")
    save_case(result.case, out)
    print(
        f"{result.documents_before} -> {count(result.documents_after, 'document')}, "
        f"{result.blocks_before} -> {count(result.blocks_after, 'block')} "
        f"({count(result.attempts, 'attempt')}). Saved {out}"
    )
    if not result.minimal:
        print("Stopped at the limit; a higher --max-attempts may find a smaller case.")
    return 0


def _validate(args: argparse.Namespace) -> int:
    from docstress.validate import format_checks, validate

    checks = validate(_suite(args.suite))
    print(format_checks(checks))
    # A suite of your own may have no test in which one of the bugs can show. That is no failure.
    return 1 if any(c.problems for c in checks) or not any(c.ok for c in checks) else 0


def _serve(args: argparse.Namespace) -> int:
    from docstress.serve import make_server

    try:
        server = make_server(args.target, port=args.port)
    except OSError as error:
        raise SystemExit(f"Cannot use port {args.port}: {error.strerror}") from error
    print(f"Serving {args.target} on http://127.0.0.1:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def _ui(args: argparse.Namespace) -> int:
    import uvicorn

    from docstress.app import create_app

    static = Path(args.static) if args.static else None
    if static is None:
        built = Path(__file__).resolve().parents[2] / "frontend" / "dist-docstress"
        static = built if (built / "docstress.html").exists() else None
    if static is None:
        print("The UI is not built (npm run build:docstress); serving the API only.")
    print(f"DocStress on http://127.0.0.1:{args.port}")
    uvicorn.run(create_app(static), host="127.0.0.1", port=args.port, log_level="warning")
    return 0


def _suites(_: argparse.Namespace) -> int:
    for path in sorted(BUILTIN_SUITES.glob("*.json")):
        suite = load_suite(path)
        print(
            f"{suite.id:<20} {count(len(suite.documents), 'document')}, "
            f"{count(len(suite.questions), 'question')}  {suite.title}"
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="docstress",
        description="Metamorphic stress tests for document question answering systems.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run a suite against one or more targets")
    run.add_argument("--suite", default="arden_hx200", help="built-in suite name or a .json file")
    run.add_argument(
        "--target",
        action="append",
        choices=sorted(TARGETS),
        help="built-in target, or http with --url (repeat for several)",
    )
    run.add_argument("--url", help="base URL for the http target (a test instance)")
    run.add_argument(
        "--system",
        action="append",
        metavar="NAME=URL",
        help="your system over HTTP under a name of your choice (repeat to compare several)",
    )
    run.add_argument("--timeout", type=float, help="seconds to wait for each HTTP call (60)")
    run.add_argument("--family", action="append", choices=FAMILIES, help="edit families to run")
    run.add_argument("--fact", action="append", help="only edits of this fact (repeatable)")
    run.add_argument("--out", default="docstress-run", help="output folder")
    run.add_argument("--quiet", action="store_true")
    run.add_argument(
        "--fail-under",
        type=float,
        metavar="PERCENT",
        help="exit with status 1 if a system passes less than this share of its tests",
    )
    run.set_defaults(handler=_run)

    versions = commands.add_parser(
        "compare", help="what a new version of a system breaks: two reports of one suite"
    )
    versions.add_argument("old", help="report.json, or the output folder, of the earlier run")
    versions.add_argument("new", help="the same for the later run")
    versions.add_argument(
        "--max-new-failures",
        type=int,
        default=0,
        metavar="N",
        help="exit with status 1 if a system has more new failures than this (0)",
    )
    versions.set_defaults(handler=_compare)

    again = commands.add_parser("replay", help="run saved failure cases again")
    again.add_argument("case", nargs="+", help="case JSON files")
    again.set_defaults(handler=_replay)

    small = commands.add_parser("shrink", help="reduce a failure case to a minimal one")
    small.add_argument("case", help="case JSON file")
    small.add_argument("--out", help="output file (default: CASE.min.json)")
    small.add_argument(
        "--max-attempts",
        type=int,
        default=300,
        help="stop after asking the target this often (default: 300)",
    )
    small.set_defaults(handler=_shrink)

    check = commands.add_parser("validate", help="check DocStress against planted bugs")
    check.add_argument("--suite", default="arden_hx200")
    check.set_defaults(handler=_validate)

    serve = commands.add_parser("serve", help="expose a built-in target over HTTP (localhost)")
    serve.add_argument("--target", default="naive", choices=["naive", "grounded"])
    serve.add_argument("--port", type=_port, default=8765)
    serve.set_defaults(handler=_serve)

    ui = commands.add_parser("ui", help="open the report explorer and runner (localhost)")
    ui.add_argument("--port", type=_port, default=8770)
    ui.add_argument("--static", help="folder of the built UI (default: frontend/dist-docstress)")
    ui.set_defaults(handler=_ui)

    listing = commands.add_parser("suites", help="list the built-in suites")
    listing.set_defaults(handler=_suites)

    args = parser.parse_args(argv)
    code: int = args.handler(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
