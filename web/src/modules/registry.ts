import type { ModuleId } from "../store/useAppStore";

export interface ObservatoryModuleSpec {
  id: ModuleId;
  label: string;
  shortLabel: string;
  phase: 1 | 2;
  description: string;
  functional: boolean;
}

export const MODULE_REGISTRY: ObservatoryModuleSpec[] = [
  { id: "M0", label: "Data & Format Audit", shortLabel: "Audit", phase: 1, description: "Sources, file/iconv/dos2unix, manifest", functional: true },
  { id: "M1", label: "Cleaning Playground", shortLabel: "Pipeline", phase: 1, description: "S0–S9 DAG, waterfall, token diff", functional: true },
  { id: "M2", label: "Frequency & Coverage", shortLabel: "Coverage", phase: 1, description: "Type-token table & coverage curve", functional: true },
  { id: "M3", label: "Zipf & Heaps Lab", shortLabel: "Zipf/Heaps", phase: 1, description: "Power-law fits, brush, growth curve", functional: true },
  { id: "M4", label: "Domain Comparison", shortLabel: "Compare", phase: 1, description: "JSD, UpSet, Monroe log-odds", functional: true },
  { id: "M5", label: "Morphology Lens", shortLabel: "Morphology", phase: 1, description: "Root explorer, Morfessor, SPM", functional: true },
  { id: "M6", label: "Segmentation Arena", shortLabel: "Segment", phase: 1, description: "4 segmenters, annotation & kappa", functional: true },
  { id: "M7", label: "Lengths Lab", shortLabel: "Lengths", phase: 1, description: "Word & sentence distributions", functional: true },
  { id: "M8", label: "KWIC & Concordance", shortLabel: "KWIC", phase: 1, description: "Regex concordance & Word Card", functional: true },
  { id: "M9", label: "Script & Noise", shortLabel: "Script", phase: 1, description: "Unicode-block heatmap & noise", functional: true },
  { id: "M10", label: "Lab Notebook & Report", shortLabel: "Notebook", phase: 1, description: "Observations, rubric, report export", functional: true },
  { id: "M11", label: "Phase-2 Shell", shortLabel: "Phase 2", phase: 2, description: "Embeddings, LM, NER readiness", functional: false },
  { id: "EXPORT", label: "Export Panel", shortLabel: "Export", phase: 1, description: "Cleaned corpus, TSVs, Phase-2 zip", functional: true },
];
