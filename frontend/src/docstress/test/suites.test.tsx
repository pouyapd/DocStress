/** Several suites: each suite's sample is fetched when the suite is shown, and the run always belongs to the suite next to it. */
import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Saved runs arrive only when a test releases them, after the sample has loaded.
const storage = vi.hoisted(() => ({ release: null as null | ((runs: unknown[]) => void) }));
vi.mock("../state/storage", async (original) => ({
  ...(await original<typeof import("../state/storage")>()),
  loadRuns: () =>
    new Promise((resolve) => {
      storage.release = resolve;
    }),
}));

import { App } from "../App";
import type { Info, SuiteSource } from "../backend";
import { navigate } from "../state/router";
import type { Report } from "../types";
import { suiteInfo } from "./catalog";
import fixture from "./fixture-report.json";

window.scrollTo = () => undefined;

const arden = fixture as unknown as Report;
const kestrel = JSON.parse(JSON.stringify(fixture)) as Report;
const KESTREL = { id: "kestrel_sla", title: "Kestrel Cloud Storage service terms" };
kestrel.suite = { ...kestrel.suite, ...KESTREL };
kestrel.suite_source = { ...(kestrel.suite_source as SuiteSource), ...KESTREL };

const catalog: Info = { version: "test", families: [], targets: [], suites: [suiteInfo(arden), suiteInfo(kestrel)] };

let requested: string[] = [];

beforeEach(() => {
  requested = [];
  window.sessionStorage.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      requested.push(url);
      const body = url.endsWith("catalog.json")
        ? catalog
        : url.endsWith("arden_hx200.json")
          ? arden
          : url.endsWith("kestrel_sla.json")
            ? kestrel
            : null;
      return body
        ? new Response(JSON.stringify(body), { status: 200 })
        : new Response("not found", { status: 404 });
    }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function selects() {
  return {
    suite: screen.getByRole("combobox", { name: "Suite shown" }) as HTMLSelectElement,
    run: screen.getByRole("combobox", { name: "Run shown" }) as HTMLSelectElement,
  };
}

describe("several suites", () => {
  it("fetches only the sample of the suite on screen and switches run with the suite", async () => {
    await act(async () => navigate(["reports"]));
    render(<App backend={null} samplesUrl="/samples/" catalogUrl="/catalog.json" />);
    await waitFor(() => expect(selects().run.value).toBe("sample-arden_hx200"));
    expect(requested.filter((u) => u.startsWith("/samples/"))).toEqual(["/samples/arden_hx200.json"]);
    expect([...selects().suite.options].map((o) => o.value)).toEqual(["arden_hx200", "kestrel_sla"]);

    await act(async () => {
      selects().suite.value = "kestrel_sla";
      selects().suite.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await waitFor(() => expect(selects().run.value).toBe("sample-kestrel_sla"));
    // The run list holds only the runs of the chosen suite.
    expect([...selects().run.options].map((o) => o.value)).toEqual(["sample-kestrel_sla"]);
    expect(screen.getByRole("heading", { level: 1, name: "Reports" })).toBeTruthy();
    expect(document.body.textContent).toContain("Kestrel Cloud Storage service terms");
    expect(window.sessionStorage.getItem("docstress.suite")).toBe("kestrel_sla");
  });

  it("opens the suite of a sample named in a link", async () => {
    await act(async () => navigate(["failures"], { run: "sample-kestrel_sla" }));
    render(<App backend={null} samplesUrl="/samples/" catalogUrl="/catalog.json" />);
    await waitFor(() => expect(selects().suite.value).toBe("kestrel_sla"));
    await waitFor(() => expect(selects().run.value).toBe("sample-kestrel_sla"));
  });

  it("lists saved runs before the sample, even when they load after it", async () => {
    await act(async () => navigate(["runs"]));
    render(<App backend={null} samplesUrl="/samples/" catalogUrl="/catalog.json" />);
    await waitFor(() => expect(selects().run.value).toBe("sample-arden_hx200"));
    const saved = { id: "run-1", label: "Saved run", source: "browser", createdAt: "2026-12-01T10:00:00Z", durationMs: 1000, request: null, report: arden };
    await act(async () => storage.release?.([saved]));
    await waitFor(() => expect([...selects().run.options].map((o) => o.value)).toEqual(["run-1", "sample-arden_hx200"]));
  });

  it("keeps the suite after a reload", async () => {
    window.sessionStorage.setItem("docstress.suite", "kestrel_sla");
    await act(async () => navigate(["overview"]));
    render(<App backend={null} samplesUrl="/samples/" catalogUrl="/catalog.json" />);
    await waitFor(() => expect(selects().run.value).toBe("sample-kestrel_sla"));
    expect(requested).not.toContain("/samples/arden_hx200.json");
  });
});

describe("the contents of a suite", () => {
  it("writes the highlighted values with their full unit, as the documents and the facts table do", async () => {
    await act(async () => navigate(["suites", "arden_hx200"]));
    render(<App backend={null} samplesUrl="/samples/" catalogUrl="/catalog.json" />);
    await waitFor(() => expect(document.querySelectorAll("mark.ds-mark-fact")).toHaveLength(11));

    const marks = [...document.querySelectorAll("mark.ds-mark-fact")];
    const written = Object.values(arden.suite.facts).map((f) => f.value);
    expect(marks.map((m) => m.textContent).sort()).toEqual([...written].sort());
    // The defect: "12 month", "2000 h" and "40 C", the unit keys of the suite file.
    expect(written).toEqual(expect.arrayContaining(["12 months", "2000 hours", "40 °C"]));
    const title = (value: string) => marks.find((m) => m.textContent === value)?.getAttribute("title");
    expect(title("12 months")).toBe("Service interval: 12 months, alternative 18 months");
    expect(title("40 °C")).toBe("Maximum ambient temperature: 40 °C, alternative 45 °C");
  });
});
