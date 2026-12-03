import React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";
import { ChartCard } from "../components/ChartCard";
import { PlotView } from "../components/PlotView";

export const M9Script: React.FC = () => {
  const { selectedDomains } = useAppStore();
  const [domain, setDomain] = React.useState("all");
  const [previewDoc, setPreviewDoc] = React.useState<any | null>(null);

  const heatQ = useQuery({
    queryKey: ["scriptHeat", domain],
    queryFn: () => api.getScriptHeatmap(domain),
  });

  const worstQ = useQuery({
    queryKey: ["scriptWorst", domain],
    queryFn: () => api.getScriptWorstDocs(domain),
  });

  const docs = (heatQ.data?.docs ?? []) as any[];
  const hist = (heatQ.data?.noise_histogram ?? []) as any[];
  const worst = (worstQ.data?.docs ?? []) as any[];
  const blocks = [
    "kannada_ratio",
    "latin_ratio",
    "digit_ratio",
    "other_indic_ratio",
    "symbol_punct_ratio",
  ];

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 flex items-center gap-3 text-xs">
        <span className="text-slate-400">Domain:</span>
        <select
          value={domain}
          onChange={(e) => setDomain(e.target.value)}
          className="px-2 py-1 rounded bg-slate-800 border border-slate-700"
        >
          <option value="all">all combined</option>
          {selectedDomains.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7">
          <ChartCard
            title="Document × Unicode-Block Share Heatmap"
            subtitle="Per-document character proportions across sampled documents"
            viewId="M9"
          >
            <PlotView
              height={340}
              data={[
                {
                  type: "heatmap",
                  x: docs.slice(0, 60).map((d) => d.doc_id),
                  y: blocks,
                  z: blocks.map((b) => docs.slice(0, 60).map((d) => Number(d[b] ?? 0))),
                  colorscale: "YlGnBu",
                },
              ]}
              layout={{ xaxis: { showticklabels: false, title: "Sampled Documents" } }}
            />
          </ChartCard>
        </div>

        <div className="lg:col-span-5">
          <ChartCard title="Document Noise Score Histogram" viewId="M9" csvRows={hist}>
            <PlotView
              height={340}
              data={[
                {
                  type: "bar",
                  x: hist.map((b) => b.bin),
                  y: hist.map((b) => b.count),
                  marker: { color: "#f43f5e" },
                },
              ]}
              layout={{ xaxis: { title: "Noise Score Bin" }, yaxis: { title: "Documents" } }}
            />
          </ChartCard>
        </div>
      </div>

      <ChartCard
        title="Worst Documents by Noise Score"
        subtitle="Click Preview to inspect raw document snippet & script breakdown"
        viewId="M9"
        csvRows={worst}
        csvFilename={`worst-docs-${domain}.csv`}
      >
        <div className="overflow-x-auto max-h-72 overflow-y-auto text-xs">
          <table className="w-full text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-1.5 pr-2">Doc ID</th>
                <th className="py-1.5 pr-2">Domain</th>
                <th className="py-1.5 pr-2">Noise</th>
                <th className="py-1.5 pr-2">Kannada %</th>
                <th className="py-1.5 pr-2">Latin %</th>
                <th className="py-1.5">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {worst.slice(0, 30).map((d) => (
                <tr key={d.doc_id}>
                  <td className="py-1.5 pr-2 font-mono">{d.doc_id}</td>
                  <td className="py-1.5 pr-2">{d.domain}</td>
                  <td className="py-1.5 pr-2 text-rose-400 font-semibold">{d.noise_score}</td>
                  <td className="py-1.5 pr-2">{(Number(d.kannada_ratio) * 100).toFixed(1)}%</td>
                  <td className="py-1.5 pr-2">{(Number(d.latin_ratio) * 100).toFixed(1)}%</td>
                  <td className="py-1.5">
                    <button
                      type="button"
                      onClick={() => setPreviewDoc(d)}
                      className="px-2 py-0.5 rounded bg-slate-800 hover:bg-indigo-600 text-white"
                    >
                      Preview
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {previewDoc && (
          <div className="mt-3 p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs">
            <div className="flex justify-between font-mono text-amber-400 mb-1">
              <span>{previewDoc.doc_id}</span>
              <button type="button" onClick={() => setPreviewDoc(null)}>
                Close
              </button>
            </div>
            <p lang="kn" className="text-slate-300">
              {previewDoc.preview}
            </p>
          </div>
        )}
      </ChartCard>
    </div>
  );
};
