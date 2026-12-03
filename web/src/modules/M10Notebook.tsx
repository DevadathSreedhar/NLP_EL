import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, FileText, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";

const RUBRIC_STEPS = [
  { id: "step-1", label: "1. Corpus Collection & Metadata" },
  { id: "step-2", label: "2. Format Audit (file/iconv/dos2unix)" },
  { id: "step-3", label: "3. Type-Token & Frequency Distribution" },
  { id: "step-4", label: "4. Coverage Analysis (10%–99%)" },
  { id: "step-5", label: "5. Iterative Cleaning & Before/After Deltas" },
  { id: "step-6", label: "6. Zipf & Heaps Observations + Sensitivity" },
  { id: "step-7", label: "7. Cross-Domain Contrast & Code-Mixing" },
  { id: "step-8", label: "8. Kannada Morphology & Sandhi Analysis" },
  { id: "step-9", label: "9. Sentence Segmentation Gold Eval" },
  { id: "step-10", label: "10. Word/Sentence Length & Phase-2 Handoff" },
];

export const M10Notebook: React.FC = () => {
  const { configHash, setNotebookDrawerOpen } = useAppStore();
  const qc = useQueryClient();
  const [reportMsg, setReportMsg] = React.useState("");

  const nbQ = useQuery({ queryKey: ["notebook"], queryFn: () => api.listNotebook() });
  const entries = (nbQ.data?.entries ?? []) as any[];

  const deleteMut = useMutation({
    mutationFn: (id: number) => api.deleteNotebook(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notebook"] }),
  });

  const updateMut = useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: Record<string, unknown> }) =>
      api.updateNotebook(id, patch),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notebook"] }),
  });

  const reportMut = useMutation({
    mutationFn: () => api.exportReport(configHash),
    onSuccess: (res) => {
      setReportMsg(res.ok ? `Report built at ${res.report_dir ?? "report/"}` : String(res.detail ?? "Done"));
    },
  });

  const coveredSteps = new Set(entries.map((e) => e.rubric_step).filter(Boolean));
  const pctComplete = Math.round((coveredSteps.size / RUBRIC_STEPS.length) * 100);

  const move = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= entries.length) return;
    const a = entries[idx];
    const b = entries[target];
    updateMut.mutate({ id: a.id, patch: { sort_order: b.sort_order } });
    updateMut.mutate({ id: b.id, patch: { sort_order: a.sort_order } });
  };

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-bold">Lab Notebook & Assignment Rubric Checklist</h2>
          <p className="text-xs text-slate-400">
            Evidence coverage: {coveredSteps.size} / {RUBRIC_STEPS.length} steps ({pctComplete}%)
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setNotebookDrawerOpen(true, { view: "M10", title: "Manual Note", params: {} })}
            className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium"
          >
            + New Entry
          </button>
          <button
            type="button"
            onClick={() => reportMut.mutate()}
            disabled={reportMut.isPending}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold"
          >
            <FileText className="w-4 h-4" />{" "}
            {reportMut.isPending ? "Building Report…" : "Export Report Bundle"}
          </button>
        </div>
      </div>

      {reportMsg && (
        <div className="p-3 rounded-lg bg-emerald-500/15 border border-emerald-500/40 text-xs text-emerald-300">
          {reportMsg}
        </div>
      )}

      {/* Rubric Checklist */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-2">
        {RUBRIC_STEPS.map((st) => {
          const done = coveredSteps.has(st.id);
          return (
            <div
              key={st.id}
              className={`p-2.5 rounded-lg border text-xs ${
                done
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-slate-800 bg-slate-900/50 text-slate-400"
              }`}
            >
              {done ? "✓ " : "○ "}
              {st.label}
            </div>
          );
        })}
      </div>

      {/* Notebook Entries */}
      <div className="space-y-3">
        {entries.length === 0 ? (
          <div className="rounded-xl border border-slate-800 p-8 text-center text-sm text-slate-400">
            No pinned entries yet. Click "Pin" on any chart or "+ New Entry" to record observations and inferences.
          </div>
        ) : (
          entries.map((e, idx) => (
            <div
              key={e.id}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300">
                    {e.view}
                  </span>
                  <strong className="text-sm">{e.title}</strong>
                  {e.rubric_step && (
                    <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300">
                      {e.rubric_step}
                    </span>
                  )}
                  <span className="font-mono text-[11px] text-slate-500">#{e.config_hash}</span>
                </div>
                <div className="flex items-center gap-1">
                  <button type="button" onClick={() => move(idx, -1)} className="p-1 rounded hover:bg-slate-800">
                    <ArrowUp className="w-3.5 h-3.5" />
                  </button>
                  <button type="button" onClick={() => move(idx, 1)} className="p-1 rounded hover:bg-slate-800">
                    <ArrowDown className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteMut.mutate(e.id)}
                    className="p-1 rounded hover:bg-rose-900/40 text-rose-400"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                <div className="p-2.5 rounded bg-slate-950/60">
                  <div className="text-[11px] text-slate-400 uppercase mb-1">Observation</div>
                  <p lang="kn">{e.observation || "(none)"}</p>
                </div>
                <div className="p-2.5 rounded bg-slate-950/60">
                  <div className="text-[11px] text-slate-400 uppercase mb-1">Inference</div>
                  <p lang="kn">{e.inference || "(none)"}</p>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
