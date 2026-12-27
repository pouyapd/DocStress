/** Systems DocStress does not come with, tested over HTTP: several in one run, and stages they hide. */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { App } from "../App";
import type { Backend, Info, RunRequest } from "../backend";
import { LineChart } from "../charts/Lines";
import { failuresOf, wilson } from "../metrics";
import { navigate } from "../state/router";
import type { RunEntry } from "../state/workspace";
import type { Comparison, Report, ResultRow, TargetReport } from "../types";
import { defaultTargets, suiteInfo } from "./catalog";
import fixture from "./fixture-report.json";

const report = fixture as unknown as Report;
window.scrollTo = () => undefined;

const LANGCHAIN = "LangChain example";
const LLAMAINDEX = "LlamaIndex example";

/** The naive baseline's results under another name; an external system here gives no citations. */
function rowsOf(name: string, cites: boolean): ResultRow[] {
  return report.results
    .filter((r) => r.target === "naive")
    .map((r) => ({
      ...r,
      key: `${name}::${r.variant}::${r.question}`,
      target: name,
      observation: cites ? r.observation : { ...r.observation, citations: null },
      diagnosis: cites
        ? r.diagnosis
        : { ...r.diagnosis, stages: r.diagnosis.stages.map((s) => (s.stage === "citation" ? { ...s, status: "unobservable" as const } : s)) },
    }));
}

function overHttp(name: string, port: number, more: Record<string, unknown> = {}): TargetReport {
  const url = `http://127.0.0.1:${port}`;
  return { ...report.targets.naive!, spec: { name: "http", options: { url, timeout: 900 }, label: name }, describe: { name: "http", url, ...more } };
}

const pair = (a: string, b: string, p: number): Comparison => ({ a, b, paired_tests: 18, only_a_passed: 1, only_b_passed: 2, mcnemar_p: p });
const four: Report = {
  ...report,
  targets: {
    reference: report.targets.reference!,
    naive: report.targets.naive!,
    grounded: { ...report.targets.naive!, spec: { name: "grounded", options: {} } },
    [LANGCHAIN]: overHttp(LANGCHAIN, 8001, { detail: "A tutorial with a language model.", recorded: "2026-12-26" }),
    [LLAMAINDEX]: overHttp(LLAMAINDEX, 8002),
  },
  results: [
    ...report.results.filter((r) => r.target === "reference"),
    ...rowsOf("naive", true),
    ...rowsOf("grounded", true),
    ...rowsOf(LANGCHAIN, false),
    ...rowsOf(LLAMAINDEX, false),
  ],
  comparisons: [
    pair("reference", "naive", 0.0001),
    pair("naive", "grounded", 0.4),
    pair("naive", LANGCHAIN, 0.01),
    pair("naive", LLAMAINDEX, 0.2),
    pair("grounded", LANGCHAIN, 0.3),
    pair("grounded", LLAMAINDEX, 1),
    pair(LANGCHAIN, LLAMAINDEX, 0.05),
  ],
};

const catalog: Info = {
  version: "test",
  families: [],
  targets: defaultTargets,
  suites: [suiteInfo(report)],
};

function backend(kind: "browser" | "local"): Backend {
  return {
    kind,
    label: "Test runner",
    info: async () => catalog,
    run: async () => four,
    cancel: async () => undefined,
    replay: async () => ({ reproduced: true, documents_identical: true, differences: [] }),
    shrink: async () => ({ case: {}, blocks: [1, 1], documents: [1, 1], minimal: true }),
    checkHttp: async () => ({ reachable: true, status: 200, extracted: false, detail: "" }),
    onStage: () => () => undefined, // of the browser runner
  } as Backend;
}

async function show(path: string[], shown: Report = four, runner: Backend | null = null): Promise<HTMLElement> {
  const run: RunEntry = { id: "r", label: "Run", source: "file", createdAt: null, durationMs: null, request: null, report: shown, saved: false };
  await act(async () => navigate(path));
  render(<App backend={runner} initialRuns={[run]} />);
  await screen.findByRole("heading", { level: 1 });
  return document.querySelector("main")!;
}

