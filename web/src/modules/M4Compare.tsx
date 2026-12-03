import React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";
import { ChartCard } from "../components/ChartCard";
import { PlotView } from "../components/PlotView";

export const M4Compare: React.FC = () => {
  const { configHash, selectedDomains, sizeMatched, openWordCard } = useAppStore();
  const [domA, setDomA] = React.useState(selectedDomains[0] ?? "wiki");
  const [domB, setDomB] = React.useState(selectedDomains[1] ?? selectedDomains[0] ?? "web");

  const compQ = useQuery({
    queryKey: ["compare", configHash, sizeMatched],
    queryFn: () => api.getCompare(configHash, sizeMatched),
  });

  const logOddsQ = useQuery({
    queryKey: ["logodds", configHash, domA, domB],
    queryFn: () => api.getLogOdds(configHash, domA, domB, 30),
    enabled: Boolean(domA && domB && domA !== domB),
  });

  const domains = (compQ.data?.domains ?? []) as string[];
  const jsdMat = (compQ.data?.jsd_matrix ?? {}) as Record<string, Record<string, number>>;
  const feats = (compQ.data?.feature_vectors ?? {}) as Record<string, Record<string, number>>;
  const upset = (compQ.data?.upset_intersections ?? []) as { domains: string[]; count: number }[];
  const topA = (logOddsQ.data?.top_a ?? []) as any[];
  const topB = (logOddsQ.data?.top_b ?? []) as any[];

  const radarKeys = sizeMatched
    ? ["ttr_matched", "mattr_1000", "hapax_pct", "zipf_s", "mean_word_aksharas"]
    : ["ttr_raw", "mattr_1000", "hapax_pct", "zipf_s", "mean_word_aksharas"];

  // Normalize radar values to [0, 1] across domains for visual readability
  const radarTraces = domains.map((d) => {
    const vals = radarKeys.map((k) => {
      const col = domains.map((dd) => Number(feats[dd]?.[k] ?? 0));
      const mx = Math.max(...col, 1e-6);
      return Number(feats[d]?.[k] ?? 0) / mx;
    });
    return {
      type: "scatterpolar",
      fill: "toself",
      name: d,
      r: [...vals, vals[0]],
      theta: [...radarKeys, radarKeys[0]],
    };
  });

  const divergingWords = [...topB.slice(0, 15).reverse(), ...topA.slice(0, 15)];

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div>
          Comparison Mode:{" "}
          <strong className={sizeMatched ? "text-emerald-400" : "text-amber-400"}>
            {sizeMatched ? "Size-Matched Subsampling (20 seeds)" : "Raw Corpus Size"}
          </strong>
        </div>
        <div className="flex items-center gap-2">
          <span>Log-Odds Pair:</span>
          <select
            value={domA}
            onChange={(e) => setDomA(e.target.value)}
            className="px-2 py-1 rounded bg-slate-800 border border-slate-700"
          >
            {domains.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
          <span>vs</span>
          <select
            value={domB}
            onChange={(e) => setDomB(e.target.value)}
            className="px-2 py-1 rounded bg-slate-800 border border-slate-700"
          >
            {domains.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ChartCard
          title="Domain Feature Profile (Normalized Radar)"
          subtitle={sizeMatched ? "Using size-matched TTR" : "Using raw-size TTR"}
          viewId="M4"
          csvRows={domains.map((d) => ({ domain: d, ...(feats[d] ?? {}) }))}
          csvFilename="domain-features.csv"
        >
          <PlotView
            height={340}
            data={radarTraces}
            layout={{ polar: { radialaxis: { visible: true, range: [0, 1.05] } } }}
          />
        </ChartCard>

        <ChartCard
          title="Pairwise Jensen-Shannon Divergence (JSD)"
          subtitle="Lower = closer unigram lexical distribution"
          viewId="M4"
        >
          <PlotView
            height={340}
            data={[
              {
                type: "heatmap",
                x: domains,
                y: domains,
                z: domains.map((r) => domains.map((c) => Number(jsdMat[r]?.[c] ?? 0))),
                colorscale: "Viridis",
              },
            ]}
          />
        </ChartCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-5">
          <ChartCard
            title="Vocabulary Overlap (Disjoint UpSet Partitions)"
            subtitle="Exact shared & exclusive type counts across domains"
            viewId="M4"
            csvRows={upset.map((u) => ({ subset: u.domains.join(" ∩ "), count: u.count }))}
            csvFilename="domain-overlap.csv"
          >
            <PlotView
              height={360}
              data={[
                {
                  type: "bar",
                  orientation: "h",
                  x: upset.map((u) => u.count),
                  y: upset.map((u) => u.domains.join(" ∩ ")),
                  marker: { color: "#6366f1" },
                },
              ]}
              layout={{ margin: { l: 130, r: 20, t: 20, b: 40 }, xaxis: { title: "Distinct Types" } }}
            />
          </ChartCard>
        </div>

        <div className="lg:col-span-7">
          <ChartCard
            title={`Monroe Informative-Dirichlet Log-Odds: ${domA} (+z) vs ${domB} (-z)`}
            subtitle="Click any bar to open the Word Card for that distinctive Kannada token"
            viewId="M4"
            csvRows={divergingWords}
            csvFilename={`logodds-${domA}-vs-${domB}.csv`}
          >
            <PlotView
              height={360}
              data={[
                {
                  type: "bar",
                  orientation: "h",
                  x: divergingWords.map((w) => w.z_score),
                  y: divergingWords.map((w) => w.token),
                  marker: {
                    color: divergingWords.map((w) => (w.z_score >= 0 ? "#10b981" : "#f43f5e")),
                  },
                },
              ]}
              layout={{
                margin: { l: 120, r: 20, t: 20, b: 40 },
                xaxis: { title: "Monroe Log-Odds z-score" },
              }}
              onClick={(ev) => {
                const tok = ev.points?.[0]?.y;
                if (typeof tok === "string") openWordCard(tok);
              }}
            />
          </ChartCard>
        </div>
      </div>
    </div>
  );
};
