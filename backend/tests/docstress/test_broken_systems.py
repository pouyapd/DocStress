"""Systems over HTTP that break, answer in another shape, or have names of their own."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from docstress.app import create_app
from docstress.case import make_case, replay
from docstress.cli import main
from docstress.edits import generate_variants
from docstress.model import builtin_suite
from docstress.report import build_report, format_summary
from docstress.runner import RunResult, TargetSpec, run_suite
from docstress.targets import TargetError, target_factory

SUITE = builtin_suite("arden_hx200")
WEIGHT = [v for v in generate_variants(SUITE) if v.id == "value_change/weight"]
NOTHING_THERE = "http://127.0.0.1:9"

# What a system answers to one call: (HTTP status, body). Bytes are sent as they are.
Reply = tuple[int, Any]
Behaviour = Callable[[str, int], Reply]  # (path, how many times this path was called) -> reply
RIGHT: Reply = (200, {"answer": "The unit weighs 86 kg."})


@pytest.fixture
def system() -> Iterator[Callable[[Behaviour], str]]:
    """Start systems whose replies the test chooses; returns their URLs."""
    servers: list[ThreadingHTTPServer] = []

    def start(behaviour: Behaviour) -> str:
        calls: dict[str, int] = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass

            def _reply(self) -> None:
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                calls[self.path] = calls.get(self.path, 0) + 1
                code, body = behaviour(self.path, calls[self.path])
                raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                self._reply()

            def do_POST(self) -> None:
                self._reply()

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_address[1]}"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def answers(ask: Reply, extracted: Reply = (404, None)) -> Behaviour:
    replies = {"/ask": ask, "/extracted": extracted}
    return lambda path, _: replies.get(path, (200, None))


def weigh(url: str, **options: Any) -> RunResult:
    """One question on the original documents, then on the documents with another weight."""
    return run_suite(SUITE, [TargetSpec("http", {"url": url, **options})], WEIGHT, facts={"weight"})


def test_an_error_after_a_good_start_is_a_failed_test_with_its_reason(system: Any) -> None:
    def breaks(path: str, call: int) -> Reply:
        if path != "/ask":
            return (200, None)
        return RIGHT if call == 1 else (500, None)

    url = system(breaks)
    run = weigh(url)
    original, edited = run.results
    assert original.diagnosis.answer.verdict == "correct"
    assert edited.diagnosis.answer.verdict == "error"
    assert edited.diagnosis.failed_stage == "answer"
    assert edited.flipped
    assert edited.observation.error == "POST /ask answered with HTTP 500"
    (answer,) = [s for s in edited.diagnosis.stages if s.stage == "answer"]
    assert answer.reason == "the target broke: POST /ask answered with HTTP 500"
    summary = format_summary(build_report(run))
    assert "http: 1 failure in 2 tests" in summary
    assert "1 test got an error instead of an answer" in summary
    # The case keeps the error; the system still breaks, so the failure replays.
    documents = run.documents[WEIGHT[0].id]
    case = make_case(SUITE, TargetSpec("http", {"url": url}), {}, edited, documents)
    assert case["observation"]["error"] == edited.observation.error
    assert replay(json.loads(json.dumps(case))).reproduced


def test_a_replay_says_that_the_system_is_not_running(system: Any) -> None:
    run = weigh(system(answers(RIGHT)))  # it always says 86 kg, also after the edit
    edited = run.results[1]
    assert edited.diagnosis.answer.verdict == "stale"
    stopped = TargetSpec("http", {"url": NOTHING_THERE})
    case = make_case(SUITE, stopped, {}, edited, run.documents[WEIGHT[0].id])
    result = replay(json.loads(json.dumps(case)))
    assert not result.reproduced
    (reason,) = result.differences  # and not a list of stages that nobody could see
    assert reason.startswith("the system broke: POST /reset failed")


def test_documents_the_system_cannot_read_fail_every_test_of_the_variant(system: Any) -> None:
    def refuses(path: str, call: int) -> Reply:
        if path == "/documents" and call > len(SUITE.documents):
            return (413, None)
        return RIGHT if path == "/ask" else (200, None)

    original, edited = weigh(system(refuses)).results
    assert original.diagnosis.passed
    assert edited.observation.error == "POST /documents answered with HTTP 413"


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ((503, None), "POST /ask answered with HTTP 503"),
        ((404, None), "POST /ask answered with HTTP 404"),
        ((200, b"<html>busy</html>"), "POST /ask did not return JSON"),
        ((200, b"\xff\xfe"), "POST /ask did not return JSON"),
        ((200, ["86 kg"]), "POST /ask did not return a JSON object"),
        ((200, b""), "POST /ask did not return a JSON object"),
        ((200, {"answer": "86 kg", "citations": [{"page": 1}]}), "in another shape"),
        ((200, {"answer": "86 kg", "passages": ["86 kg"]}), "in another shape"),
    ],
)
def test_a_system_that_never_answers_stops_the_run(system: Any, reply: Reply, message: str) -> None:
    with pytest.raises(TargetError, match=message):
        weigh(system(answers(reply)))


def test_a_system_that_is_not_running_or_too_slow_stops_the_run(system: Any) -> None:
    # Linux refuses the connection at once, Windows after two seconds.
    with pytest.raises(TargetError, match=r"^http: POST /reset (failed: |gave no answer within)"):
        weigh(NOTHING_THERE, timeout=1)

    def slow(path: str, _: int) -> Reply:
        if path == "/ask":
            time.sleep(0.6)
            return RIGHT
        return (200, None)

    with pytest.raises(TargetError, match=r"POST /ask gave no answer within 0\.2 s"):
        weigh(system(slow), timeout=0.2)


def test_optional_parts_of_a_response_may_be_missing(system: Any) -> None:
    body = {
        "answer": "It weighs **86** kg.",
        "passages": [{"filename": "a.pdf", "text": "Net weight"}],
        "citations": [{"filename": "a.pdf"}, {"filename": "b.pdf", "page": "3"}],
        "detail": None,
    }
    with target_factory("http", url=system(answers((200, body))))() as target:
        observation = target.ask("What does it weigh?")
        assert target.extracted_pages() is None
    assert observation.passages is not None
    assert observation.passages[0].pages == ()
    assert observation.citations is not None
    assert [c.page for c in observation.citations] == [None, 3]
    assert "error" not in observation.to_dict()


@pytest.mark.parametrize("pages", [["one"], {"a.pdf": "one"}])
def test_page_text_in_another_shape_is_refused(system: Any, pages: Any) -> None:
    url = system(answers(RIGHT, (200, pages)))
    with (
        target_factory("http", url=url)() as target,
        pytest.raises(TargetError, match="GET /extracted did not return"),
    ):
        target.extracted_pages()


def test_the_local_page_reports_a_system_that_is_down_in_plain_words() -> None:
    client = TestClient(create_app(), base_url="http://127.0.0.1:8770")
    body = {"targets": ["http"], "http_url": NOTHING_THERE, "facts": ["weight"]}
    run_id = client.post("/api/runs", json=body).json()["id"]
    for _ in range(400):
        status = client.get(f"/api/runs/{run_id}").json()
        if status["status"] != "running":
            break
        time.sleep(0.05)
    assert status["status"] == "failed"
    assert status["error"].startswith("http: POST /reset failed")
    assert "TargetError" not in status["error"]


@pytest.mark.parametrize("label", ["", " x", "a::b", "a/b", "x" * 41, "naive", "http", "planted-x"])
def test_names_that_would_confuse_the_results_are_refused(label: str) -> None:
    with pytest.raises(ValueError, match="name"):
        TargetSpec("http", {"url": NOTHING_THERE}, label)


def test_two_systems_are_compared_under_their_names(
    system: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    right = system(answers(RIGHT))
    wrong = system(answers((200, {"answer": "It weighs 90 kg."})))
    out = tmp_path / "run"
    systems = ["--system", f"Pipeline A={right}", "--system", f"pipeline-b={wrong}"]
    scope = ["--family", "value_change", "--fact", "weight", "--timeout", "5"]
    assert main(["run", *systems, *scope, "--out", str(out), "--quiet"]) == 0
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert list(report["targets"]) == ["Pipeline A", "pipeline-b"]
    spec = report["targets"]["Pipeline A"]["spec"]
    assert spec == {
        "name": "http",
        "options": {"url": right, "timeout": 5.0},
        "label": "Pipeline A",
    }
    assert TargetSpec.from_dict(spec).id == "Pipeline A"
    assert "Pipeline A vs pipeline-b: 2 paired tests," in capsys.readouterr().out
    cases = sorted((out / "cases").glob("*.json"))
    assert cases
    assert main(["replay", *map(str, cases)]) == 0


def test_two_targets_with_one_name_are_refused() -> None:
    with pytest.raises(ValueError, match="different names"):
        run_suite(SUITE, [TargetSpec("naive"), TargetSpec("naive")], [])


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ([], "Name at least one system"),
        (["--target", "http"], "--url is required"),
        (["--system", "http://127.0.0.1:1"], "needs NAME=URL"),
        (["--system", "a b=ftp://127.0.0.1"], "http"),
        (["--system", "naive=http://127.0.0.1:1"], "built-in target"),
        (["--target", "naive", "--target", "naive"], "different names"),
        (["--system", f"mine={NOTHING_THERE}", "--timeout", "1"], "mine: POST /reset "),
    ],
)
def test_the_command_line_explains_what_is_wrong(
    arguments: list[str], message: str, tmp_path: Path
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["run", *arguments, "--fact", "weight", "--out", str(tmp_path / "x"), "--quiet"])
    assert message in str(stopped.value.code)
    assert not (tmp_path / "x").exists()
