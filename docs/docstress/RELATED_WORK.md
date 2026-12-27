# Related work, and when to use something else

DocStress is one tool among many, and its central idea is not new. This page names the closest
research and tools, what they do better, and what DocStress adds. Papers and official
documentation were read on 2026-12-26; tools change fast, so corrections are welcome.

## In short

* **Changing the documents and checking how the answers follow is published work.** It is called
  metamorphic testing, and Kim, Pasini and Tonella applied it to RAG systems in
  [When Knowledge Changes](https://arxiv.org/abs/2607.26843) (ASE 2026), with real datasets and at a
  much larger scale than DocStress.
* **Finding the stage that failed** is an active topic too, for example
  [From Logs to Faults](https://arxiv.org/abs/2611.03725) (2026).
* **What DocStress adds is a combination** for a narrow case, figures in PDF documents: edits that
  reach the page layout, a right answer known without a judge, a stage for every failure, and
  failures that anyone can replay and shrink. We found no other tool with this combination, but
  each part exists elsewhere.

## Research

| Work | What it does | Compared with DocStress |
|---|---|---|
| Kim, Pasini, Tonella: [When Knowledge Changes: Metamorphic Testing of RAG Systems with Mutations](https://arxiv.org/abs/2607.26843) (ASE 2026) | Eleven ways to change the corpus, the retrieved text or the settings: noise, typing errors, contradictions, other chunk limits, more or fewer passages. The answers before and after are compared, exactly for numbers and by a language model for text (two people checked 100 pairs). Five public datasets, more than 28,000 changed versions | The same idea, with real data and far more of it. It starts from text, so PDF extraction, page layout and page citations are outside it, and it counts violations per kind of change instead of naming a stage for each failure |
| Naveed et al.: [From Logs to Faults](https://arxiv.org/abs/2611.03725) (2026) | Finds the faulty stage of a RAG pipeline from its logs, without reference answers. 3,134 labelled runs of five pipelines; F1 0.73 on natural faults, 0.84 on injected ones | Works on real questions and natural faults. DocStress needs its own documents, but its stage checks need no language model and no threshold to tune |
| Ribeiro et al.: [Beyond Accuracy: Behavioral Testing of NLP Models with CheckList](https://arxiv.org/abs/2005.04118) (ACL 2020) | The general method: small tests of one behaviour, among them changes that must not matter (invariance) and changes with a known effect (directional) | DocStress applies it to documents: a page break must not matter, a new figure must appear |
| Zhang et al.: [OCR Hinders RAG](https://arxiv.org/abs/2412.02592) (ICCV 2025) | How errors of OCR and parsing reach the answers: 8,561 real page images from seven fields, 8,498 questions | Real, difficult pages. DocStress's PDFs are clean text, and no built-in system fails to extract them |
| Chen et al.: [Benchmarking Large Language Models in RAG](https://arxiv.org/abs/2309.01431) (AAAI 2024) | Four abilities of the language model, among them robustness to noise and to false information in the passages | Tests the model with given passages; DocStress tests the whole pipeline |
| Gao et al.: [Enabling Large Language Models to Generate Text with Citations](https://arxiv.org/abs/2305.14627) (EMNLP 2023) | Do the cited passages support the statements of a long answer? | DocStress only checks whether the cited page shows the figure |
| Barnett et al.: [Seven Failure Points When Engineering a RAG System](https://arxiv.org/abs/2401.05856) (2024) | A list of failures from three projects | DocStress covers some of them: passages that are not found, and answers that miss what was found |
| Sivasothy et al.: [RAGProbe](https://arxiv.org/abs/2409.19019) (2024) | Generates kinds of questions that make RAG pipelines fail; five open-source pipelines, three datasets | Varies the questions; DocStress mostly varies the documents |

Also related: [MetaRAG](https://arxiv.org/abs/2509.09360) changes the statements of an answer to find
those without support, [Chunk Coverage](https://arxiv.org/abs/2607.18155) measures how much of a
collection a set of questions reaches, and [Muthyam](https://arxiv.org/abs/2606.28337) varies chunk
size, number of passages and noise and follows the effect from stage to stage.

## Tools

| Tool (version read) | Made for | Judges answers with |
|---|---|---|
| [Ragas](https://docs.ragas.io/) (0.4.4) | Metrics for retrieval and generation on your own questions, and test questions generated from your documents | mostly a language model; some text and value comparisons |
| [DeepEval](https://deepeval.com/docs/getting-started) (4.3.7) | Unit tests for LLM applications in the style of pytest: RAG, agents, conversations | mostly a language model |
| [promptfoo](https://www.promptfoo.dev/docs/intro/) (0.128.0) | Comparing prompts, models and applications in a pipeline; attacks on them. Its RAG guide tests retrieval and answers separately | fixed rules or a language model |
| [Giskard](https://docs.giskard.ai/) (3.0.1) | Checks for LLM applications, and scans for security and quality problems | rules and language models |
| [RAGChecker](https://github.com/amazon-science/RAGChecker) (0.1.9) | Detailed metrics for retriever and generator, statement by statement, on questions with a reference answer | a language model |
| [open-rag-eval](https://github.com/vectara/open-rag-eval) (0.3.0) | RAG metrics without reference answers | a language model |
| [Inspect](https://inspect.aisi.org.uk/) (0.3.298) | Evaluations of language models in general, with more than 200 ready-made ones | rules or a language model, as each evaluation defines |
| [TruLens](https://www.trulens.org/), [Phoenix](https://arize.com/docs/phoenix) | Recording what an application does, and evaluating it | mostly a language model |

All of them are more mature than DocStress and are used outside their own project. None of the
documentation pages we read describes controlled edits of the source documents with a newly
computed right answer. That is a statement about those pages, not proof that no tool can do it.

## When to use what

| You want to … | Use |
|---|---|
| know how good the answers on your documents are | Ragas, DeepEval, promptfoo or RAGChecker, with your own questions |
| compare prompts or models in a pipeline | promptfoo or DeepEval |
| find security problems | promptfoo or Giskard |
| watch an application in use | TruLens, Phoenix or another tracing tool |
| find the stage that failed for real questions, without reference answers | the approach of *From Logs to Faults* |
| see whether a pipeline survives a page break, a table, an outdated edition or another wording, and which stage breaks | **DocStress** |

DocStress does not replace an evaluation on your own documents. It says nothing about how often a
system is right in use; it shows how a system reacts to a change with a known effect.

## What each part of DocStress is for

* **Edits in the source of the document, then PDF.** The change passes through extraction,
  chunking and page numbers, where much goes wrong before a language model sees anything.
* **A right answer by construction.** DocStress wrote the documents, so it knows the right figure,
  the outdated one, the sentence and the page. No judge has to be trusted or paid, and two runs of
  a deterministic system give identical reports.
* **One stage per failure**, or "unobservable" when the system does not show enough.
* **Case files.** A failure can be sent to a colleague, who replays it on byte-identical PDFs, and
  it can be reduced to the few sentences that still cause it.

## What it lacks next to this work

* **Real documents and real questions.** Everything is synthetic, in English and by one author.
* **Scale.** 57 facts, against thousands of questions in the papers above.
* **Answers other than one figure with a unit.** Language-model judges handle free text; the rules
  of DocStress do not.
* **An independent check of its diagnosis.** It was
  [measured](DIAGNOSTIC_EVALUATION.md) on defects injected by its own author, not on the natural
  faults of other people's pipelines.
* **A comparison with other ways to judge.** On 1,352 answers of a language model, its answer check
  was compared with a [second set of rules](EXTERNAL_SYSTEMS.md#was-docstress-right-about-the-answers)
  by the same author, not with a language-model judge and not with people.
* **Users.** Nobody outside this project has reported using it yet.
