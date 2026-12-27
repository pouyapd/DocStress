/** The elapsed time of a run counts from its own start, however long the page was open before. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { App } from "../App";
import type { Backend } from "../backend";
import { navigate } from "../state/router";
import type { Report } from "../types";
import { defaultTargets, suiteInfo } from "./catalog";
import fixture from "./fixture-report.json";

const report = fixture as unknown as Report;
window.scrollTo = () => undefined;

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

const pass = (seconds: number) => act(async () => void (await vi.advanceTimersByTimeAsync(seconds * 1000)));
const elapsed = () => screen.getByText(/s elapsed/).textContent;

it("starts at zero on a page that was idle, and again for the next run", async () => {
  let finish: () => void = () => undefined;
  const backend: Backend = {
    kind: "local",
    label: "Test runner",
    info: async () => ({ version: "test", families: [], targets: defaultTargets, suites: [suiteInfo(report)] }),
    run: async (_request, progress) => {
      progress({ done: 3, total: 9, last: "original", tally: {} }); // before the clock's first tick
      await new Promise<void>((resolve) => (finish = resolve));
      return report;
    },
    cancel: async () => undefined,
    replay: async () => ({ reproduced: true, documents_identical: true, differences: [] }),
    shrink: async () => ({ case: {}, blocks: [1, 1], documents: [1, 1], minimal: true }),
    checkHttp: async () => ({ reachable: true, status: 200, extracted: false, detail: "" }),
  };
  render(<App backend={backend} initialRuns={[]} />);
  await act(async () => navigate(["runs"]));

  for (const idle of [7, 60]) {
    await pass(idle);
    fireEvent.click(screen.getByRole("button", { name: "Run tests" }));
    await pass(0);
    // The defect: "-7 s elapsed · about 1 s left", from a clock that stands still between runs.
    expect(elapsed()).toBe("0 s elapsed");
    await pass(1);
    expect(elapsed()).toBe("1 s elapsed · about 2 s left");
    await pass(2);
    expect(elapsed()).toBe("3 s elapsed · about 6 s left");
    await act(async () => finish());
    await pass(0);
    expect(elapsed()).toBe("3 s elapsed");
  }
});
