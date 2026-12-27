/** The stylesheet. No other test here sees a damaged rule, because jsdom draws nothing. */
import { describe, expect, it } from "vitest";

import css from "../docstress.css?raw";

const code = Object.values(import.meta.glob<string>(["../**/*.{ts,tsx}", "!./**"], { query: "?raw", import: "default", eager: true })).join("\n");

/** Rules outside of media queries: [selector, property, value], in their order. */
function declarations(): [string, string, string][] {
  const style = document.createElement("style");
  style.textContent = css;
  document.head.append(style);
  const found: [string, string, string][] = [];
  for (const rule of style.sheet!.cssRules) {
    if (!(rule instanceof CSSStyleRule)) continue;
    for (const property of rule.style) found.push([rule.selectorText, property, rule.style.getPropertyValue(property)]);
  }
  style.remove();
  return found;
}

describe("the stylesheet", () => {
  it("has no two rules for the same elements that contradict each other", () => {
    const all = declarations();
    expect(all.length).toBeGreaterThan(1000);
    const first = new Map<string, string>();
    const twice = all.filter(([selector, property, value]) => {
      const before = first.get(`${selector} { ${property} }`);
      first.set(`${selector} { ${property} }`, value);
      return before !== undefined && before !== value;
    });
    expect(twice).toEqual([]);
  });

  it("has no class that nothing uses", () => {
    const built = [...code.matchAll(/(ds-[a-z-]+-)\$\{/g)].map((m) => m[1]!);
    const classes = new Set([...css.matchAll(/\.(ds-[\w-]+)/g)].map((m) => m[1]!));
    expect(classes.size).toBeGreaterThan(200);
    expect([...classes].filter((c) => !code.includes(c) && !built.some((start) => c.startsWith(start)))).toEqual([]);
  });
});
