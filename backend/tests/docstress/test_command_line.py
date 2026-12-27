"""The command line with wrong input, and what an installation of DocStress alone contains."""

from __future__ import annotations

import ast
import json
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

from docstress import __version__, cli
from docstress.case import save_case
from docstress.edits import ORIGINAL
from docstress.model import builtin_suite
from docstress.runner import TargetSpec, run_suite
from docstress.targets import TargetError
from tests.conftest import REPO_ROOT


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Files that are not what a command expects."""
    folder: Path = tmp_path_factory.mktemp("files")
    (folder / "text.json").write_text("not JSON")
    (folder / "list.json").write_text("[]")
    (folder / "other.json").write_text('{"format": "something/1"}')
    (folder / "half.json").write_text('{"format": "docstress-case/1", "suite": {}}')
    (folder / "suite.json").write_text('{"id": "mine", "title": "Mine"}')
    return folder


@pytest.mark.parametrize(
    ("command", "message"),
    [
        ("run --target naive --suite nothing", "No built-in suite 'nothing': use arden_hx200, "),
        ("validate --suite nothing", "No built-in suite 'nothing': use arden_hx200, "),
        ("run --target naive --suite {}/none.json", "none.json is not a readable suite: "),
        ("run --target naive --suite {}/text.json", "text.json is not a readable suite: "),
        ("run --target naive --suite {}/list.json", "list.json is not a readable suite: "),
        (
            "run --target naive --suite {}/suite.json",
            "suite.json is not a suite: it has no 'facts'",
        ),
        (
            "run --target naive --fact nothing",
            "arden_hx200 has no fact 'nothing': use max_ambient, ",
        ),
        ("run --target naive --out {}/text.json", "Cannot write to "),
        ("replay {}/none.json", "none.json is not a readable case: "),
        ("replay {}", " is not a readable case: "),
        ("replay {}/text.json", "text.json is not a readable case: "),
        ("replay {}/list.json", "it is not in the format docstress-case/1"),
        ("replay {}/other.json", "it is not in the format docstress-case/1"),
        ("replay {}/half.json", "it has no variant, question, documents, target, diagnosis"),
        ("shrink {}/other.json", "it is not in the format docstress-case/1"),
    ],
)
def test_wrong_input_gets_one_sentence_and_no_run(
    files: Path, monkeypatch: pytest.MonkeyPatch, command: str, message: str
) -> None:
    def ran(*_: Any, **__: Any) -> None:
        raise AssertionError("the run started")

    monkeypatch.setattr(cli, "run_suite", ran)  # a run can take hours: check everything before it
    with pytest.raises(SystemExit) as stopped:
        cli.main([part.format(files) for part in command.split()])
    assert message in str(stopped.value)
    assert "\n" not in str(stopped.value)


@pytest.mark.parametrize("command", ["ui", "serve"])
def test_a_port_that_does_not_exist(command: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main([command, "--port", "99999"])
    assert "a port is a number from 0 to 65535" in capsys.readouterr().err


def test_a_port_in_use() -> None:
    from docstress.serve import make_server

    with make_server("naive", port=0) as first:
        port = str(first.server_address[1])
        with pytest.raises(SystemExit, match=f"Cannot use port {port}: "):
            cli.main(["serve", "--port", port])


def test_a_case_that_no_longer_fails_cannot_be_shrunk(tmp_path: Path) -> None:
    out = tmp_path / "run"
    cli.main(["run", "--target", "naive", "--fact", "clearance", "--out", str(out), "--quiet"])
    case = json.loads(next((out / "cases").glob("*.json")).read_text("utf-8"))
    case["target"]["spec"] = {"name": "reference"}  # as if the system had been repaired
    with pytest.raises(SystemExit, match="The case no longer fails the same way"):
        cli.main(["shrink", str(save_case(case, tmp_path / "repaired.json"))])


# --- DocStress without GroundedAI ------------------------------------------------------------


def test_the_version_of_the_command_is_the_version_of_the_package(
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = tomllib.loads((REPO_ROOT / "backend/pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["version"] == __version__
    with pytest.raises(SystemExit) as stop:
        cli.main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out == f"docstress {__version__}\n"


def test_the_engine_imports_only_the_packages_it_declares() -> None:
    package = REPO_ROOT / "backend"
    project = tomllib.loads((package / "pyproject.toml").read_text("utf-8"))["project"]
    declared = {re.split(r"[<>=]", line)[0] for line in project["dependencies"]}
    imported = set()
    for path in (package / "docstress").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
            elif isinstance(node, ast.Import):
                imported |= {name.name.split(".")[0] for name in node.names}
    # Starlette comes with FastAPI. GroundedAI needs the extra; its target says so (below).
    ours = {"docstress", "groundedai", "starlette", *sys.stdlib_module_names}
    assert imported - ours == declared


def test_groundedai_without_its_packages_says_what_to_install(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "groundedai.services.container", None)  # cannot be imported
    with pytest.raises(TargetError, match="install DocStress with the extra 'grounded'"):
        run_suite(builtin_suite("arden_hx200"), [TargetSpec("grounded")], [ORIGINAL])
