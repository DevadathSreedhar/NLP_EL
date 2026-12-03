import React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";
import { ChartCard } from "../components/ChartCard";
import { PlotView } from "../components/PlotView";
import {
  AKSHARA_VS_GRAPHEME_NOTE,
  countAksharas,
  countCodepoints,
  countGraphemes,
  segmentAksharasKn,
  segmentGraphemesKn,
} from "../utils/akshara";

export const M5Morphology: React.FC = () => {
  const { configHash, openWordCard } = useAppStore();
  const [stemQuery, setStemQuery] = React.useState("ಮರ");
  const [explainWord, setExplainWord] = React.useState("ಸ್ವಾತಂತ್ರ್ಯ");

  const stemQ = useQuery({
    queryKey: ["morphStem", stemQuery, configHash],
    queryFn: () => api.getMorphStem(stemQuery, configHash),
    enabled: stemQuery.trim().length > 0,
  });

  const redQ = useQuery({
    queryKey: ["morphReduction", configHash],
    queryFn: () => api.getMorphReduction(configHash),
  });

  const units = (redQ.data?.units ?? []) as any[];
  const sufFreq = (redQ.data?.suffix_frequencies ?? []) as any[];
  const covCurves = (redQ.data?.coverage_curves ?? {}) as Record<string, any[]>;
  const stemItems = (stemQ.data?.items ?? []) as any[];
  const goldEval = redQ.data?.gold_eval;

  const akList = segmentAksharasKn(explainWord);
  const grList = segmentGraphemesKn(explainWord);

  return (
    <div className="space-y-5">
      {/* Root Explorer */}
      <ChartCard
        title="Root Explorer (Akshara-Aligned Trie + Sandhi Heuristic)"
        subtitle="Type a Kannada stem or inflected word to inspect surface forms grouped by stripped suffix"
        viewId="M5"
        csvRows={stemItems}
        csvFilename={`stem-${stemQuery}.csv`}
        actionsExtra={
          <input
            lang="kn"
            value={stemQuery}
            onChange={(e) => setStemQuery(e.target.value)}
            placeholder="Stem (e.g. ಮರ, ಕನ್ನಡ, ಬರೆ)…"
            className="px-2.5 py-1 rounded bg-slate-800 border border-slate-700 text-xs"
          />
        }
      >
        <div className="text-xs text-slate-400 mb-2">
          Resolved Stem:{" "}
          <strong lang="kn" className="text-emerald-400">
            {stemQ.data?.resolved_stem ?? stemQuery}
          </strong>{" "}
          · Surface Forms: <strong>{stemQ.data?.total_surface_forms ?? 0}</strong> · Tokens:{" "}
          <strong>{Number(stemQ.data?.total_tokens ?? 0).toLocaleString()}</strong>
          <span className="ml-2 px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">
            Heuristic (handles ವ/ಯ glides + lopa sandhi)
          </span>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="max-h-72 overflow-y-auto divide-y divide-slate-800 text-xs">
            {stemItems.map((it) => (
              <div key={it.word} className="py-1.5 flex items-center justify-between">
                <div>
                  <button
                    type="button"
                    lang="kn"
                    onClick={() => openWordCard(it.word)}
                    className="font-semibold text-indigo-300 hover:underline"
                  >
                    {it.word}
                  </button>
                  <span lang="kn" className="ml-2 text-slate-400">
                    [{it.suffix_chain}]
                  </span>
                </div>
                <span className="font-mono">{Number(it.freq).toLocaleString()}</span>
              </div>
            ))}
            {stemItems.length === 0 && (
              <div className="py-6 text-center text-slate-500">No matching surface forms found.</div>
            )}
          </div>

          <PlotView
            height={270}
            data={[
              {
                type: "bar",
                x: (stemQ.data?.by_suffix ?? []).slice(0, 12).map((s: any) => s.suffix),
                y: (stemQ.data?.by_suffix ?? []).slice(0, 12).map((s: any) => s.tokens),
                marker: { color: "#10b981" },
              },
            ]}
            layout={{ xaxis: { title: "Stripped Suffix" }, yaxis: { title: "Tokens" } }}
          />
        </div>
      </ChartCard>

      {/* Type Reduction & Coverage per Unit */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ChartCard
          title="Vocabulary Type Reduction by Morphological Unit"
          subtitle="Surface Words vs Heuristic Stem vs Morfessor vs SentencePiece"
          viewId="M5"
          csvRows={units}
          csvFilename="morph-type-reduction.csv"
        >
          <PlotView
            height={320}
            data={[
              {
                type: "bar",
                x: units.map((u) => u.unit),
                y: units.map((u) => u.types),
                marker: { color: "#6366f1" },
              },
            ]}
            layout={{ yaxis: { title: "Vocabulary Size (Types)" } }}
          />
        </ChartCard>

        <ChartCard
          title="Coverage Curves by Unit (Word vs Stem vs Morfessor)"
          viewId="M5"
        >
          <PlotView
            height={320}
            data={Object.entries(covCurves).map(([uname, pts]) => ({
              type: "scatter",
              mode: "lines",
              name: uname,
              x: pts.map((p) => p.rank),
              y: pts.map((p) => p.coverage_pct),
            }))}
            layout={{
              xaxis: { type: "log", title: "Rank (log)" },
              yaxis: { title: "Coverage (%)" },
            }}
          />
        </ChartCard>
      </div>

      {/* Suffix Frequencies + Gold Eval + Akshara Explainer */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-6">
          <ChartCard
            title="Top Stripped Suffixes & Gold Stemmer Accuracy"
            subtitle={
              goldEval
                ? `Gold accuracy: ${(Number(goldEval.accuracy) * 100).toFixed(1)}% (${goldEval.correct}/${goldEval.total})`
                : "Gold evaluation on stems_gold.jsonl"
            }
            viewId="M5"
            csvRows={sufFreq}
            csvFilename="suffix-frequencies.csv"
          >
            <div className="max-h-60 overflow-y-auto divide-y divide-slate-800 text-xs">
              {sufFreq.slice(0, 20).map((s) => (
                <div key={s.suffix} className="py-1.5 flex justify-between">
                  <span lang="kn" className="font-semibold text-amber-300">
                    -{s.suffix}
                  </span>
                  <span className="font-mono">{Number(s.tokens).toLocaleString()}</span>
                </div>
              ))}
            </div>
          </ChartCard>
        </div>

        <div className="lg:col-span-6">
          <ChartCard
            title="Akshara vs Grapheme vs Codepoint Explainer"
            subtitle={AKSHARA_VS_GRAPHEME_NOTE}
            viewId="M5"
          >
            <input
              lang="kn"
              value={explainWord}
              onChange={(e) => setExplainWord(e.target.value)}
              className="w-full px-3 py-1.5 rounded bg-slate-800 border border-slate-700 text-sm mb-3"
              placeholder="Type any Kannada word…"
            />
            <div className="space-y-2 text-xs">
              <div>
                <span className="text-slate-400">Aksharas ({countAksharas(explainWord)}): </span>
                <span className="inline-flex flex-wrap gap-1">
                  {akList.map((a, i) => (
                    <span key={i} lang="kn" className="px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300">
                      {a}
                    </span>
                  ))}
                </span>
              </div>
              <div>
                <span className="text-slate-400">
                  Intl.Segmenter Graphemes ({countGraphemes(explainWord)}):{" "}
                </span>
                <span className="inline-flex flex-wrap gap-1">
                  {grList.map((g, i) => (
                    <span key={i} lang="kn" className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300">
                      {g}
                    </span>
                  ))}
                </span>
              </div>
              <div className="text-slate-400">
                Codepoints (UTF-16 length): <strong>{countCodepoints(explainWord)}</strong>
              </div>
            </div>
          </ChartCard>
        </div>
      </div>
    </div>
  );
};
