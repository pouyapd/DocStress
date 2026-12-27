# Release notes

## DocStress 0.2.0 (27 December 2026)

DocStress tests document question answering (RAG) systems with controlled edits to their documents,
and traces every wrong answer to the stage where it starts.
[Try it in your browser](https://pouyapd.github.io/DocStress/).

### Tested on two systems with a language model

Two question answering programs from tutorials of LangChain and LlamaIndex, both with Llama 3.1 (8B),
answered all six suites. The protocol and six predictions were public before the run.

* On the documents as written, both answered 56 of 57 questions right.
* After DocStress's edits, 53 and 50 tests failed whose question had been answered right before,
  most of them next to an outdated edition or a page break.
* The run also showed errors of DocStress. One is corrected in this version: with it, 41 instead of
  50 tests of the LlamaIndex example fail in this way.

[Results, every answer and the corrections](EXTERNAL_SYSTEMS.md). The demo shows the recorded answers
of both programs next to the built-in systems.

### New

* `docstress run --system NAME=URL` tests your own system under its name, several in one run.
* `docstress compare OLD NEW` lists what a new version of a system breaks and fixes, and
  `docstress run --fail-under PERCENT` sets a lowest pass rate. Both set the exit status, so a build
  can stop on them.
* `examples/systems/` has the two programs of the study and a small server to copy for your own.
* [RELATED_WORK.md](RELATED_WORK.md) names the closest papers and tools, and says when to use them
  instead.
* DocStress alone needs four packages. The other thirteen belong to GroundedAI and are the extra
  `grounded`.

### Corrected

* Right answers that 0.1.0 failed: numbers in words ("three months"), "3000 RPM", "20 mins",
  typographic hyphens, values in Markdown.
* `docstress shrink` could stop too early and return a case that was larger than necessary.
* When a system breaks during a run, its test fails with the reason and the run goes on.
* A citation of the right document without a page counts as not shown, not as wrong.
* Many errors of the interface, most of them with reports other than the sample. All of them:
  [CHANGELOG.md](../../CHANGELOG.md).

### If you used 0.1.0

* Run `pip uninstall groundedai` first. The Python package is called `docstress` now.
* An answer that failed can pass now. Compare only runs of the same version.
* A suite of your own is refused if it states the value of a fact a second time in words.

### Limits

Synthetic English PDFs by one author, 57 facts, and questions about one figure each. The results
describe the tested systems on these suites, not accuracy on real documents
([all limits](README.md#limits)).

## DocStress 0.1.0 (26 December 2026)

First release. DocStress tests document question answering (RAG) systems with controlled edits
to their documents, and traces every wrong answer to the stage where it starts.

### What is in it

* **Engine** (`backend/docstress`, command `docstress`):
  * six edit families with known answers (value change, unit restatement, boundary shift, prose
    and table, superseded edition, question paraphrase);
  * deterministic PDF rendering;
  * checks of four stages (extraction, retrieval, answer, citation);
  * Wilson intervals, exact McNemar comparisons and a bootstrap over facts;
  * case files that replay byte for byte, and shrinking to a minimal case.
* **Suites:** six synthetic suites with 57 facts and 676 tests per target. They are fictional
  documents written for DocStress, and they contain no real or protected data
  ([SUITES.md](SUITES.md)).
* **Targets:**
  * a naive baseline;
  * GroundedAI (frozen, in-process);
  * two controls;
  * four planted bugs;
  * any outside system, over a four-endpoint HTTP protocol.
* **Interface:**
  * a local app (`docstress ui`) and a static browser demo running the same engine with Pyodide;
  * overview, suites, systems, runs, failure explorer with replay and shrink, analytics,
    reports with JSON, CSV and print export, and settings;
  * dark and light themes, and phone layouts.
* **Benchmark:** [BENCHMARK.md](BENCHMARK.md). CI checks that it reproduces exactly.

### Results in one paragraph

On the six suites, GroundedAI passed 58.1% of the tests and the naive baseline 55.6%. The
difference is not significant (exact McNemar p = 0.33). Its bootstrap interval over facts is
−8.8 to +12.8 points.

Both systems fail mostly at the answer stage (GroundedAI 279 of its 283 failures, the baseline
187 of 300). The baseline also fails at retrieval (78) and citation (35). With an outdated
edition next to the current one, GroundedAI states both figures in 40 of 57 tests.

The controls pass every test, and every planted bug is found at its own stage.

### Limits

* The suites are synthetic, clean, single-column English PDFs written by one author.
* Neither tested system uses a language model.
* Every question asks for one figure.
* The results describe these systems on these suites, not accuracy on real documents.
* More: [README.md](README.md#limits).

### Security

* The local app listens on 127.0.0.1. It refuses requests from other web sites and requests
  addressed to other host names.
* Replaying an HTTP case needs the URL confirmed.
* The browser demo loads only its own files and the Pyodide runtime from jsDelivr.
* Details: [SECURITY.md](../SECURITY.md#docstress-review-of-2026-12-25-branch-docstressfoundation).

### Checked for this release

* Backend tests; ruff and mypy.
* Interface tests, type checks and lint.
* `npm audit` and `pip-audit`, including the browser lock.
* End-to-end browser checks of the local app and the browser demo, including a run without the
  CDN.
* A clean install on Python 3.13.
* A local build of the whole Pages site, with both demos checked.

### Compatibility

* Python 3.12 or 3.13.
* The browser demo needs WebAssembly and module workers. It is tested in Chromium only (desktop
  and a 390 px phone viewport); other current browsers were not tested.
* GroundedAI's demo and API URLs are unchanged.
