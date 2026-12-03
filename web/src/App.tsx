import React from "react";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { BookOpen, GitCompare, Moon, Pin, Sun } from "lucide-react";
import { api, type StageId } from "./api/client";
import { MODULE_REGISTRY } from "./modules/registry";
import { M0Audit } from "./modules/M0Audit";
import { M1Pipeline } from "./modules/M1Pipeline";
import { M2Coverage } from "./modules/M2Coverage";
import { M3ZipfHeaps } from "./modules/M3ZipfHeaps";
import { M4Compare } from "./modules/M4Compare";
import { M5Morphology } from "./modules/M5Morphology";
import { M6Segment } from "./modules/M6Segment";
import { M7Lengths } from "./modules/M7Lengths";
import { M8Kwic } from "./modules/M8Kwic";
import { M9Script } from "./modules/M9Script";
import { M10Notebook } from "./modules/M10Notebook";
import { NotebookDrawer } from "./components/NotebookDrawer";
import { WordCardDrawer } from "./components/WordCardDrawer";
import { useAppStore } from "./store/useAppStore";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 1 } },
});

const STAGE_IDS: StageId[] = ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"];

const Shell: React.FC = () => {
  const {
    theme,
    activeModule,
    availableDomains,
    selectedDomains,
    sizeMatched,
    abCompare,
    stages,
    configHash,
    setTheme,
    setActiveModule,
    setAvailableDomains,
    toggleDomain,
    setSizeMatched,
    setAbCompare,
    setNotebookDrawerOpen,
  } = useAppStore();

  const metaQ = useQuery({ queryKey: ["meta"], queryFn: () => api.getMeta() });

  React.useEffect(() => {
    if (metaQ.data?.domains?.length) {
      setAvailableDomains(metaQ.data.domains);
    }
  }, [metaQ.data, setAvailableDomains]);

  const activeHash = configHash || metaQ.data?.default_config_hash || "pending";

  const renderModule = () => {
    switch (activeModule) {
      case "M0":
        return <M0Audit />;
      case "M1":
        return <M1Pipeline />;
      case "M2":
        return <M2Coverage />;
      case "M3":
        return <M3ZipfHeaps />;
      case "M4":
        return <M4Compare />;
      case "M5":
        return <M5Morphology />;
      case "M6":
        return <M6Segment />;
      case "M7":
        return <M7Lengths />;
      case "M8":
        return <M8Kwic />;
      case "M9":
        return <M9Script />;
      case "M10":
        return <M10Notebook />;
      default: {
        const mod = MODULE_REGISTRY.find((m) => m.id === activeModule);
        return (
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center">
            <h2 className="text-lg font-semibold">{mod?.label}</h2>
            <p className="text-sm text-slate-400 mt-1">{mod?.description}</p>
            <p className="text-xs text-indigo-400 mt-3">
              Scheduled for upcoming milestone (M-G / M-H / M-I / M-J).
            </p>
          </div>
        );
      }
    }
  };

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      {/* Left-Rail Navigation */}
      <aside className="w-56 shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 flex flex-col">
        <div className="p-4 border-b border-slate-200 dark:border-slate-800">
          <div className="text-xs font-mono text-indigo-500 uppercase tracking-wider">NLP Phase 1</div>
          <h1 className="text-base font-bold leading-tight mt-0.5">
            Kannada Corpus Observatory
          </h1>
          <div lang="kn" className="text-xs text-slate-400 mt-0.5">
            ಕನ್ನಡ ಭಾಷಾ ಕಾರ್ಪಸ್ ವೀಕ್ಷಣಾಲಯ
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto p-2 space-y-1">
          {MODULE_REGISTRY.map((mod) => (
            <button
              key={mod.id}
              type="button"
              onClick={() => setActiveModule(mod.id)}
              className={`w-full text-left px-3 py-2 rounded-lg text-xs transition flex items-center justify-between ${
                activeModule === mod.id
                  ? "bg-indigo-600 text-white font-semibold"
                  : "hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300"
              }`}
            >
              <span>
                <span className="font-mono mr-1.5 opacity-75">{mod.id}</span>{" "}
                {mod.shortLabel}
              </span>
              {mod.phase === 2 && (
                <span className="text-[10px] px-1 rounded bg-slate-800 text-slate-400">P2</span>
              )}
            </button>
          ))}
        </nav>
      </aside>

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Persistent Top Bar */}
        <header className="sticky top-0 z-20 border-b border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 backdrop-blur px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
          {/* Active config chips + hash */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-800 text-emerald-400 border border-slate-700">
              #{activeHash.slice(0, 10)}
            </span>
            {STAGE_IDS.map((sid) => (
              <span
                key={sid}
                className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                  stages[sid].enabled
                    ? "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30"
                    : "bg-slate-800 text-slate-500 line-through"
                }`}
              >
                {sid}
              </span>
            ))}
          </div>

          {/* Domain Multi-Select + Toggles + Pin + Theme */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <div className="flex items-center gap-1 border border-slate-700 rounded-lg px-2 py-1">
              <span className="text-slate-400 mr-1">Domains:</span>
              {availableDomains.map((dom) => {
                const on = selectedDomains.includes(dom);
                return (
                  <button
                    key={dom}
                    type="button"
                    onClick={() => toggleDomain(dom)}
                    className={`px-1.5 py-0.5 rounded font-mono text-[11px] ${
                      on ? "bg-indigo-600 text-white" : "bg-slate-800 text-slate-400"
                    }`}
                  >
                    {dom}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={() => setSizeMatched(!sizeMatched)}
              className={`px-2 py-1 rounded-lg border text-xs ${
                sizeMatched
                  ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
                  : "border-slate-700 text-slate-400"
              }`}
            >
              {sizeMatched ? "Size-Matched" : "Raw-Size"}
            </button>

            <button
              type="button"
              onClick={() => setAbCompare(!abCompare)}
              className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg border text-xs ${
                abCompare
                  ? "border-amber-500/50 bg-amber-500/15 text-amber-300"
                  : "border-slate-700 text-slate-300"
              }`}
            >
              <GitCompare className="w-3.5 h-3.5" /> A/B
            </button>

            <button
              type="button"
              onClick={() =>
                setNotebookDrawerOpen(true, {
                  view: activeModule,
                  title: `${activeModule} Snapshot`,
                  params: { domains: selectedDomains },
                })
              }
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-medium"
            >
              <Pin className="w-3.5 h-3.5" /> Pin to Notebook
            </button>

            <button
              type="button"
              onClick={() => setActiveModule("M10")}
              aria-label="Open Lab Notebook"
              className="p-1.5 rounded-lg border border-slate-700 hover:bg-slate-800"
            >
              <BookOpen className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              aria-label="Toggle theme"
              className="p-1.5 rounded-lg border border-slate-700 hover:bg-slate-800"
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </header>

        <main className="flex-1 p-5 overflow-y-auto">{renderModule()}</main>
      </div>

      <WordCardDrawer />
      <NotebookDrawer />
    </div>
  );
};

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Shell />
    </QueryClientProvider>
  );
}

export default App;
