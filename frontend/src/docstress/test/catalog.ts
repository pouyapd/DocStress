import type { SuiteInfo, SuiteSource, TargetInfo } from "../backend";
import type { Report } from "../types";

const builtIn = (name: string, label: string, kind: TargetInfo["kind"]): TargetInfo => ({
  name,
  label,
  description: "",
  kind,
  stages: ["extraction", "retrieval", "answer", "citation"],
  runs_in: ["cli", "local", "browser"],
  detail: "",
});

/** The catalog entries of the targets that a run uses by default. */
export const defaultTargets = [
  builtIn("grounded", "GroundedAI (legacy)", "system"),
  builtIn("naive", "Naive baseline", "baseline"),
  builtIn("reference", "Reference control", "control"),
];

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
    facts: source.facts.map((f) => {
      const value = report.suite.facts[f.id]!.value;
      const alternative = value.replace(String(f.value.number), String(f.alternative.number));
      return { id: f.id, label: f.label, value, alternative, document: f.document };
    }),
    questions: source.questions.length,
    variants: {},
    variants_by_fact: {},
    source,
  };
}
