import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { ChartCard } from "../components/ChartCard";
import { segmentGraphemesKn } from "../utils/akshara";

const SAMPLE_TEXT =
  "ಡಾ. ರಾಜ್‌ಕುಮಾರ್ ಕನ್ನಡ ಚಿತ್ರರಂಗದ ಮೇರು ನಟರಾಗಿದ್ದರು. ಎಸ್. ಎಲ್. ಭೈರಪ್ಪ ಅವರ ಕಾದಂಬರಿಗಳು ಪ್ರಸಿದ್ಧವಾಗಿವೆ. " +
  "ಇಂದು 12.05.2020 ರಂದು ತಾಪಮಾನವು 3.5 ಡಿಗ್ರಿ ಕುಸಿದಿದೆ! ನಿಮ್ಮ ಊರು ಯಾವುದು?";

export const M6Segment: React.FC = () => {
  const qc = useQueryClient();
  const [text, setText] = React.useState(SAMPLE_TEXT);
  const [mode, setMode] = React.useState<"arena" | "annotate" | "eval">("arena");
  const [annotator, setAnnotator] = React.useState("annotator_1");
  const [candIdx, setCandIdx] = React.useState(0);
  const [selectedBounds, setSelectedBounds] = React.useState<number[]>([]);

  const compareQ = useQuery({
    queryKey: ["segCompare", text],
    queryFn: () => api.compareSeg(text),
    enabled: mode === "arena" && text.trim().length > 0,
  });

  const sampleQ = useQuery({
    queryKey: ["segSample"],
    queryFn: () => api.getSegSample(),
  });

  const evalQ = useQuery({
    queryKey: ["segEval", annotator],
    queryFn: () => api.getSegEval(annotator, true),
  });

  const candidates = (sampleQ.data?.items ?? []) as any[];
  const currentCand = candidates[candIdx] ?? null;

  React.useEffect(() => {
    if (currentCand) {
      setSelectedBounds(currentCand.candidate_offsets ?? []);
    }
  }, [currentCand?.candidate_id]);

  const saveMut = useMutation({
    mutationFn: (adjudicated: boolean) =>
      api.saveSegAnnotation({
        candidate_id: currentCand.candidate_id,
        annotator,
        gold_offsets: selectedBounds,
        adjudicated,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["segEval"] });
      setCandIdx((i) => Math.min(candidates.length - 1, i + 1));
    },
  });

  const toggleBound = (pos: number) => {
    setSelectedBounds((prev) =>
      prev.includes(pos) ? prev.filter((x) => x !== pos) : [...prev, pos].sort((a, b) => a - b)
    );
  };

  const segmenters = (compareQ.data?.segmenters ?? {}) as Record<string, any>;
  const evalMetrics = (evalQ.data?.metrics ?? []) as any[];

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-2">
          {(["arena", "annotate", "eval"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className={`px-3 py-1 rounded-md font-medium capitalize ${
                mode === m ? "bg-indigo-600 text-white" : "bg-slate-800 text-slate-300"
              }`}
            >
              {m === "arena" ? "4-Segmenter Arena" : m === "annotate" ? "Annotation Mode" : "Gold Eval & Kappa"}
            </button>
          ))}
        </div>
        <div className="text-slate-400">
          Gold Candidates: <strong>{candidates.length}</strong> · Annotated:{" "}
          <strong>{evalQ.data?.annotations_count ?? 0}</strong> · Kappa:{" "}
          <strong>{evalQ.data?.kappa?.kappa ?? "—"}</strong>
        </div>
      </div>

      {mode === "arena" && (
        <div className="space-y-4">
          <ChartCard
            title="Parallel Sentence Segmentation Arena"
            subtitle={
              compareQ.data?.disagreement
                ? "Disagreement detected across segmenters — compare lanes below"
                : "All segmenters agree on boundaries"
            }
            viewId="M6"
          >
            <textarea
              lang="kn"
              rows={3}
              value={text}
              onChange={(e) => setText(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm mb-3"
            />
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {Object.entries(segmenters).map(([name, info]) => (
                <div key={name} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-mono text-xs font-bold uppercase text-indigo-400">{name}</span>
                    <span className="text-[11px] text-slate-400">
                      {info.sentences?.length ?? 0} sentences
                    </span>
                  </div>
                  <div className="space-y-1.5 text-xs">
                    {(info.sentences ?? []).map((s: any, idx: number) => (
                      <div
                        key={idx}
                        lang="kn"
                        className="p-1.5 rounded bg-indigo-500/10 border-l-2 border-indigo-400"
                      >
                        <span className="text-[10px] font-mono text-slate-400 mr-1.5">[{idx + 1}]</span>
                        {s.text}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </ChartCard>
        </div>
      )}

      {mode === "annotate" && (
        <ChartCard
          title="Gold Boundary Annotation Mode"
          subtitle="Toggle candidate terminator offsets to mark true sentence boundaries"
          viewId="M6"
          actionsExtra={
            <select
              value={annotator}
              onChange={(e) => setAnnotator(e.target.value)}
              className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs"
            >
              <option value="annotator_1">Annotator 1</option>
              <option value="annotator_2">Annotator 2</option>
              <option value="adjudicator">Adjudicator</option>
            </select>
          }
        >
          {!currentCand ? (
            <div className="text-xs text-slate-400">
              No candidate contexts seeded yet. Run <code>kobs sample-seg</code> to populate &gt;=400 stratified windows.
            </div>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="flex items-center justify-between">
                <span>
                  Candidate {candIdx + 1} / {candidates.length} ·{" "}
                  <span className="font-mono text-indigo-400">{currentCand.domain}</span> ·{" "}
                  <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">
                    {currentCand.difficulty}
                  </span>
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setCandIdx((i) => Math.max(0, i - 1))}
                    className="px-2 py-1 rounded bg-slate-800"
                  >
                    Prev
                  </button>
                  <button
                    type="button"
                    onClick={() => setCandIdx((i) => Math.min(candidates.length - 1, i + 1))}
                    className="px-2 py-1 rounded bg-slate-800"
                  >
                    Next
                  </button>
                </div>
              </div>

              <div lang="kn" className="p-4 rounded-lg bg-slate-950 border border-slate-800 text-sm leading-relaxed">
                {currentCand.text}
              </div>

              <div>
                <div className="text-slate-400 mb-1.5">Candidate Boundary Offsets (click to toggle true/false):</div>
                <div className="flex flex-wrap gap-2">
                  {(currentCand.candidate_offsets ?? []).map((pos: number) => {
                    const active = selectedBounds.includes(pos);
                    const ctxSnippet = segmentGraphemesKn(currentCand.text.slice(0, pos)).slice(-8).join("");
                    return (
                      <button
                        key={pos}
                        type="button"
                        lang="kn"
                        onClick={() => toggleBound(pos)}
                        className={`px-2.5 py-1 rounded border ${
                          active
                            ? "bg-emerald-600/25 border-emerald-500 text-emerald-200"
                            : "bg-slate-800 border-slate-700 text-slate-400"
                        }`}
                      >
                        …{ctxSnippet} <span className="font-mono text-[10px]">@{pos}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => saveMut.mutate(annotator === "adjudicator")}
                  className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold"
                >
                  Save & Next
                </button>
              </div>
            </div>
          )}
        </ChartCard>
      )}

      {mode === "eval" && (
        <ChartCard
          title="Gold Segmentation Metrics (P / R / F1, 95% CI, WindowDiff)"
          subtitle="Evaluated strictly on annotated gold data"
          viewId="M6"
          csvRows={evalMetrics}
          csvFilename="segmentation-eval.csv"
        >
          {evalMetrics.length === 0 ? (
            <div className="text-xs text-slate-400">
              No gold annotations saved yet. Annotate candidates in Annotation Mode to compute P/R/F1 and kappa.
            </div>
          ) : (
            <table className="w-full text-xs text-left">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2">Segmenter</th>
                  <th className="py-2">Precision</th>
                  <th className="py-2">Recall</th>
                  <th className="py-2">F1 (95% CI)</th>
                  <th className="py-2">WindowDiff</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {evalMetrics.map((m) => (
                  <tr key={m.segmenter}>
                    <td className="py-2 font-mono font-bold">{m.segmenter}</td>
                    <td className="py-2">{m.precision}</td>
                    <td className="py-2">{m.recall}</td>
                    <td className="py-2 text-emerald-400 font-semibold">
                      {m.f1} [{m.f1_ci_low}, {m.f1_ci_high}]
                    </td>
                    <td className="py-2">{m.windowdiff}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </ChartCard>
      )}
    </div>
  );
};
