"""The four HTTP calls DocStress makes, for a system written in Python.

Standard library only, so it runs in the environment of the system under test; DocStress runs in
its own. Wrap the system in an object with three methods and serve it:

    class MySystem:
        def load(self, folder): ...    # index every PDF in this folder, from scratch
        def ask(self, question): ...   # -> {"answer": "...", "passages": [...]}
        def extracted(self): ...       # -> {file name: [text of page 1, ...]}, or None

    serve(MySystem(), port=8001)

``ask`` returns the body of ``POST /ask``: ``answer``, and optionally ``abstained``, ``passages``
(``[{"filename", "pages", "text"}]``) and ``citations`` (``[{"filename", "page"}]``). DocStress
reports what is left out as unobservable.
"""

from __future__ import annotations

import base64
import json
import sys
import tempfile
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Protocol


class System(Protocol):
    def load(self, folder: Path) -> None: ...
    def ask(self, question: str) -> dict[str, Any]: ...
    def extracted(self) -> dict[str, list[str]] | None: ...


def make_server(system: System, port: int) -> HTTPServer:
    # The same folder in every run: a framework may show the model where a file is.
    folder = Path(tempfile.gettempdir()) / f"docstress-{port}"
    folder.mkdir(exist_ok=True)
    loaded = False

    def ready() -> System:
        nonlocal loaded
        if not loaded:
            system.load(folder)
            loaded = True
        return system

    def reset(_: dict[str, Any]) -> None:
        nonlocal loaded
        loaded = False
        for pdf in folder.glob("*.pdf"):
            pdf.unlink()

    def add(body: dict[str, Any]) -> None:
        nonlocal loaded
        loaded = False
        (folder / Path(body["filename"]).name).write_bytes(base64.b64decode(body["pdf_base64"]))

    calls = {
        ("POST", "/reset"): reset,
        ("POST", "/documents"): add,
        ("POST", "/ask"): lambda body: ready().ask(body["question"]),
        ("GET", "/extracted"): lambda _: ready().extracted(),
    }

    class Handler(BaseHTTPRequestHandler):
        def answer(self) -> None:
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            call = calls.get((self.command, self.path))
            result, status = None, 404
            if call:
                try:
                    result = call(json.loads(raw or b"{}"))
                    status = 404 if self.command == "GET" and result is None else 200
                except Exception:  # DocStress records HTTP 500; the reason is in this log
                    traceback.print_exc()
                    status = 500
            body = json.dumps(result).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = answer  # noqa: N815 - the names http.server looks for

        def log_message(self, format: str, *args: Any) -> None:
            pass

    return HTTPServer(("127.0.0.1", port), Handler)


def serve(system: System, port: int) -> None:
    print(f"Listening on http://127.0.0.1:{port}", file=sys.stderr, flush=True)
    make_server(system, port).serve_forever()
