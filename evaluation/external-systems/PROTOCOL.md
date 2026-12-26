# DocStress on two systems it did not come with: study protocol

Written and published on 2026-12-26, **before** the run. Results go in
`docs/docstress/EXTERNAL_SYSTEMS.md`, whatever they are.

## Questions

DocStress has been tried on the two small systems of this repository, neither of which uses a
language model ([benchmark](../../docs/docstress/BENCHMARK.md)), and on systems with injected
defects ([diagnostic evaluation](../../docs/docstress/DIAGNOSTIC_EVALUATION.md)). This study asks:

1. Does it work on question answering systems that this project did not design and that answer
   with a language model? Does it see their stages, and does it find failures?
2. How often is its answer check wrong about the free text of a language model?
3. Does a failure come back when its case file is run again, with a language model in the loop?
4. What do these systems fail on, compared with the two built-in ones?

It is **not a comparison of LangChain with LlamaIndex**. Both are libraries. The two programs
follow one tutorial each, with other embedding models, chunk sizes, numbers of passages and
prompts, and a difference between them says nothing about what either library can do.

## Systems

| | LangChain example | LlamaIndex example |
|---|---|---|
| Follows | [Build a semantic search engine](https://docs.langchain.com/oss/python/langchain/knowledge-base), with the prompt of [Evaluate a RAG application](https://docs.langchain.com/langsmith/evaluate-rag-tutorial) | [Starter tutorial (using local LLMs)](https://developers.llamaindex.ai/python/framework/getting_started/starter_example_local/) |
| Text | pypdf, one document per page | the library's PDF reader (pypdf), one document per page |
| Passages | 1,000 characters, 200 overlap; four per question | library defaults; two per question |
| Embeddings | `all-mpnet-base-v2` | `bge-base-en-v1.5` |
| What the model sees | the text of the passages | the passages, each with its file path and page |
| Code | `examples/systems/langchain_app.py` | `examples/systems/llamaindex_app.py` |

Both answer with `llama3.1:8b` (4-bit, digest `46e0c10c039e…`), the model of the LlamaIndex
tutorial, in Ollama 0.40.26 on a CPU, at temperature 0 with a fixed seed. An answer ends after
1,000 tokens, so that a model that repeats itself cannot block the run. Library versions are
pinned in `examples/systems/requirements-*.txt`. Neither program gives page citations, because
neither tutorial does; DocStress reports that stage as not exposed. Nothing was tuned on the
suites.

The two built-in systems (`naive`, `grounded`) are deterministic and are run again for the paired
comparisons.

## Material

The six built-in suites: 57 facts, 676 tests per system. A test is one question on one variant of
the documents.

## The run

`.github/workflows/external-systems.yml`, started once by hand on the main branch after this file
is public: twelve jobs, one per system and suite. After its suite, each job runs every failure
case once more with `docstress replay`.

* There is **one run**. A job is repeated only when it stops for a reason outside DocStress and
  the systems: a failed download, a lost runner, the time limit of a job. The results page
  says which jobs were repeated.
* DocStress, the examples, the suites and the analysis script stay as they are in the commit of
  the run. Defects that the run reveals are reported. Corrections come later and are marked as
  such; the numbers of the run are not replaced.
* If the analysis script turns out to be wrong, the numbers before and after its correction are
  both reported.

**Known before the run.** On 2026-12-26 both programs answered eight tests on one fact
(`kestrel_sla`, `maintenance_notice`), with a word-count stand-in for the embedding models and
`qwen2.5:1.5b` as the language model, to see that they work. Each passed seven; both failed the
test with an outdated edition. The smoke test of the workflow then asked two of these questions
with the real embedding models and `qwen2.5:0.5b`: the LangChain example passed both, the
LlamaIndex example failed the one with an outdated edition. No other fact was tried and the
language model of the study was not used. The spellings that DocStress accepts were extended on
the same day (see the changelog), before any answer of this study existed.

## Measures

* **Right answers** (the main measure): the verdict of DocStress is `correct`. *Passed* also
  needs the right page from systems that cite pages, which only the built-in ones do, so it is
  reported but not compared.
* **Intervals:** 95% bootstrap over the 57 facts, each with all its tests (2,000 rounds, fixed
  seed), because the tests of one fact are not independent.
* **Five pairs:** each of the two programs with each built-in system, and the two programs with
  each other. For each pair: the difference in right answers with its bootstrap interval, and an
  exact McNemar test adjusted for five comparisons (Holm). The test treats all tests as
  independent, so the interval is the one to read.
* **Per kind of edit:** tests passed, and flips (passed on the original documents, failed after
  the edit). **Per stage:** where failures start.
* **Is the retrieval check too strict?** It passes only when the passages contain at least 90% of
  the sentence, through the value. Two counts show where that may be too much: right answers
  although the check says that the statement was not retrieved (a model cannot know these
  invented figures without a passage), and failures attributed to retrieval although a passage
  contains the right value. At most the latter can be wrong attributions.
* **Outdated editions:** which of the two figures the retrieved passages contained.
* **Repeatability:** the share of failure cases with the same diagnosis when run again on the
  same machine (same verdict, same status of every stage).

## Second reading of the answers

`scripts/external_systems.py` reads every answer again with other rules, which share no code with
DocStress's check and are more generous: they convert units (5.5 kW is 5500 W), read number words,
ranges and words of frequency ("weekly" is every 7 days), and accept an outdated figure that the
sentence names as outdated.

| Reading | The answer … |
|---|---|
| `right` | states the right value and no other of its kind |
| `right_and_other` | states the right value, and another figure of its kind |
| `right_old_named` | states both values and says which one is outdated |
| `both` | states both values without saying which one applies |
| `old` | states the outdated value only |
| `other` | states another figure of the same kind |
| `number` | contains the right number, but without its unit |
| `declined` | says that it does not know |
| `none` | states no figure of this kind |

* **Wrongly failed** by DocStress: at least the failed answers read as `right`, `right_and_other`
  or `right_old_named`; at most every failed answer that contains the right value (these three,
  `both` and `number`).
* **Wrongly passed**: at most the answers judged `correct` that also state another figure of the
  same kind. Most of these will be right.

This is a rule, not a person, and it has the same author as DocStress. No one reads the answers by
hand for these counts. All answers are published, so that anyone can. The rules were developed on
the answers of the two built-in systems and on examples
(`backend/tests/docstress/test_external_systems.py`).

## Predictions

Written after these trials and before the run:

1. On the original documents, both programs give more right answers than either built-in system.
2. `superseded_edition` is the edit with the lowest share of passed tests for both programs.
3. On `superseded_edition`, the LlamaIndex example passes more tests than the LangChain example:
   its model sees the file name, which contains the word "superseded".
4. Fewer than 10% of the page-break tests flip, for both programs (page breaks just before or
   after the value, of the questions answered correctly on the original documents).
5. At most 5% of all answers are right answers that DocStress fails because of their form
   (readings `right` and `right_and_other`; both programs together).
6. At least 90% of the failure cases give the same diagnosis when run again (both programs
   together).

`scripts/external_systems.py` decides from the numbers whether each prediction held.

## What this study cannot show

* The documents stay synthetic, English and by one author. The study widens the range of tested
  *systems*, not of documents.
* Two tutorial programs with one small model are not representative of systems in use.
* The stage verdicts are checked for consistency only. How often they are right was measured
  with injected defects in the diagnostic evaluation, on another pipeline.
