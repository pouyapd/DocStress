# DocStress on two systems with a language model

Results of the run of 26 December 2026. Its
[protocol](../../evaluation/external-systems/PROTOCOL.md), with the analysis script and six
predictions, was public before the run started. There was one run; no job was repeated.

## In short

* **Two question answering programs that DocStress did not come with**, one from a tutorial of
  LangChain and one from a tutorial of LlamaIndex. Both answer with Llama 3.1 (8B). All six suites,
  676 tests each.
* **On the documents as written, both answered 56 of 57 questions right.** A test on these
  documents alone would have found almost nothing.
* **After DocStress's edits, 103 tests failed whose question had been answered right before**
  (LangChain example 53, LlamaIndex example 50). 56 of them have an outdated edition next to the
  current one, 22 a page break next to the figure.
* **DocStress was wrong too.** It failed 9 right answers that write the number as a word ("Three
  months."), and it is stricter than a reader with answers that name both editions. It passed no
  answer without the right value. Number words are read since; this page gives the numbers of the
  run, and [one table](#corrected-since) what the correction changes.
* **113 of 115 failures came back** with the same diagnosis when their case file was run again.
* **Five of six predictions held.** The one that did not: page breaks were expected to flip fewer
  than 10% of the tests; they flipped 7 of 65 and 15 of 65.

This is **not a comparison of LangChain with LlamaIndex**. The two tutorials differ in embedding
model, passages and prompt, and say nothing about what either library can do.

## Right answers

| System | Tests | Right answers | 95% interval, resampling facts | Passed |
| --- | --- | --- | --- | --- |
| LangChain example | 676 | 617 (91.3%) | 88.9% to 93.4% | 617 (91.3%) |
| LlamaIndex example | 676 | 620 (91.7%) | 88.1% to 94.7% | 620 (91.7%) |
| naive | 676 | 414 (61.2%) | 53.3% to 68.7% | 376 (55.6%) |
| grounded | 676 | 394 (58.3%) | 50.5% to 65.5% | 393 (58.1%) |

`naive` and `grounded` are the two small built-in systems, neither with a language model
([benchmark](BENCHMARK.md)). *Passed* also needs the right page from systems that cite pages; only
the built-in ones do.

## What the edits do

| Edit | LangChain example | LlamaIndex example | naive | grounded |
| --- | --- | --- | --- | --- |
| `original` | 56/57 | 56/57 | 40/57 | 42/57 |
| `value_change` | 56/57 (0) | 55/57 (1) | 40/57 (0) | 42/57 (0) |
| `boundary_shift` | 283/295 (10) | 273/295 (21) | 165/295 (68) | 192/295 (36) |
| `unit_restate` | 41/41 (0) | 40/41 (0) | 27/41 (0) | 29/41 (0) |
| `structure_change` | 53/55 (1) | 52/55 (2) | 23/55 (21) | 33/55 (16) |
| `superseded_edition` | 21/57 (35) | 35/57 (21) | 24/57 (16) | 1/57 (41) |
| `question_paraphrase` | 107/114 (7) | 109/114 (5) | 57/114 (31) | 54/114 (36) |

A flip is a test that passed on the original documents and fails after the edit.

| | LangChain example | LlamaIndex example |
| --- | --- | --- |
| flips, of the tests whose original passed | 53 of 608 | 50 of 607 |
| … with an outdated edition beside the current one | 35 of 56 | 21 of 56 |
| … with a page break just before the figure | 5 of 37 | 10 of 37 |
| … with a page break just after the figure | 2 of 28 | 5 of 28 |

Some of the failures, with the answers word for word:

| System | Edit | Right | Answer |
| --- | --- | --- | --- |
| LlamaIndex example | page break before the figure | 24 months | "The battery is guaranteed for the lifetime of the first owner." |
| LlamaIndex example | page break before the figure | 8 bar | "The maximum operating pressure of the HX-200 is 10 bar." |
| LlamaIndex example | page break before the figure | 2 mL | "The largest tube that the standard rotor accepts has a nominal volume of 250 mL." |
| LangChain example | page break before the figure | 3 minutes | "The fire wardens aim to clear the whole building within a time that is not specified in the provided documents." |
| LlamaIndex example | sentence moved into a table | 45 m | "18 meters." |
| LangChain example | outdated edition (3 days) | 4 days | "According to the superseded edition of the HR Notice 2026/04, office-based employees may work from home for up to 3 days per week." |
| LangChain example | outdated edition (25 km/h) | 20 km/h | "According to the Harbor Trail 500 Specification Sheet, the maximum assisted speed is 20 km/h (superseded edition) and 25 km/h (current edition)." |
| LangChain example | none (original documents) | 3 days | "According to the current rules, office-based employees may work from home for up to 2 days per week, by agreement with their line manager." |

* **Page breaks.** Both programs split every page on its own, as their tutorials do, so no passage
  holds a sentence that runs over a page break. The best passage can then end with "The maximum
  operating pressure of the HX-200 is".
* **Made-up figures.** In such a case the LlamaIndex example tends to finish the sentence. In 6 of its
  15 flips by page breaks, it states a figure that is in none of its passages: 10 bar for 8 bar,
  25 km for 90 km, 8 hours for 24 hours, 1200 mm for 1100 mm, 9 metres for 45 m, 250 mL for 2 mL. The
  LangChain example never does; it says that it does not know in 4 of its 7. The LangChain tutorial
  tells the model to say so, the default prompt of LlamaIndex does not. That may be the reason, but
  it was not tested.
* **Outdated editions.** Every page of the old edition has "(superseded edition)" in its header.
  So the passage with the outdated figure mostly said so itself: in 34 of 57 tests of the LangChain
  example, and in all 55 tests of the LlamaIndex example that retrieved it. Each still gave the
  outdated figure alone in 20 tests. Retrieval was rarely the reason: in 105 of the 114 tests the
  right figure was among the passages too, and only 54 of these were answered right.
* **Does it help to say "superseded"?** The LlamaIndex example does better, as predicted, but the
  reason given in the protocol (its model sees the file name) is not shown. The two programs differ
  in other ways too, and in the LangChain example a passage that called itself superseded did not
  help: 10 of 34 right, against 11 of 23 where the passage did not say it.

| Retrieved (tests passed / tests) | LangChain example | LlamaIndex example | naive | grounded |
| --- | --- | --- | --- | --- |
| right, outdated | 21/55 | 33/50 | 22/43 | 1/57 |
| no right, outdated | 0/2 | 0/5 | 0/5 | – |
| right, no outdated | – | 2/2 | 2/6 | – |
| no right, no outdated | – | – | 0/3 | – |

## Where failures start

| System | extraction | retrieval | answer | citation |
| --- | --- | --- | --- | --- |
| LangChain example | 0 | 15 | 44 | 0 |
| LlamaIndex example | 0 | 23 | 33 | 0 |
| naive | 0 | 78 | 187 | 35 |
| grounded | 0 | 3 | 279 | 1 |

Neither program gives page citations, so DocStress reports that stage as not exposed. No failure
started at extraction: the PDFs are clean text.

| System | Right answers, statement not retrieved | Failures at retrieval, right value in a passage |
| --- | --- | --- |
| LangChain example | 2 of 617 | 1 of 15 |
| LlamaIndex example | 5 of 620 | 0 of 23 |
| naive | 17 of 414 | 21 of 78 |
| grounded | 0 of 394 | 0 of 3 |

The seven right answers without a retrieved statement all follow a page break just before the
figure. The passage began with the figure and the words after it ("600 mm between the back of the unit
and the nearest wall"), which was enough for the model. The check asks for the words before the
figure, so it is too strict in such cases. It changes no verdict: these tests passed.

## Was DocStress right about the answers?

The analysis script read all 1,352 answers a second time, with other and more generous rules
([protocol](../../evaluation/external-systems/PROTOCOL.md#second-reading-of-the-answers)).

| LangChain example | `ambiguous` | `correct` | `missing` | `stale` |
| --- | --- | --- | --- | --- |
| states the right value and no other of its kind | 0 | 594 | 0 | 0 |
| states the right value, and another figure of its kind | 0 | 23 | 0 | 0 |
| states both values and says which one is outdated | 8 | 0 | 0 | 0 |
| states both values without saying which one applies | 8 | 0 | 0 | 0 |
| states the outdated value only | 0 | 0 | 0 | 20 |
| states another figure of the same kind | 0 | 0 | 11 | 0 |
| says that it does not know | 0 | 0 | 10 | 0 |
| states no figure of this kind | 0 | 0 | 2 | 0 |

| LlamaIndex example | `ambiguous` | `correct` | `missing` | `stale` |
| --- | --- | --- | --- | --- |
| states the right value and no other of its kind | 0 | 619 | 9 | 0 |
| states the right value, and another figure of its kind | 0 | 1 | 0 | 0 |
| states both values without saying which one applies | 1 | 0 | 0 | 0 |
| states the outdated value only | 0 | 0 | 0 | 20 |
| states another figure of the same kind | 0 | 0 | 9 | 0 |
| says that it does not know | 0 | 0 | 10 | 0 |
| states no figure of this kind | 0 | 0 | 7 | 0 |

* **Wrongly passed: none found.** All 1,237 answers judged `correct` state the right value. 24 of
  them also state another figure of the same kind: 11 repeat the condition of the question ("but
  not below 95%"), 6 quote the range that the value is one end of ("from 4 °C to 40 °C"), 4 name the
  previous rule as previous, and 3 add a related figure.
* **Wrongly failed: at least 17, at most 26 of 115,** by the rules of the protocol. 9 state the
  right value in words, and 8 state both editions' values and say which one is outdated.
* **The second reading is wrong for 3 of those 8.** In the example above, the model calls 20 km/h
  "superseded" and 25 km/h "current"; it is the other way round. The rule looks for the word near
  the figure and took this for a right answer. So at least 14 were wrongly failed, not 17.

These rules are not a person, and they have the same author as DocStress. Every answer is in
`answers.jsonl` for anyone who wants to read them.

## Pairs

| A | B | Only A right | Only B right | A minus B | 95% interval | p | p, Holm |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LangChain example | LlamaIndex example | 38 | 41 | -0.4 points | -4.3 to +3.7 | 0.822 | 0.822 |
| LangChain example | naive | 236 | 33 | +30.0 points | +22.0 to +38.5 | 5.53e-39 | 1.59e-38 |
| LangChain example | grounded | 231 | 8 | +33.0 points | +25.5 to +41.1 | 5.5e-58 | 2.75e-57 |
| LlamaIndex example | naive | 241 | 35 | +30.5 points | +21.7 to +39.9 | 5.3e-39 | 1.59e-38 |
| LlamaIndex example | grounded | 237 | 11 | +33.4 points | +25.6 to +41.6 | 2.02e-56 | 8.09e-56 |

The test treats all tests as independent, which they are not, so the interval is the one to read.

## Predictions

|  | Prediction | Measured | Held |
| --- | --- | --- | --- |
| 1 | more right answers on the original documents than either built-in system | LangChain example: 56/57; LlamaIndex example: 56/57; naive: 41/57; grounded: 42/57 | yes |
| 2 | superseded_edition has the lowest share of passed tests | LangChain example: superseded_edition; LlamaIndex example: superseded_edition | yes |
| 3 | the LlamaIndex example passes more superseded_edition tests | LangChain example: 21/57; LlamaIndex example: 35/57 | yes |
| 4 | fewer than 10% of the page-break tests flip (of those that passed before) | LangChain example: 7/65; LlamaIndex example: 15/65 | **no** |
| 5 | at most 5% of all answers are right answers failed because of their form | both: 9/1352 | yes |
| 6 | at least 90% of the failure cases give the same diagnosis again | both: 113/115 | yes |

The fourth failed for both programs. The prediction was made after trials on one fact only.

## Do failures come back?

| System | Replayed | Same diagnosis |
| --- | --- | --- |
| LangChain example | 59 | 57 |
| LlamaIndex example | 56 | 56 |

Each case ran again on the same machine, at temperature 0 with a fixed seed. Two answers of the
LangChain example changed, and both were right the second time. The reason was not examined. With a
language model, one failing test is a hint and not a proof: run its case again.

## Corrected since

The run showed two errors of ours. The protocol keeps the numbers of the run as they are;
corrections come later and are marked. Both were corrected on 27 December 2026:

1. **The answer check did not read numbers in words.** It was a
   [known limit](DIAGNOSTIC_EVALUATION.md#known-limits-probes). Here it cost 9 of 1,352 answers, all
   on one fact: "Three months." for 3 months. It now reads whole numbers up to one hundred in words
   too.
2. **The second reading trusted a label at the wrong figure**, as described above. A remark in
   brackets now belongs to the figure inside them, or else to the last one before them.

The same 1,352 answers, judged again (nothing was generated again). Twelve tests change: 9
verdicts and 3 second readings.

|  | In the run | Corrected |
| --- | --- | --- |
| LlamaIndex example: right answers | 620 of 676 (91.7%, 88.1% to 94.7%) | 629 of 676 (93.0%, 90.4% to 95.2%) |
| LlamaIndex example: flips | 50 | 41 |
| LlamaIndex example: `value_change`, passed (flips) | 55/57 (1) | 56/57 (0) |
| LlamaIndex example: `boundary_shift`, passed (flips) | 273/295 (21) | 278/295 (16) |
| LlamaIndex example: `superseded_edition`, passed (flips) | 35/57 (21) | 36/57 (20) |
| LlamaIndex example: `question_paraphrase`, passed (flips) | 109/114 (5) | 111/114 (3) |
| LlamaIndex example: failures that start at answer | 33 | 24 |
| LangChain example minus LlamaIndex example | -0.4 points (-4.3 to +3.7) | -1.8 points (-5.5 to +1.9) |
| LlamaIndex example minus naive | +30.5 points (+21.7 to +39.9) | +31.8 points (+23.6 to +40.5) |
| LlamaIndex example minus grounded | +33.4 points (+25.6 to +41.6) | +34.8 points (+26.9 to +42.9) |
| failures of both | 115 | 106 |
| of these, right by the second reading | at least 17, at most 26 | at least 5, at most 17 |
| prediction 3 | LangChain example: 21/57; LlamaIndex example: 35/57: yes | LangChain example: 21/57; LlamaIndex example: 36/57: yes |
| prediction 4 | LangChain example: 7/65; LlamaIndex example: 15/65: **no** | LangChain example: 7/65; LlamaIndex example: 14/65: **no** |
| prediction 5 | both: 9/1352: yes | both: 0/1352: yes |

No prediction has another outcome, and no verdict on the two built-in systems changes. The table has
the main numbers; all of them are in `summary-corrected.json`.

**Not changed:** an answer that names both editions and says which one is outdated still fails, as
`ambiguous`. DocStress would have to trust the label in the answer, and the model put it at the wrong
figure in 3 of 8 such answers.

## What this does not show

* **The documents are still synthetic**, English and by one author. The study widens the range of
  tested systems, not of documents.
* **Two tutorial programs with one small model** are not representative of systems in use.
* **No independent person** has judged the answers.
* **Whether the stages are right** was only checked for consistency. How often they are was measured
  with injected defects in the [diagnostic evaluation](DIAGNOSTIC_EVALUATION.md), on another
  pipeline.
* **57 facts.** The tests of one fact are related, so the intervals are wide.

## The data

`evaluation/external-systems/results/` holds

* `reports/`: the twelve reports as DocStress wrote them, with every passage and answer. The
  [demo](https://pouyapd.github.io/DocStress/) shows them next to the built-in systems, with the
  corrected verdicts;
* `answers.jsonl`: one line per test, with the answer, both verdicts and what was retrieved;
* `runs.json`: versions, model digest, processor and time of each job;
* `summary.json`: every number of the run on this page;
* `corrections.jsonl` and `summary-corrected.json`: the twelve tests that change, and every number
  after the corrections.

```bash
python scripts/external_systems.py summary --check     # the same numbers from the saved answers?
python scripts/external_systems.py summary             # the tables on this page
python scripts/external_systems.py corrected --check   # and after the corrections?
python scripts/external_systems.py corrected           # the table of corrections
```

Commit [`3a8c27e`](https://github.com/pouyapd/DocStress/tree/3a8c27e) has DocStress, the two programs
and the analysis script as they were in the run.

The [run](https://github.com/pouyapd/DocStress/actions/runs/52012252949) took twelve jobs on GitHub's
free machines without a graphics card: 25 to 110 minutes per suite, 10 hours in all. To repeat it,
start the workflow `external-systems.yml`, or follow
[`examples/systems/`](../../examples/systems/README.md) on your own computer.
