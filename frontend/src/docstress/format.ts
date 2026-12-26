import type { Rate, Stage } from "./types";

/** A share in whole percent. "0%" and "100%" are kept for exactly none and exactly all. */
export function pct(value: number | null | undefined): string {
  if (value === null || value === undefined) return "–";
  const rounded = Math.round(value * 100);
  if (rounded >= 100 && value < 1) return ">99%";
  if (rounded <= 0 && value > 0) return "<1%";
  return `${rounded}%`;
}

/** The two bounds of an interval, rounded to whole percent. */
export function interval(ci95: [number, number]): string {
  return `${Math.round(ci95[0] * 100)}%–${Math.round(ci95[1] * 100)}%`;
}

export function rateText(rate: Rate): string {
  if (!rate.n || !rate.ci95) return "no tests";
  return `${pct(rate.rate)} (${rate.k}/${rate.n}; 95% CI ${interval(rate.ci95)})`;
}

export const STAGE_LABEL: Record<Stage, string> = {
  extraction: "Extraction",
  retrieval: "Retrieval",
  answer: "Answer",
  citation: "Citation",
};

export const STAGE_LETTER: Record<Stage, string> = {
  extraction: "E",
  retrieval: "R",
  answer: "A",
  citation: "C",
};

export function download(name: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function caseFileName(key: string): string {
  return `${key.replaceAll("::", "__").replaceAll("/", "_")}.json`;
}

/** "1 document", "3 documents". Give the plural when it is not the noun plus "s". */
export function count(n: number, noun: string, plural = `${noun}s`): string {
  return `${n} ${n === 1 ? noun : plural}`;
}

/** "1 of 4 failures starts", "3 of 4 failures start", "1 of 1 failure starts". */
export function failuresStarting(n: number, total: number): string {
  return `${n} of ${count(total, "failure")} ${n === 1 ? "starts" : "start"}`;
}

/** "a", "a and b", "a, b and c". */
export function andList(items: (string | number)[]): string {
  return items.length < 2 ? `${items[0] ?? ""}` : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`;
}

/** "page 2", "pages 1 and 2", "pages 1, 2 and 3". */
export function pageList(pages: number[]): string {
  return pages.length < 2 ? `page ${pages[0] ?? "?"}` : `pages ${andList(pages)}`;
}

/** Save text (CSV, Markdown) as a file. */
export function downloadText(name: string, text: string, type = "text/plain") {
  const blob = new Blob([text], { type: `${type};charset=utf-8` });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
