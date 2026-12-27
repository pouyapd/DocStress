/** Counts read right for a single item on every page: "1 failure", never "1 failures". */
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { App } from "../App";
import type { Backend, Info, TargetInfo } from "../backend";
import { count, failuresStarting, interval, pageList, pct } from "../format";
import { rankLabels, targetMetrics, type TargetMetrics } from "../metrics";
import { navigate } from "../state/router";
import type { RunEntry } from "../state/workspace";
import type { Report, ResultRow } from "../types";
import { suiteInfo } from "./catalog";
import fixture from "./fixture-report.json";

// Written by the Python pipeline (naive and reference on the clearance fact).
const report = fixture as unknown as Report;
window.scrollTo = () => undefined;

const NOUNS = "tests|failures|variants|facts|documents|blocks|targets|flips|questions|pages|runs|edit families|edits|values|cases";
/** "1 tests", "1 edited variants", "0 of 1 tests"; not "11 tests" and not "0.1 tests". */
const WRONG_COUNT = new RegExp(`(?<![\\d.,])1 (?:edited |paired )?(?:${NOUNS})(?![a-z])`, "g");

/** Every wrong count in the visible text, the labels for screen readers and the hover texts. */
function wrongCounts(root: Element): string[] {
  const texts = [root.textContent ?? ""];
  for (const element of root.querySelectorAll("[aria-label], [title], [data-hint]"))
    for (const name of ["aria-label", "title", "data-hint"]) texts.push(element.getAttribute(name) ?? "");
  return texts.flatMap((text) => [...text.matchAll(WRONG_COUNT)].map((m) => text.slice(Math.max(0, m.index - 40), m.index + 40)));
}

const flip = report.results.find((r) => r.target === "naive" && r.flipped)!;
const control = report.results.find((r) => r.target === "reference" && r.variant === flip.variant)!;

/** The report of a run with these tests only, on a suite with one fact. */
function runOf(rows: ResultRow[], comparisons: Report["comparisons"] = []): Report {
  const source = report.targets.naive!;
  return {
    ...report,
    suite: { ...report.suite, facts: { [flip.fact]: report.suite.facts[flip.fact]! } },
    variants: report.variants.filter((v) => v.id === flip.variant),
    targets: Object.fromEntries(rows.map((r) => [r.target, report.targets[r.target] ?? source])),
    results: rows,
    comparisons,
  };
}

const as = (target: string, row: ResultRow = flip): ResultRow => ({ ...row, target, key: `${target}::${row.variant}::${row.question}` });

/** The same failing test, answered by a system that shows nothing but its answer. */
const hidden: ResultRow = {
  ...as("My system"),
  diagnosis: {
    ...flip.diagnosis,
    failed_stage: "answer",
    verdict: "error",
    stages: flip.diagnosis.stages.map((s) => ({ ...s, status: s.stage === "answer" ? "fail" : s.stage === "citation" ? "not_reached" : "unobservable" })),
  },
  observation: { ...flip.observation, answer: null, passages: null, citations: null, error: "POST /ask answered with HTTP 500" },
};

const RUNS: Record<string, Report> = {
  "one failing test": runOf([flip]),
  "one test of a system and a control": runOf(
    [flip, control],
    [{ a: "naive", b: "reference", paired_tests: 1, only_a_passed: 0, only_b_passed: 1, mcnemar_p: 1 }],
  ),
  "one planted failure": runOf([as("planted-citation")]),
  "one failing control": runOf([as("reference")]),
  "one test of a system that hides its stages": runOf([hidden]),
};

const target = (name: string, kind: TargetInfo["kind"]): TargetInfo => ({
  name,
  label: name,
  description: "",
  kind,
  stages: ["answer"],
  runs_in: ["local"],
  detail: "",
});

function backendFor(result: Report): Backend {
  const suite = suiteInfo(report);
  const catalog: Info = {
    version: "test",
    families: ["boundary_shift"],
    targets: [target("naive", "baseline"), target("reference", "control"), target("planted-citation", "planted")],
    suites: [
      {
        ...suite,
        documents: suite.documents.slice(0, 1),
        facts: suite.facts.filter((f) => f.id === flip.fact),
        questions: 1,
        variants: { boundary_shift: 1 },
        variants_by_fact: { [flip.fact]: { boundary_shift: 1 } },
      },
    ],
  };
  return {
    kind: "local",
    label: "Test runner",
    info: async () => catalog,
    run: async (_request, progress) => {
      progress({ done: 1, total: 1, last: flip.variant, tally: { naive: { tests: 1, failed: 1 } } });
      return result;
    },
    cancel: async () => undefined,
    replay: async () => ({ reproduced: true, documents_identical: true, differences: [] }),
    shrink: async () => ({ case: {}, blocks: [1, 1], documents: [1, 1], minimal: true }),
    checkHttp: async () => ({ reachable: true, status: 200, extracted: false, detail: "Reachable" }),
  };
}

