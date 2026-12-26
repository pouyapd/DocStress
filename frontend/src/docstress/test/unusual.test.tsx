/** Reports unlike the sample: one failure, a failure before any edit, page breaks only, stages in a tie. */
import { act, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { App } from "../App";
import { targetMetrics } from "../metrics";
import { originalPassage, wordDiff } from "../sourceText";
import { navigate } from "../state/router";
import type { RunEntry } from "../state/workspace";
import type { Report, ResultRow, Stage } from "../types";
import fixture from "./fixture-report.json";

// Written by the Python pipeline (naive and reference on the clearance fact).
const report = fixture as unknown as Report;
window.scrollTo = () => undefined;

const flip = report.results.find((r) => r.target === "naive" && r.flipped)!;
const passed = report.results.find((r) => r.target === "naive" && r.passed && r.family !== "original")!;
const before = report.results.find((r) => r.target === "naive" && r.family === "original")!;

/** The same test, failing at a stage and, if given, in another edit family. */
function failing(id: number, stage: Stage, row: ResultRow = flip, family = row.family): ResultRow {
  return { ...row, key: `${row.key}::${id}`, family, passed: false, diagnosis: { ...flip.diagnosis, failed_stage: stage } };
}

function runOf(rows: ResultRow[], source: RunEntry["source"] = "file"): RunEntry {
  const single: Report = { ...report, targets: { naive: report.targets.naive! }, results: rows, comparisons: [] };
  return { id: "one", label: "One", source, createdAt: null, durationMs: null, request: null, report: single, saved: false };
}

async function show(path: string[], run: RunEntry): Promise<HTMLElement> {
  await act(async () => navigate(path));
  render(<App backend={null} initialRuns={[run]} />);
  await screen.findByRole("heading", { level: 1 });
  return document.querySelector("main")!;
}

afterEach(() => window.localStorage.clear());

describe("the passage before the edit", () => {
  it("of a table row reads as the engine writes it, so an unchanged row shows no change", () => {
    const weight = originalPassage(report, "weight")!;
    expect(weight.sentence).toBe("Net weight 86 kg");
    expect(wordDiff(weight.sentence, "Net weight 86 kg")).toEqual([{ text: "Net weight 86 kg", kind: "same" }]);
  });

  it("differs in words, not in the spaces of the layout", () => {
    expect(wordDiff("Net  weight\n86 kg", " Net weight 92 kg ").filter((d) => d.kind !== "same")).toEqual([
      { text: "86", kind: "removed" },
      { text: "92", kind: "added" },
    ]);
  });
});

describe("a failure on the documents as written", () => {
  const run = runOf([failing(1, "answer", before)]);

  it("has one passage and one version of the pages", async () => {
    const main = await show(["failures", "one", "F-001"], run);
    expect(main).toHaveTextContent("Original documents");
    expect(main).not.toHaveTextContent(/Original · |After the edit|before and after/);
    expect(within(main).queryByRole("group", { name: "Page version" })).toBeNull();
    expect(document.querySelectorAll(".ds-passage-text")).toHaveLength(1);
  });

  it("is listed without an edit, on a page that counts '1 of 1'", async () => {
    const main = await show(["failures"], run);
    const cells = within(main).getAllByRole("row")[1]!.querySelectorAll("td");
    expect(cells[4]).toHaveTextContent(/^OriginalNo edit$/);
    expect(within(main).getByRole("navigation", { name: "Pages" })).toHaveTextContent("1 of 1");
    expect(main).not.toHaveTextContent("1–1");
  });
});

describe("the overview", () => {
  it("offers the sample run only when it shows the sample run", async () => {
    await show(["overview"], runOf([flip], "sample"));
    expect(screen.getByText("Explore the sample run")).toBeInTheDocument();
  });

  it("offers the run it shows otherwise", async () => {
    await show(["overview"], runOf([flip]));
    expect(screen.getByText("Explore this run")).toBeInTheDocument();
    expect(screen.queryByText("Explore the sample run")).toBeNull();
  });
});

describe("a stage without a measurement", () => {
  const stages = (citation: "not_reached" | "unobservable") =>
    flip.diagnosis.stages.map((s) => ({ ...s, status: s.stage === "citation" ? citation : ("pass" as const) }));
  const wrongAnswer = { ...failing(1, "answer"), diagnosis: { ...failing(1, "answer").diagnosis, stages: stages("not_reached") } };
  const hiddenCitation = { ...passed, diagnosis: { ...passed.diagnosis, stages: stages("unobservable") } };
  const card = (main: HTMLElement) => within(main).getByText("Citation accuracy").closest(".ds-metric")!;

  it("is not called hidden when no answer was correct", async () => {
    const main = await show(["overview"], runOf([wrongAnswer]));
    expect(card(main)).toHaveTextContent(/not reached.*No answer was correct/);
    expect(main).not.toHaveTextContent("not exposed");
  });

  it("stays hidden when some answers were wrong, instead of counting as no failures", async () => {
    const run = runOf([wrongAnswer, hiddenCitation]);
    expect(targetMetrics(run.report, "naive").exposed).toEqual({ extraction: true, retrieval: true, answer: true, citation: false });
    expect(card(await show(["overview"], run))).toHaveTextContent(/not exposed.*does not expose this stage/);
  });

  it("has no flips to count when no edited test was correct before", async () => {
    const main = await show(["overview"], runOf([failing(1, "answer", before)]));
    expect(within(main).getByText("Regressions").closest(".ds-metric")).toHaveTextContent(/–.*not measured/);
  });
});

describe("the analytics page", () => {
  it("draws no bar for zero and names the tests a chart is missing", async () => {
    const main = await show(["analytics"], runOf([flip]));
    expect(flip.setting).toMatch(/^page_split/); // a boundary shift without inserted text
    expect(main).toHaveTextContent("No tests with inserted text in this run");
    const bars = [...main.querySelectorAll<HTMLElement>(".ds-bar")];
    expect(bars.length).toBeGreaterThan(0);
    expect(bars.filter((bar) => bar.style.width === "0%")).toEqual([]);
    expect(main.querySelectorAll(".ds-bar-track").length).toBeGreaterThan(bars.length);
  });
});

describe("the written summary", () => {
  const summary = async (rows: ResultRow[]) => (await show(["reports"], runOf(rows))).textContent;

  it("speaks of one failure as one", async () => {
    const text = await summary([flip]);
    expect(text).toContain("The one edited test it got right on the original documents failed after the edit.");
    expect(text).toContain("The failure starts at citation.");
    expect(text).not.toMatch(/Most|most often|Weakest/);
  });

  it("says when all failures start at one stage", async () => {
    expect(await summary([failing(1, "answer"), failing(2, "answer"), passed])).toContain("All 2 failures start at answer.");
  });

  it("names the most frequent stage without calling it most of the failures", async () => {
    const rows = [failing(1, "answer"), failing(2, "answer"), failing(3, "retrieval"), failing(4, "citation")];
    expect(await summary(rows)).toContain("Failures start most often at answer (2 of 4).");
  });

  it("names every stage and every edit family in a tie", async () => {
    const text = await summary([
      failing(1, "retrieval", flip, "boundary_shift"),
      failing(2, "answer", flip, "superseded_edition"),
      { ...passed, family: "value_change" },
    ]);
    expect(text).toContain("Failures start most often at retrieval and answer (1 of 2 each).");
    expect(text).toContain("Weakest edit families: boundary shift and stale edition (0% passed, 2 tests).");
  });
});
