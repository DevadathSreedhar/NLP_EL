import React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";
import { ChartCard } from "../components/ChartCard";
import { PlotView } from "../components/PlotView";

export const M7Lengths: React.FC = () => {
  const { configHash, selectedDomains, openWordCard } = useAppStore();
  const [domain, setDomain] = React.useState("all");
  const [metric, setMetric] = React.useState<"aksharas" | "graphemes" | "codepoints">("aksharas");

  const lenQ = useQuery({
    queryKey: ["lengths", configHash, domain, metric],
    queryFn: () => api.getLengths(configHash, domain, metric),
  });

  const abbrQ = useQuery({
    queryKey: ["abbr", configHash, domain, metric],
    queryFn: () => api.getAbbreviationLaw(configHash, domain, metric),
  });

  const wl = lenQ.data?.word_lengths;
  const sl = lenQ.data?.sentence_lengths_tokens;
  const wordHist = (wl?.histogram ?? []) as any[];
  const sentHist = (sl?.histogram ?? []) as any[];
  const pts = (abbrQ.data?.sample_points ?? []) as any[];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs">
        <div className="flex items-center gap-3">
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
          <div className="flex items-center gap-1">
            {(["aksharas", "graphemes", "codepoints"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMetric(m)}
                className={`px-2.5 py-1 rounded capitalize ${
                  metric === m ? "bg-indigo-600 text-white" : "bg-slate-800 text-slate-300"
                }`}
              >
                {m}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap gap-4">
          <span>
            Word Mean ({metric}): <strong>{wl?.mean ?? "—"}</strong> (SD={wl?.sd ?? "—"}, skew=
            {wl?.skew ?? "—"})
          </span>
          <span>
            Log-normal KS p: <strong>{wl?.lognormal_ks_pvalue ?? "—"}</strong>
          </span>
          <span>
            Sent Mean (tokens): <strong>{sl?.mean ?? "—"}</strong>
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ChartCard
          title={`Word Length Distribution (${metric})`}
          subtitle={`Mean=${wl?.mean ?? "—"}, Median=${wl?.median ?? "—"}, Mode=${wl?.mode ?? "—"}`}
          viewId="M7"
          csvRows={wordHist}
          csvFilename={`word-lengths-${domain}-${metric}.csv`}
        >
          <PlotView
            height={330}
            data={[
              {
                type: "bar",
                name: "Density",
                x: wordHist.map((b) => b.bin_start),
                y: wordHist.map((b) => b.density),
                marker: { color: "#6366f1" },
              },
            ]}
            layout={{ xaxis: { title: `Word Length (${metric})` }, yaxis: { title: "Density" } }}
          />
        </ChartCard>

        <ChartCard
          title="Sentence Length Distribution (tokens)"
          subtitle={`Mean=${sl?.mean ?? "—"}, Median=${sl?.median ?? "—"}, p95=${sl?.percentiles?.p95 ?? "—"}`}
          viewId="M7"
          csvRows={sentHist}
          csvFilename={`sentence-lengths-${domain}.csv`}
        >
          <PlotView
            height={330}
            data={[
              {
                type: "bar",
                name: "Density",
                x: sentHist.map((b) => b.bin_start),
                y: sentHist.map((b) => b.density),
                marker: { color: "#10b981" },
              },
            ]}
            layout={{ xaxis: { title: "Sentence Length (tokens)" }, yaxis: { title: "Density" } }}
          />
        </ChartCard>
      </div>

      <ChartCard
        title={`Zipf's Law of Abbreviation (${metric} vs Frequency)`}
        subtitle={`Spearman ρ = ${abbrQ.data?.spearman_rho ?? "—"} (p = ${abbrQ.data?.spearman_pvalue ?? "—"})`}
        viewId="M7"
        csvRows={pts}
        csvFilename={`abbreviation-law-${domain}.csv`}
      >
        <PlotView
          height={330}
          data={[
            {
              type: "scattergl",
              mode: "markers",
              text: pts.map((p) => p.token),
              x: pts.map((p) => p.freq),
              y: pts.map((p) => p.length),
              marker: { color: "#f59e0b", size: 5, opacity: 0.65 },
            },
          ]}
          layout={{
            xaxis: { type: "log", title: "Token Frequency (log)" },
            yaxis: { title: `Word Length (${metric})` },
          }}
          onClick={(ev) => {
            const tok = ev.points?.[0]?.text;
            if (typeof tok === "string") openWordCard(tok);
          }}
        />
      </ChartCard>
    </div>
  );
};
