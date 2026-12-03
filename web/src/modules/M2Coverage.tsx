import React from "react";
import { useQuery } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";
import { ChartCard } from "../components/ChartCard";
import { PlotView } from "../components/PlotView";

export const M2Coverage: React.FC = () => {
  const { configHash, selectedDomains, openWordCard } = useAppStore();
  const [domain, setDomain] = React.useState<string>("all");
  const [q, setQ] = React.useState("");
  const [isRegex, setIsRegex] = React.useState(false);
  const [page, setPage] = React.useState(1);
  const [logX, setLogX] = React.useState(true);
  const [markerRank, setMarkerRank] = React.useState(1000);
  const [targetPctInput, setTargetPctInput] = React.useState(50);

  const freqQ = useQuery({
    queryKey: ["freq", configHash, domain, page, q, isRegex],
    queryFn: () => api.getFreq(configHash, domain, page, 200, q, isRegex),
  });

  const covQ = useQuery({
    queryKey: ["coverage", configHash, domain],
    queryFn: () => api.getCoverage(configHash, domain),
  });

  const invRankQ = useQuery({
    queryKey: ["covInvN", configHash, domain, markerRank],
    queryFn: () => api.getCoverageInverse(configHash, domain, { n: markerRank }),
  });

  const invPctQ = useQuery({
    queryKey: ["covInvPct", configHash, domain, targetPctInput],
    queryFn: () => api.getCoverageInverse(configHash, domain, { pct: targetPctInput }),
  });

  const rows = (freqQ.data?.rows ?? []) as any[];
  const parentRef = React.useRef<HTMLDivElement>(null);
  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 34,
    overscan: 10,
  });

  const maxTypes = Math.max(10, Number(covQ.data?.types ?? 1000));
  const curve = (covQ.data?.curve ?? []) as any[];
  const targets = (covQ.data?.targets ?? []) as any[];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs">
        <div className="flex items-center gap-2">
          <span className="text-slate-400">Domain:</span>
          <select
            value={domain}
            onChange={(e) => {
              setDomain(e.target.value);
              setPage(1);
            }}
            className="px-2 py-1 rounded bg-slate-800 border border-slate-700"
          >
            <option value="all">all combined</option>
            {selectedDomains.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
          <label className="inline-flex items-center gap-1 ml-2">
            <input type="checkbox" checked={logX} onChange={(e) => setLogX(e.target.checked)} />
            Log Rank Axis
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          <div>
            Tokens: <strong>{Number(freqQ.data?.tokens ?? 0).toLocaleString()}</strong>
          </div>
          <div>
            Types: <strong>{Number(freqQ.data?.types ?? 0).toLocaleString()}</strong>
          </div>
          <div>
            Hapax %: <strong>{Number(freqQ.data?.hapax_pct ?? 0).toFixed(2)}%</strong>
          </div>
        </div>
      </div>

      {/* Coverage curve + interactive draggable marker */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8">
          <ChartCard
            title={`Vocabulary Coverage Curve (${domain})`}
            subtitle="Slide the rank marker to inspect exact token coverage % for top-N types"
            viewId="M2"
            pinParams={{ domain, markerRank, logX }}
            csvRows={curve}
            csvFilename={`coverage-${domain}.csv`}
          >
            <PlotView
              height={340}
              data={[
                {
                  type: "scattergl",
                  mode: "lines",
                  name: `${domain} coverage`,
                  x: curve.map((p) => p.rank),
                  y: curve.map((p) => p.coverage_pct),
                  line: { color: "#6366f1", width: 2.5 },
                },
                {
                  type: "scatter",
                  mode: "markers",
                  name: `Top ${markerRank.toLocaleString()}`,
                  x: [Math.min(markerRank, maxTypes)],
                  y: [Number(invRankQ.data?.coverage_pct ?? 0)],
                  marker: { color: "#f59e0b", size: 11 },
                },
              ]}
              layout={{
                xaxis: { type: logX ? "log" : "linear", title: "Top N Types (Rank)" },
                yaxis: { title: "Token Coverage (%)", range: [0, 102] },
              }}
            />

            <div className="mt-3 p-3 rounded-lg bg-slate-800/70 space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-amber-400" data-testid="coverage-marker-readout">
                  Top {Number(invRankQ.data?.top_n ?? markerRank).toLocaleString()} types →{" "}
                  {Number(invRankQ.data?.coverage_pct ?? 0).toFixed(2)}% coverage (
                  {Number(invRankQ.data?.vocab_pct ?? 0).toFixed(2)}% of vocab)
                </span>
                <div className="flex items-center gap-2">
                  <span>Target %:</span>
                  <input
                    type="number"
                    min={1}
                    max={99}
                    value={targetPctInput}
                    onChange={(e) => setTargetPctInput(Number(e.target.value))}
                    className="w-16 px-2 py-0.5 rounded bg-slate-900 border border-slate-700"
                  />
                  <span className="text-emerald-400">
                    → {Number(invPctQ.data?.types_needed ?? 0).toLocaleString()} types
                  </span>
                </div>
              </div>
              <input
                type="range"
                aria-label="Coverage rank marker"
                min={1}
                max={maxTypes}
                value={Math.min(markerRank, maxTypes)}
                onChange={(e) => setMarkerRank(Number(e.target.value))}
                className="w-full"
              />
            </div>
          </ChartCard>
        </div>

        <div className="lg:col-span-4">
          <ChartCard title="Coverage Targets (10–99%)" viewId="M2" csvRows={targets} csvFilename={`targets-${domain}.csv`}>
            <table className="w-full text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-1.5 text-left">Target</th>
                  <th className="py-1.5 text-right">Types Needed</th>
                  <th className="py-1.5 text-right">% of Vocab</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {targets.map((t) => (
                  <tr key={t.target_pct}>
                    <td className="py-1.5 font-semibold">{t.target_pct}%</td>
                    <td className="py-1.5 text-right font-mono">{Number(t.types_needed).toLocaleString()}</td>
                    <td className="py-1.5 text-right text-slate-400">{Number(t.vocab_pct).toFixed(2)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ChartCard>
        </div>
      </div>

      {/* Virtualized Frequency Table */}
      <ChartCard
        title="Frequency Explorer (Virtualized)"
        subtitle="Click any Kannada word to open its universal Word Card"
        viewId="M2"
        csvRows={rows}
        csvFilename={`freq-${domain}-p${page}.csv`}
      >
        <div className="flex flex-wrap items-center gap-2 mb-3 text-xs">
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder="Filter tokens (substring or regex)…"
            className="flex-1 min-w-[200px] px-3 py-1.5 rounded bg-slate-800 border border-slate-700"
          />
          <label className="inline-flex items-center gap-1">
            <input type="checkbox" checked={isRegex} onChange={(e) => setIsRegex(e.target.checked)} />
            Regex
          </label>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-2 py-1 rounded bg-slate-800 disabled:opacity-40"
            >
              Prev
            </button>
            <span>
              Page {page} ({Number(freqQ.data?.total_matching ?? 0).toLocaleString()} types)
            </span>
            <button
              type="button"
              onClick={() => setPage((p) => p + 1)}
              className="px-2 py-1 rounded bg-slate-800"
            >
              Next
            </button>
          </div>
        </div>

        <div ref={parentRef} className="h-80 overflow-y-auto border border-slate-800 rounded-lg text-xs">
          <div style={{ height: `${virtualizer.getTotalSize()}px`, position: "relative" }}>
            {virtualizer.getVirtualItems().map((vRow) => {
              const r = rows[vRow.index];
              if (!r) return null;
              return (
                <div
                  key={vRow.key}
                  style={{
                    position: "absolute",
                    top: 0,
                    left: 0,
                    width: "100%",
                    height: `${vRow.size}px`,
                    transform: `translateY(${vRow.start}px)`,
                  }}
                  className="grid grid-cols-12 items-center px-3 border-b border-slate-800/60 hover:bg-slate-800/40"
                >
                  <span className="col-span-2 font-mono text-slate-400">#{r.rank}</span>
                  <button
                    type="button"
                    lang="kn"
                    onClick={() => openWordCard(r.token)}
                    className="col-span-5 text-left font-medium text-indigo-300 hover:underline truncate"
                  >
                    {r.token}
                  </button>
                  <span className="col-span-2 text-right font-mono">{Number(r.freq).toLocaleString()}</span>
                  <span className="col-span-3 text-right text-slate-400">
                    {Number(r.cum_pct).toFixed(2)}%
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </ChartCard>
    </div>
  );
};
