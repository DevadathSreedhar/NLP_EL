import React from "react";
import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";

export const WordCardDrawer: React.FC = () => {
  const { wordCardToken, configHash, openWordCard } = useAppStore();

  const { data, isLoading } = useQuery({
    queryKey: ["wordCard", wordCardToken, configHash],
    queryFn: () => api.getWordCard(wordCardToken!, configHash),
    enabled: Boolean(wordCardToken),
  });

  if (!wordCardToken) return null;

  return (
    <div className="fixed inset-y-0 right-0 z-50 w-full max-w-md bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl overflow-y-auto p-5">
      <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-3 mb-4">
        <div>
          <span className="text-xs uppercase text-indigo-500 font-semibold">Word Card</span>
          <h2 lang="kn" className="text-2xl font-bold text-slate-900 dark:text-white mt-0.5">
            {wordCardToken}
          </h2>
        </div>
        <button
          type="button"
          onClick={() => openWordCard(null)}
          aria-label="Close word card"
          className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {isLoading || !data ? (
        <div className="text-sm text-slate-400">Loading word profile…</div>
      ) : (
        <div className="space-y-4 text-sm">
          <div className="grid grid-cols-3 gap-2">
            <div className="p-2.5 rounded-lg bg-slate-100 dark:bg-slate-800">
              <div className="text-xs text-slate-500 dark:text-slate-400">Frequency</div>
              <div className="font-semibold text-base">{Number(data.freq).toLocaleString()}</div>
            </div>
            <div className="p-2.5 rounded-lg bg-slate-100 dark:bg-slate-800">
              <div className="text-xs text-slate-500 dark:text-slate-400">Rank</div>
              <div className="font-semibold text-base">{data.rank ?? "—"}</div>
            </div>
            <div className="p-2.5 rounded-lg bg-slate-100 dark:bg-slate-800">
              <div className="text-xs text-slate-500 dark:text-slate-400">Script</div>
              <div className="font-semibold text-xs mt-1">{data.script_class}</div>
            </div>
          </div>

          <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-800">
            <div className="text-xs font-semibold text-slate-500 uppercase mb-2">
              Orthographic Segmentation
            </div>
            <div className="flex flex-wrap gap-1.5 mb-2">
              {(data.akshara_breakdown?.aksharas ?? []).map((ak: string, i: number) => (
                <span
                  key={i}
                  lang="kn"
                  className="px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30"
                >
                  {ak}
                </span>
              ))}
            </div>
            <div className="text-xs text-slate-400">
              Aksharas: {data.akshara_breakdown?.metrics?.aksharas} · Graphemes:{" "}
              {data.akshara_breakdown?.metrics?.graphemes} · Codepoints:{" "}
              {data.akshara_breakdown?.metrics?.codepoints}
            </div>
          </div>

          <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-800">
            <div className="text-xs font-semibold text-slate-500 uppercase mb-2">
              Heuristic Morphology
            </div>
            <div lang="kn" className="text-sm">
              Stem: <span className="font-semibold text-emerald-400">{data.morphology?.stem}</span>
              {data.morphology?.suffixes?.length > 0 && (
                <span className="text-slate-400"> + {data.morphology.suffixes.join(" + ")}</span>
              )}
            </div>
          </div>

          <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-800">
            <div className="text-xs font-semibold text-slate-500 uppercase mb-2">
              Per-Domain Relative Frequency (per 1M)
            </div>
            <div className="space-y-1">
              {Object.entries(data.per_domain ?? {}).map(([dom, info]: [string, any]) => (
                <div key={dom} className="flex justify-between text-xs">
                  <span className="font-mono">{dom}</span>
                  <span>
                    {Number(info.freq).toLocaleString()} ({info.rel_freq_per_million}/M)
                  </span>
                </div>
              ))}
            </div>
          </div>

          {data.top_neighbors?.length > 0 && (
            <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-800">
              <div className="text-xs font-semibold text-slate-500 uppercase mb-2">
                Top Co-occurring Neighbors (w=5)
              </div>
              <div className="flex flex-wrap gap-1.5">
                {data.top_neighbors.map((nb: any) => (
                  <button
                    key={nb.token}
                    type="button"
                    lang="kn"
                    onClick={() => openWordCard(nb.token)}
                    className="px-2 py-0.5 rounded text-xs bg-slate-100 dark:bg-slate-800 hover:bg-indigo-600 hover:text-white"
                  >
                    {nb.token} ({nb.cooc})
                  </button>
                ))}
              </div>
            </div>
          )}

          {data.kwic_sample?.length > 0 && (
            <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-800">
              <div className="text-xs font-semibold text-slate-500 uppercase mb-2">
                KWIC Concordance Sample
              </div>
              <div className="space-y-2 text-xs">
                {data.kwic_sample.map((k: any, idx: number) => (
                  <div key={idx} lang="kn" className="p-1.5 rounded bg-slate-100 dark:bg-slate-800/70">
                    <span className="text-slate-400">{k.left} </span>
                    <span className="font-bold text-amber-400">{k.match}</span>
                    <span className="text-slate-400"> {k.right}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