describe("four systems on the overview", () => {
  it("names the pairs that the test separates in one sentence", async () => {
    const main = await show(["overview"]);
    expect(main).toHaveTextContent(
      "The exact McNemar test separates 1 of the 6 pairs (p < 0.05, not adjusted for several tests): Naive baseline vs LangChain example. All pairs",
    );
    expect(main).not.toHaveTextContent("this run does not separate them");
  });

  it("says when no pair is separated", async () => {
    const main = await show(["overview"], { ...four, comparisons: four.comparisons.map((c) => ({ ...c, mcnemar_p: 0.5 })) });
    expect(main).toHaveTextContent("separates none of the 6 pairs (p < 0.05, not adjusted for several tests). All pairs");
  });

  it("says that a system without citations passes with the answer alone", async () => {
    expect(await show(["overview"])).toHaveTextContent("LangChain example and LlamaIndex example do not cite pages: a right answer is enough to pass there");
  });

  it("leaves the note out when all systems cite, and lists up to three pairs one by one", async () => {
    const names = new Set(["reference", "naive", "grounded"]);
    const main = await show(["overview"], {
      ...four,
      targets: Object.fromEntries(Object.entries(four.targets).filter(([name]) => names.has(name))),
      results: four.results.filter((r) => names.has(r.target)),
      comparisons: four.comparisons.filter((c) => names.has(c.a) && names.has(c.b)),
    });
    expect(main).not.toHaveTextContent("cite pages:");
    expect(main).toHaveTextContent("Naive baseline vs GroundedAI (legacy): exact McNemar p = 0.400 (this run does not separate them).");
  });
});

describe("the reports page", () => {
  it("compares the systems with each other, not with the control", async () => {
    const main = await show(["reports"]);
    const pairs = within(main).getByRole("heading", { name: "Paired comparisons" }).nextElementSibling!;
    expect(pairs.querySelectorAll("li")).toHaveLength(6);
    expect(pairs).not.toHaveTextContent("Reference control");
  });
});

describe("the AI systems page", () => {
  it("lists the systems of the shown run that DocStress does not come with", async () => {
    const main = await show(["systems"], four, backend("local"));
    const group = await waitFor(() => within(main).getByRole("region", { name: "Other systems in the shown run" }));
    const [first, second] = within(group).getAllByRole("article");
    expect(first).toHaveTextContent(/LangChain example.*external.*A tutorial with a language model\..*✕ Citation.*recorded on 2026-12-26.*of 18 tests passed/);
    expect(second).toHaveTextContent(/LlamaIndex example.*Tested over HTTP at http:\/\/127\.0\.0\.1:8002\..*from its own server/);
    expect(within(group).queryByText("Naive baseline")).toBeNull();
    // One of the two was recorded for the study, so its results are one click away.
    expect(within(group).getByRole("link", { name: "results of the study" })).toHaveAttribute("href", expect.stringMatching(/EXTERNAL_SYSTEMS\.md$/));
  });

  it("has no such group when every system is built in", async () => {
    const main = await show(["systems"], report, backend("local"));
    await waitFor(() => expect(main).toHaveTextContent("Systems under test"));
    expect(main).not.toHaveTextContent("Other systems in the shown run");
  });
});

describe("a failure of a system behind HTTP", () => {
  const failure = failuresOf(four).find((f) => f.row.target === LANGCHAIN)!;

  it("cannot be replayed in the browser, and the page says how to do it", async () => {
    const main = await show(["failures", "r", failure.id], four, backend("browser"));
    expect(within(main).queryByRole("button", { name: "Replay" })).toBeNull();
    expect(within(main).queryByRole("button", { name: "Shrink" })).toBeNull();
    expect(main).toHaveTextContent("Start it at http://127.0.0.1:8001, download the case and replay it with the command below.");
    // The file name has a space, so a shell needs the quotes.
    expect(main).toHaveTextContent(/docstress replay "LangChain example__\S+\.json"/);
  });

  it("can be replayed in the local app", async () => {
    const main = await show(["failures", "r", failure.id], four, backend("local"));
    expect(within(main).getByRole("button", { name: "Replay" })).toBeEnabled();
    expect(main).toHaveTextContent("Not replayed in this session. Use Replay above.");
  });
});

describe("a failure that was shrunk", () => {
  const failure = failuresOf(four).find((f) => f.row.target === "naive")!;

  it.each([
    [true, "Minimal case downloaded", "Without any one of these blocks, the failure is gone or a different one."],
    [false, "Smaller case downloaded", "The search stopped at its limit; a smaller case may exist."],
  ])("says whether the case is as small as it gets: %s", async (minimal, title, sentence) => {
    const files: string[] = [];
    // jsdom has neither object URLs nor downloads.
    Object.assign(URL, { createObjectURL: () => "blob:case", revokeObjectURL: () => undefined });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      files.push(this.download);
    });
    const runner: Backend = { ...backend("local"), shrink: async () => ({ case: {}, blocks: [12, 2], documents: [2, 1], minimal }) };
    const main = await show(["failures", "r", failure.id], four, runner);
    fireEvent.click(within(main).getByRole("button", { name: "Shrink" }));
    expect(await screen.findByText(title)).toBeInTheDocument();
    expect(screen.getByText("Reduced from 2 documents and 12 blocks to 1 document and 2 blocks.")).toBeInTheDocument();
    expect(main).toHaveTextContent(`Shrunk to 1 document and 2 blocks (from 2 and 12). ${sentence}`);
    expect(files).toEqual([expect.stringMatching(/^naive__.+\.min\.json$/)]);
    click.mockRestore();
  });
});

