import { create } from "zustand";
import type { PipelineStagesMap, StageId } from "../api/client";

export type ModuleId =
  | "M0"
  | "M1"
  | "M2"
  | "M3"
  | "M4"
  | "M5"
  | "M6"
  | "M7"
  | "M8"
  | "M9"
  | "M10"
  | "M11"
  | "EXPORT";

export const DEFAULT_STAGES: PipelineStagesMap = {
  S0: { enabled: true, params: {} },
  S1: { enabled: true, params: { url_mode: "remove", email_mode: "remove", mention_mode: "remove" } },
  S2: { enabled: true, params: { form: "NFC", strip_controls: true, normalize_confusables: true } },
  S3: { enabled: true, params: { mode: "strip_redundant" } },
  S4: { enabled: true, params: { mode: "strip" } },
  S5: { enabled: true, params: { mode: "placeholder" } },
  S6: { enabled: true, params: { mode: "pure_kannada" } },
  S7: { enabled: true, params: { exact_line: true, near_doc: true, jaccard_threshold: 0.85 } },
  S8: { enabled: true, params: { min_kannada_ratio: 0.6, min_tokens: 3, max_repeated_ngram_ratio: 0.4 } },
  S9: { enabled: true, params: { hapax_threshold: 1, suggest_levenshtein: true } },
};

interface AppState {
  theme: "dark" | "light";
  activeModule: ModuleId;
  availableDomains: string[];
  selectedDomains: string[];
  activeDomain: string;
  sizeMatched: boolean;
  abCompare: boolean;
  compareHash: string;
  stages: PipelineStagesMap;
  configHash: string;
  presetName: string;
  wordCardToken: string | null;
  notebookDrawerOpen: boolean;
  pendingPinContext: { view: string; title: string; params: Record<string, unknown> } | null;

  setTheme: (theme: "dark" | "light") => void;
  setActiveModule: (m: ModuleId) => void;
  setAvailableDomains: (domains: string[]) => void;
  toggleDomain: (dom: string) => void;
  setActiveDomain: (dom: string) => void;
  setSizeMatched: (v: boolean) => void;
  setAbCompare: (v: boolean) => void;
  setCompareHash: (h: string) => void;
  setStages: (stages: PipelineStagesMap, hash: string, presetName?: string) => void;
  toggleStage: (sid: StageId) => void;
  updateStageParam: (sid: StageId, key: string, value: unknown) => void;
  setConfigHash: (h: string) => void;
  openWordCard: (token: string | null) => void;
  setNotebookDrawerOpen: (open: boolean, pinCtx?: { view: string; title: string; params: Record<string, unknown> } | null) => void;
  buildPermalink: () => string;
}

export const useAppStore = create<AppState>((set, get) => ({
  theme: "dark",
  activeModule: "M1",
  availableDomains: ["wiki", "web", "lit", "news"],
  selectedDomains: ["wiki", "web", "lit", "news"],
  activeDomain: "all",
  sizeMatched: true,
  abCompare: false,
  compareHash: "",
  stages: DEFAULT_STAGES,
  configHash: "",
  presetName: "standard",
  wordCardToken: null,
  notebookDrawerOpen: false,
  pendingPinContext: null,

  setTheme: (theme) => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    set({ theme });
  },
  setActiveModule: (activeModule) => set({ activeModule }),
  setAvailableDomains: (domains) =>
    set((st) => ({
      availableDomains: domains,
      selectedDomains: domains.length > 0 ? domains : st.selectedDomains,
    })),
  toggleDomain: (dom) =>
    set((st) => {
      const exists = st.selectedDomains.includes(dom);
      const next = exists
        ? st.selectedDomains.filter((d) => d !== dom)
        : [...st.selectedDomains, dom];
      return { selectedDomains: next.length > 0 ? next : [dom] };
    }),
  setActiveDomain: (activeDomain) => set({ activeDomain }),
  setSizeMatched: (sizeMatched) => set({ sizeMatched }),
  setAbCompare: (abCompare) => set({ abCompare }),
  setCompareHash: (compareHash) => set({ compareHash }),
  setStages: (stages, configHash, presetName = "custom") =>
    set({ stages, configHash, presetName }),
  toggleStage: (sid) =>
    set((st) => {
      if (sid === "S0") return st;
      const next = {
        ...st.stages,
        [sid]: { ...st.stages[sid], enabled: !st.stages[sid].enabled },
      };
      return { stages: next, presetName: "custom" };
    }),
  updateStageParam: (sid, key, value) =>
    set((st) => ({
      stages: {
        ...st.stages,
        [sid]: {
          ...st.stages[sid],
          params: { ...st.stages[sid].params, [key]: value },
        },
      },
      presetName: "custom",
    })),
  setConfigHash: (configHash) => set({ configHash }),
  openWordCard: (wordCardToken) => set({ wordCardToken }),
  setNotebookDrawerOpen: (notebookDrawerOpen, pinCtx = null) =>
    set({ notebookDrawerOpen, pendingPinContext: pinCtx }),
  buildPermalink: () => {
    const st = get();
    const u = new URL(window.location.href);
    u.searchParams.set("view", st.activeModule);
    if (st.configHash) u.searchParams.set("hash", st.configHash);
    u.searchParams.set("domains", st.selectedDomains.join(","));
    u.searchParams.set("matched", String(st.sizeMatched));
    return u.toString();
  },
}));
