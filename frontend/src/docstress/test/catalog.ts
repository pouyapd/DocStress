import type { SuiteInfo, SuiteSource } from "../backend";
import type { Report } from "../types";

/** The catalog entry the backend writes for a suite, rebuilt from a report's copy of the suite. */
export function suiteInfo(report: Report): SuiteInfo {
  const source = report.suite_source as SuiteSource;
  return {
    id: source.id,
    title: source.title,
    description: source.description,
    dataset: "fixture",
    documents: source.documents.map((d) => d.id),
    // The catalog holds the written form of a value ("12 months"), the suite file its unit key ("month").
    facts: source.facts.map((f) => ({ id: f.id, label: f.label, value: report.suite.facts[f.id]!.value, document: f.document })),
    questions: source.questions.length,
    variants: {},
    variants_by_fact: {},
    source,
  };
}
