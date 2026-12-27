<h1 align="center">DocStress</h1>

<p align="center">
  <b>Stress tests for document question answering systems. DocStress edits the documents in controlled ways, knows the right answer after every edit, and traces each failure to the stage where it starts.</b>
</p>

<p align="center">
  <sub>DocStress (evolved from GroundedAI): <a href="#relation-to-groundedai">one project in two phases</a></sub>
</p>

<p align="center">
  <a href="https://pouyapd.github.io/DocStress/"><b>Try it in your browser</b></a> ·
  <a href="docs/docstress/README.md">Method</a> ·
  <a href="docs/docstress/EXTERNAL_SYSTEMS.md">Results with a language model</a> ·
  <a href="docs/docstress/BENCHMARK.md">Benchmark</a> ·
  <a href="docs/docstress/DIAGNOSTIC_EVALUATION.md">Accuracy of DocStress</a> ·
  <a href="docs/docstress/SUITES.md">Test suites</a> ·
  <a href="docs/docstress/RELATED_WORK.md">Related work</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

<p align="center">
  <a href="https://github.com/pouyapd/DocStress/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/pouyapd/DocStress/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <img alt="Python 3.12 and 3.13" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-3776ab">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-2ea043"></a>
</p>

<p align="center">
  <img src="docs/docstress/screenshots/overview.png" width="100%"
       alt="The DocStress overview with the precomputed sample run of one synthetic suite: test cases, robustness, failure rate and regressions with 95% intervals, and success per pipeline stage">
</p>

## What it does

A RAG pipeline can answer correctly on the documents it was tuned on and then fail after a small
change: a page break inside a sentence, a figure moved into a table, an old edition left next to
the new one, a question asked in other words. These failures are easy to miss, because nobody
knows the right answer for every document version.

DocStress produces that knowledge itself. It writes a set of documents as data, renders them to
PDF, and applies controlled edits. Because it placed every fact itself, it knows after each edit
which value is correct, which value is outdated, on which page the value is, and which sentence
states it. It then asks the system under test and checks four stages:

| Stage | Question DocStress answers |
|---|---|
| extraction | Did the system get the fact's text out of the PDF? |
| retrieval | Did the passages it used contain the fact's statement? |
| answer | Did it state the expected value, and not an outdated one? |
| citation | Did it cite the page that shows the value? |

A failure is attributed to the first stage that failed. Stages a system does not expose are
reported as unobservable, never guessed. No language model judges the answers; every check is
deterministic, and every failure is saved as a case file that replays byte for byte.

## How it works

```
suite (JSON) ──► controlled edit ──► deterministic PDF rendering ──► system under test
                                                                          │
report + case files ◄── statistics ◄── four stage checks against the known answer
```

Six edit families: a changed value, a restated unit, a page break or added text before the fact,
a sentence turned into a table row (or the reverse), an outdated edition next to the current one,
and paraphrased questions. Pass and flip rates come with 95% Wilson intervals, and two systems are
compared on the same tests with an exact McNemar test. Details: [Method](docs/docstress/README.md).

**Why this approach.** Hand-labelled test sets cover one version of the documents. Controlled edits
test the same facts under many versions, so a drop in the pass rate points to one kind of change,
and the stage attribution points to the part of the pipeline to fix. Planted-bug targets check
that DocStress itself finds what it should: each planted bug is found at its own stage in every
test where it can show, with no false alarms.

**What is new here, and what is not.** Testing RAG systems by changing their documents is published
research, on real data and at a larger scale than here. DocStress adds edits that reach the page
layout of a PDF, a stage for every failure and case files that replay, for one narrow kind of
question. [Related work](docs/docstress/RELATED_WORK.md) names the closest papers and tools and says
when to use them instead.

## Try it in your browser