describe("a target whose packages are not installed", () => {
  const alone: Info = { ...catalog, targets: catalog.targets.map((t) => ({ ...t, installed: t.name !== "grounded" })) };
  const asked: RunRequest[] = [];
  const local: Backend = {
    ...backend("local"),
    info: async () => alone,
    run: async (request: RunRequest) => {
      asked.push(request);
      return four;
    },
  };

  it("is not offered for a run, and no run asks for it", async () => {
    const main = await show(["runs"], four, local);
    expect(await within(main).findByRole("checkbox", { name: /Naive baseline/ })).toBeChecked();
    expect(within(main).queryByRole("checkbox", { name: /GroundedAI/ })).toBeNull();
    fireEvent.click(within(main).getByRole("button", { name: "Run tests" }));
    await waitFor(() => expect(asked.at(-1)?.targets).toEqual(["naive", "reference"]));
  });

  it("is left out of the quick run", async () => {
    const main = await show(["overview"], four, local);
    const button = await within(main).findByRole("button", { name: "Run the quick test" });
    await waitFor(() => expect(button).toBeEnabled());
    asked.length = 0;
    fireEvent.click(button);
    await waitFor(() => expect(asked.at(-1)?.targets).toEqual(["naive", "reference"]));
  });

  it("says how to install it", async () => {
    const main = await show(["systems"], four, local);
    expect(await within(main).findByText(/not installed here/)).toHaveTextContent('pip install -e "backend[grounded]"');
  });
});

describe("a line chart", () => {
  const values = (n: number) => Array.from({ length: n }, () => wilson(1, 2));
  const texts = () => [...document.querySelectorAll("svg text.ds-tick[text-anchor=middle]")].map((t) => t.textContent);

  it("names its lines at their ends where there is room", () => {
    render(<LineChart caption="c" xLabels={["a", "b"]} series={[{ target: "naive", values: values(2) }]} />);
    expect(document.querySelectorAll(".ds-end-label")).toHaveLength(1);
    expect(screen.queryByRole("list", { name: "Legend" })).toBeNull();
    expect(texts()).toEqual(["a", "b"]);
  });

  it("uses a legend for long names, and only labels that fit below the axis", () => {
    const dates = Array.from({ length: 12 }, (_, i) => `Dec ${i + 10}, 09:41 PM`);
    const names = ["naive", "A system with a rather long name"];
    render(<LineChart caption="c" xLabels={dates} series={names.map((target) => ({ target, values: values(12) }))} />);
    expect(document.querySelectorAll(".ds-end-label")).toHaveLength(0);
    expect(screen.getByRole("list", { name: "Legend" })).toHaveTextContent("Naive baselineA system with a rather long name");
    const shown = texts();
    expect(shown.length).toBeGreaterThan(1);
    expect(shown.length * 108).toBeLessThan(560); // 16 characters of about 6 px, and a gap
    expect(shown.at(-1)).toBe(dates.at(-1)); // the newest
  });

  it("shows every line where values coincide", () => {
    const series = [
      { target: "LangChain example", values: [wilson(9, 9), wilson(9, 9), wilson(8, 9)] },
      { target: "LlamaIndex example", values: [wilson(9, 9), wilson(9, 9), wilson(7, 9)] },
      { target: "naive", values: [wilson(6, 9), wilson(5, 9), wilson(6, 9)] },
    ];
    render(<LineChart caption="c" xLabels={["a", "b", "c"]} series={series} />);
    const lines = [...document.querySelectorAll("svg line:not([class])")];
    expect(lines).toHaveLength(6);
    const dashes = lines.map((l) => [l.getAttribute("stroke-dasharray"), l.getAttribute("stroke-dashoffset")]);
    // Together from a to b: the same dashes, one after the other. Apart from b to c: solid.
    expect(dashes).toEqual([["10 10", "20"], [null, null], ["10 10", "10"], [null, null], [null, null], [null, null]]);
    const radius = [...document.querySelectorAll("svg circle")].map((c) => Number(c.getAttribute("r")));
    expect(radius).toEqual([7, 7, 4, 4, 4, 4, 4, 4, 4]); // the lower point is a ring around the upper one
  });
});
