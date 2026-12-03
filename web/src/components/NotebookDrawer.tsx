import React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";

export const NotebookDrawer: React.FC = () => {
  const { notebookDrawerOpen, pendingPinContext, configHash, setNotebookDrawerOpen } = useAppStore();
  const qc = useQueryClient();

  const [title, setTitle] = React.useState("");
  const [observation, setObservation] = React.useState("");
  const [inference, setInference] = React.useState("");
  const [rubricStep, setRubricStep] = React.useState("");

  React.useEffect(() => {
    if (pendingPinContext) {
      setTitle(pendingPinContext.title);
    }
  }, [pendingPinContext]);

  const createMut = useMutation({
    mutationFn: () =>
      api.createNotebook({
        view: pendingPinContext?.view ?? "M1",
        title: title || "Observation Note",
        params: pendingPinContext?.params ?? {},
        config_hash: configHash,
        observation,
        inference,
        rubric_step: rubricStep || null,
        tags: [pendingPinContext?.view ?? "M1"],
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notebook"] });
      setObservation("");
      setInference("");
      setNotebookDrawerOpen(false, null);
    },
  });

  if (!notebookDrawerOpen) return null;

  return (
    <div className="fixed inset-y-0 right-0 z-40 w-full max-w-md bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl p-5 overflow-y-auto">
      <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-3 mb-4">
        <div>
          <span className="text-xs uppercase text-indigo-500 font-semibold">Lab Notebook</span>
          <h2 className="text-lg font-bold">Record Observation & Inference</h2>
        </div>
        <button
          type="button"
          onClick={() => setNotebookDrawerOpen(false, null)}
          className="p-1.5 rounded hover:bg-slate-800"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <div className="space-y-3 text-sm">
        <div>
          <label className="block text-xs text-slate-400 mb-1">Entry Title</label>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-700"
            placeholder="e.g., Impact of S6 script filter on TTR"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Assignment Rubric Step (1-10)</label>
          <select
            value={rubricStep}
            onChange={(e) => setRubricStep(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-700"
          >
            <option value="">(Unassigned)</option>
            {Array.from({ length: 10 }, (_, i) => (
              <option key={i + 1} value={`step-${i + 1}`}>
                Step {i + 1}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Observation (What did you measure?)</label>
          <textarea
            lang="kn"
            rows={4}
            value={observation}
            onChange={(e) => setObservation(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-700"
            placeholder="Record observed numbers, deltas, and anomalies..."
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Inference (Why does this happen?)</label>
          <textarea
            lang="kn"
            rows={4}
            value={inference}
            onChange={(e) => setInference(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-700"
            placeholder="Explain linguistic or corpus-collection reasons..."
          />
        </div>
        <button
          type="button"
          onClick={() => createMut.mutate()}
          disabled={createMut.isPending}
          className="w-full py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold"
        >
          {createMut.isPending ? "Saving..." : "Save to Lab Notebook"}
        </button>
      </div>
    </div>
  );
};