const PAGES: string[][] = [
  ["overview"],
  ["suites"],
  ["suites", report.suite.id],
  ["systems"],
  ["runs"],
  ["failures"],
  ["failures", "one", "F-001"],
  ["analytics"],
  ["reports"],
  ["settings"],
];

afterEach(() => window.localStorage.clear());

describe("counts of one", () => {
  for (const [name, single] of Object.entries(RUNS)) {
    it(`read right on every page: ${name}`, async () => {
      const entry: RunEntry = { id: "one", label: "One", source: "file", createdAt: null, durationMs: null, request: null, report: single, saved: false };
      await act(async () => navigate(["overview"]));
      render(<App backend={backendFor(single)} initialRuns={[entry]} />);
      const wrong: Record<string, string[]> = {};
      for (const path of PAGES) {
        await act(async () => navigate(path));
        await waitFor(() => expect(document.querySelector("main h1")).not.toBeNull());
        const found = wrongCounts(document.body);
        // The tooltips of the charts, one mark after another.
        for (const mark of document.querySelectorAll(".ds-chart-frame button, .ds-chart-frame [tabindex='0']")) {
          fireEvent.focus(mark);
          const tip = document.querySelector(".ds-tip");
          if (tip) found.push(...wrongCounts(tip));
          fireEvent.blur(mark);
        }
        if (found.length) wrong[path.join("/")] = found;
      }
      expect(wrong).toEqual({});
    }, 20_000);
  }

  it("read right while a run executes and when it ends", async () => {
    const single = RUNS["one failing test"]!;
    await act(async () => navigate(["runs"]));
    render(<App backend={backendFor(single)} initialRuns={[]} />);
    const start = await screen.findByRole("button", { name: "Run tests" });
    await waitFor(() => expect(start).toBeEnabled()); // disabled until the catalog has loaded
    fireEvent.click(start);
    expect(await screen.findByText(/^1 test, 1 failure, in \d+ s\.$/)).toBeInTheDocument();
    expect(document.querySelector(".ds-progress-meta")!.textContent).toContain("1 of 1 variant");
    expect(wrongCounts(document.body)).toEqual([]);
  });

  it("finds the defect it guards against", () => {
    const page = document.createElement("div");
    page.innerHTML = `<b>1 failures</b><i>11 failures</i><u title="0 of 1 tests passed">1 test</u><s>0.1 tests</s>`;
    expect(wrongCounts(page)).toHaveLength(2);
  });
});

describe("number wording", () => {
  it("agrees in number", () => {
    expect([0, 1, 2].map((n) => count(n, "test"))).toEqual(["0 tests", "1 test", "2 tests"]);
    expect([1, 2].map((n) => count(n, "edit family", "edit families"))).toEqual(["1 edit family", "2 edit families"]);
    expect(failuresStarting(1, 1)).toBe("1 of 1 failure starts");
    expect(failuresStarting(1, 4)).toBe("1 of 4 failures starts");
    expect(failuresStarting(3, 4)).toBe("3 of 4 failures start");
    expect([[2], [1, 2], [1, 2, 3], []].map(pageList)).toEqual(["page 2", "pages 1 and 2", "pages 1, 2 and 3", "page ?"]);
  });

  it("never rounds a share to all or none", () => {
    expect([0, 0.001, 0.5, 0.996, 1, null].map(pct)).toEqual(["0%", "<1%", "50%", ">99%", "100%", "–"]);
    expect(interval([0.0004, 0.9996])).toBe("0%–100%");
  });

  it("ranks ties as ties and gives one target no rank", () => {
    const ranked = (...rates: number[]) => rankLabels(rates.map((rate) => ({ pass: { rate } }) as TargetMetrics));
    expect(ranked(0.5)).toEqual(["Only target"]);
    expect(ranked(0.5, 0.5)).toEqual(["Tied", "Tied"]);
    expect(ranked(0.9, 0.5, 0.5, 0.1)).toEqual(["Best", "#2", "#2", "Weakest"]);
    expect(targetMetrics(RUNS["one failing test"]!, "naive").regressions).toBe(1);
  });
});