**[pouyapd.github.io/DocStress](https://pouyapd.github.io/DocStress/)**: no
account, no server. The page opens with a precomputed sample run for each suite, labelled
"Sample run · precomputed". Runs you start run the same Python engine in the page, with Pyodide
(WebAssembly).

* The first run downloads the Python runtime: about 14.5 MB from the jsDelivr CDN (Pyodide 314.0.7)
  and 3.6 MB of Python packages from the site. The browser caches them. On a desktop in testing,
  the first quick run took about 40 seconds, later runs about 10.
* The demo depends on jsDelivr for the runtime. If the site is blocked or unreachable, the sample
  runs and opened reports still work, and a new run stops with an explanation.
* No document, report or URL leaves the page. Runs are saved in the browser's own storage
  (IndexedDB), and report files you open stay in the page.
* Testing your own system over HTTP needs the local app: Python in the browser cannot open network
  connections.

## Run it locally

Requires Python 3.12 or 3.13. DocStress itself needs four packages: pypdf, FastAPI, Pydantic and
Uvicorn. GroundedAI, the first system it was tested on, needs more; they are the extra `grounded`.

```bash
git clone https://github.com/pouyapd/DocStress.git
cd DocStress
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e "backend[grounded]"                      # DocStress alone: pip install -e backend

docstress suites                                        # the six built-in suites
docstress run --target reference --target naive --target grounded --out runs/demo
docstress replay runs/demo/cases/<case>.json            # same PDFs, same diagnosis?
docstress shrink runs/demo/cases/<case>.json --out smaller.json
docstress validate                                      # planted-bug validation
docstress compare runs/old runs/new                     # what a new version breaks and fixes
```

`run` prints pass and flip rates per edit family and writes `report.json` and one case file per
failure. `run --fail-under 80` and `compare` set the exit status, so a build can stop on them
([in a pipeline](docs/docstress/README.md#in-a-pipeline)). All options: `docstress run --help`.

**The app.** The same engine with a web interface (Node.js 24 to build it):

```bash
cd frontend && npm ci && npm run build:docstress && cd ..
python scripts/build_docstress_sample.py               # optional: sample runs for each suite
docstress ui                                            # http://127.0.0.1:8770
```

**Test your own system.** Wrap it in four JSON endpoints (`POST /reset`, `POST /documents`,
`POST /ask`, optionally `GET /extracted`) on a test instance, then
`docstress run --system my-rag=http://127.0.0.1:8765`; repeat `--system` to compare several
systems on the same tests. [`examples/systems/`](examples/systems/README.md) has the endpoints
ready for any Python system, and two complete examples with a local language model: the tutorials of
LangChain and LlamaIndex. The protocol is in the [Method](docs/docstress/README.md#http-protocol).
DocStress clears the collection before every variant, so never point it at a production service.

## What it found in two systems with a language model

Two question answering programs that DocStress did not come with, one from a tutorial of LangChain and
one from a tutorial of LlamaIndex, both answering with Llama 3.1 (8B). Six fictional suites (57
facts, 676 tests per system). The protocol, the analysis and six predictions were public before
the single run. Full results: [EXTERNAL_SYSTEMS.md](docs/docstress/EXTERNAL_SYSTEMS.md).

| | LangChain example | LlamaIndex example | LlamaIndex example, corrected |
|---|---|---|---|
| right answers, documents as written | 56 / 57 | 56 / 57 | 56 / 57 |
| right answers, all tests | 617 / 676 (91.3%) | 620 / 676 (91.7%) | 629 / 676 (93.0%) |
| flips: passed before the edit, failed after | 53 / 608 (8.7%) | 50 / 607 (8.2%) | 41 / 607 (6.8%) |
| outdated edition present: passed | 21 / 57 | 35 / 57 | 36 / 57 |
| page break next to the figure: flips | 7 / 65 | 15 / 65 | 14 / 65 |

* **On the documents as written, both look almost perfect.** The edits show where they break.
* **Outdated editions.** Both often give the old figure although the passage it comes from says
  "superseded edition".
* **Page breaks.** When a page break cuts a sentence before its figure, the LlamaIndex example can
  finish it with a made-up one: 10 bar for 8 bar, 250 mL for 2 mL, 1200 mm for 1100 mm. In 6 tests its
  figure was in none of the passages it had retrieved.
* **DocStress was wrong too.** It failed 9 right answers of the LlamaIndex example that say "Three
  months" for 3 months. It reads number words since. The first two columns show the run as it was, the
  last one the same answers judged again
  ([what changes](docs/docstress/EXTERNAL_SYSTEMS.md#corrected-since)); for the LangChain example the
  numbers stay the same. It still does not accept an answer that names both editions, even with the
  right labels.
* 113 of the 115 failures came back when their case files were run again. Five of the six
  predictions held.

This is not a comparison of LangChain with LlamaIndex: the two tutorials use other embedding models,
passages and prompts.

## What the benchmark shows

The same six suites on two small systems that always give the same answers: a simple baseline
written for this benchmark (BM25, best sentence) and GroundedAI (hybrid retrieval, extractive
answers, no language model). Full results: [BENCHMARK.md](docs/docstress/BENCHMARK.md).

| | baseline | GroundedAI |
|---|---|---|
| tests passed | 376 / 676 (55.6%) | 393 / 676 (58.1%) |
| flips: passed before the edit, failed after | 136 / 439 (31.0%) | 129 / 458 (28.2%) |
| outdated edition present: passed | 24 / 57 | 1 / 57 |
| where failures start | retrieval 78, answer 187, citation 35 | retrieval 3, answer 279, citation 1 |

* The controls behave as designed on every suite: the reference control passes 676 of 676, and
  every planted bug is found at its stage with no misses and no false alarms.
* The benchmark does **not** show that one system is more accurate: paired over the same tests,
  p = 0.33, and the fact-level bootstrap interval for the difference (-8.8 to +12.8 points)
  contains zero.
* Both systems fail mostly at the answer stage (GroundedAI 279 of its 283 failures, the baseline
  187 of 300). The baseline also fails at retrieval (78) and citation (35).
* It does show specific weaknesses. GroundedAI states both figures, with a warning, when an
  outdated edition is present, and refuses many paraphrased questions. The baseline loses values
  at page breaks and often answers with a heading.

## How accurate DocStress is

A separate evaluation measures DocStress itself, not the systems it tests: 25 systems with
injected defects in every stage (alone and combined) and 11 clean systems, with a ground truth
computed without DocStress's checks. On a held-out split (three new suites, frozen before
development and run once) DocStress found all 2,875 defective outputs and raised no false alarm
on 3,520 tests of clean systems (precision and recall 1.000), and named the right stage for
2,706 of 2,707. The defects are of the kinds DocStress was built for, and the held-out split has
only 27 facts. Five probes look for its errors: a correct answer in another unit fails, and a hedged
answer passes. Details: [DIAGNOSTIC_EVALUATION.md](docs/docstress/DIAGNOSTIC_EVALUATION.md).

This is not the benchmark above (pass rates of two systems) and not the software tests.

## What is not supported

* **Synthetic documents only, by one author.** Clean, single-column, text-based PDFs in English.
  No scans, multi-column layouts, images or complex tables. Results show how a system reacts to
  controlled changes; they do not estimate accuracy on real document collections.
* **One kind of question.** Every question asks for one figure with a unit. Names, dates,
  procedures, yes/no and multi-fact questions are not checked.
* **Small suites.** 57 facts; tests of one fact are correlated, so intervals are wide.
* **Few systems.** Two tutorial programs with one small language model, and two small systems
  without one. They are not representative of systems in use.
* **Stale indexes are not tested.** Each variant is indexed from scratch; outdated information is
  tested with an old edition placed next to the current one.
* **Planted bugs validate DocStress's checks**, not how many unknown bugs it finds.
* **Strict answer form.** A value must be written with one of its unit's spellings, in digits or, up
  to one hundred, in words. A correct answer in another unit is reported as failing.

More: [Limits](docs/docstress/README.md#limits) and [SUITES.md](docs/docstress/SUITES.md#what-the-suites-do-not-cover).

## Screenshots

All pictures are taken by the end-to-end check (`scripts/e2e_docstress.py --screenshots`) from
the browser demo. They show the synthetic suites: the precomputed sample runs and a quick run made
in the page during the check.

| | |
|---|---|
| ![Failure detail after replay and shrink: expected and actual answer, the stage where the failure starts, the source passage before and after the edit, the rendered page, the retrieved passages and the reproducibility result](docs/docstress/screenshots/failure-detail.png) | ![Analytics: failure heatmap of edit family by stage, where failures start per target, target comparison with intervals, a growing edit, pass rate per edit family with intervals](docs/docstress/screenshots/analytics.png) |
| ![Failure Explorer: filters and the list of failures](docs/docstress/screenshots/failures.png) | ![Failure Explorer: matrix of facts by edit for one target, coloured by the stage where each failure starts](docs/docstress/screenshots/failure-matrix.png) |
| ![Test Runs: a quick run in progress in the browser, with counts per target](docs/docstress/screenshots/execution.png) | ![Reports: executive summary, paired comparisons, metrics with intervals, regressions with case downloads, methodology and limits; JSON, CSV and print exports](docs/docstress/screenshots/reports.png) |
| ![Test Suites: the six synthetic suites](docs/docstress/screenshots/suites.png) | ![AI Systems: the built-in targets, controls, planted bugs and the HTTP protocol](docs/docstress/screenshots/systems.png) |
| ![The overview in the light theme](docs/docstress/screenshots/overview-light.png) | |

<img src="docs/docstress/screenshots/mobile-overview.png" alt="The overview on a phone" width="240"> <img src="docs/docstress/screenshots/mobile-failures.png" alt="The Failure Explorer on a phone" width="240">

## Architecture

```
backend/docstress/      the engine (Python): suites, edits, PDF rendering, targets, oracle,
                        statistics, reports, cases, replay, shrink, CLI, local web API
backend/docstress/suites/   the six built-in suites (JSON)
backend/groundedai/     GroundedAI, the frozen legacy system used as a reference target
frontend/src/docstress/ the interface (React, TypeScript): the same views for the local app,
                        the in-browser demo and opened report files
examples/systems/       two systems to test over HTTP, and a template for your own
scripts/                benchmark, sample runs, browser runtime, end-to-end checks
```

* The PDF writer is part of DocStress, so the same variant always gives byte-identical files.
  The baseline target reads PDFs with pypdf.
* The local app (`docstress ui`) is a FastAPI server that runs the engine and serves the interface.
* The browser demo runs the same Python package in a Web Worker with Pyodide. Its wheels are
  pinned with SHA-256 hashes in `frontend/browser-runtime.lock.json`.

## Security and privacy

* No telemetry, no accounts, no API keys. DocStress has no field for secrets, and HTTP target URLs
  with a user name or password are refused before any request.
* The browser demo sends nothing to a server: its only requests are its own files and the
  Pyodide runtime from cdn.jsdelivr.net. The end-to-end check records every request to verify
  this.
* An HTTP target URL is kept for the browser session only. Reports and case files record it as
  the target's configuration (so a case can be replayed); check a report before you share it.
* Replaying a case from a file against an HTTP target needs your confirmation of its URL, so a
  file from someone else cannot make DocStress send documents to an address you did not approve.
* The local app listens on 127.0.0.1 and refuses requests from other web sites and requests
  addressed to any other host name (DNS rebinding).
* Policy and reporting: [SECURITY.md](docs/SECURITY.md).

## Development

```bash
pip install --no-deps -r backend/requirements/dev.txt && pip install --no-deps -e backend
cd backend && pytest && ruff check groundedai docstress tests && mypy && cd ..
cd frontend && npm ci && npm test && npm run lint && npm run typecheck && cd ..
python scripts/docstress_benchmark.py --check docs/docstress/benchmark.json
python scripts/e2e_docstress.py          # after the browser build; needs playwright
```

CI runs all of these on every pull request, including both end-to-end modes (in-browser runtime
and local app) and the benchmark reproduction check. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License and dependencies

MIT, see [LICENSE](LICENSE). Third-party components and their licences:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Changes: [CHANGELOG.md](CHANGELOG.md); release notes: [RELEASE_NOTES.md](docs/docstress/RELEASE_NOTES.md).

## Relation to GroundedAI

DocStress (evolved from GroundedAI) is one project in two phases. It started in October 2026 as
GroundedAI, a question answering system over PDFs with checked citations (FastAPI, PostgreSQL with
pgvector, SQLAlchemy, Alembic, hybrid retrieval, Docker). In December 2026 it became DocStress,
which tests such systems.

GroundedAI is frozen. It is the first system DocStress was tested on: its code stays in
`backend/groundedai/`, its README is now [docs/GROUNDEDAI.md](docs/GROUNDEDAI.md), and its demo
stays at [pouyapd.github.io/GroundedAI](https://pouyapd.github.io/GroundedAI/). The repository was
called `GroundedAI` until 26 December 2026 (GitHub redirects the old address). The final state of
that phase is kept in the tags `groundedai-final` and `groundedai-dev-final` and the branch
`legacy/groundedai`.
