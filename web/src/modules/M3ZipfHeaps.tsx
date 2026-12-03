import React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";
import { ChartCard } from "../components/ChartCard";
import { PlotView } from "../components/PlotView";

export const M3ZipfHeaps: React.FC = () => {
  const { configHash, selectedDomains } = useAppStore();
  const [domain, setDomain] = React.useState<string>("all");
  const [rMin, setRMin] = React.useState<number>(10);
  const [rMax, setRMax] = React.useState<number>(5000);
  const [heapsRaw, setHeapsRaw] = React.useState<boolean>(false);

  const zipfQ = useQuery({
    queryKey: ["zipf", configHash, domain, rMin, rMax],
    queryFn: () => api.getZipf(configHash, domain, rMin, rMax),
  });

  const heapsQ = useQuery({
    queryKey: ["heaps", configHash, domain, heapsRaw],
    queryFn: () => api.getHeaps(configHash, domain, heapsRaw),
  });

  const scatter = (zipfQ.data?.scatter_points ?? []) as any[];
  const sensMin = (zipfQ.data?.sensitivity_r_min ?? []) as any[];
  const sensMax = (zipfQ.data?.sensitivity_r_max ?? []) as any[];
  const heapsCurve = (heapsQ.data?.curve ?? []) as any[];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs">
        <div className="flex items-center gap-3">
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
          <label className="inline-flex items-center gap-1">
            r_min:
            <input
              type="number"
              min={1}
              max={rMax - 5}
              value={rMin}
              onChange={(e) => setRMin(Math.max(1, Number(e.target.value)))}
              className="w-16 px-2 py-0.5 rounded bg-slate-800 border border-slate-700"
            />
          </label>
          <label className="inline-flex items-center gap-1">
            r_max:
            <input
              type="number"
              min={rMin + 5}
              value={rMax}
              onChange={(e) => setRMax(Math.max(rMin + 5, Number(e.target.value)))}
              className="w-20 px-2 py-0.5 rounded bg-slate-800 border border-slate-700"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          <span>
            OLS s: <strong className="text-indigo-400">{zipfQ.data?.ols?.slope_s ?? "—"}</strong> (R²=
            {zipfQ.data?.ols?.r2 ?? "—"})
          </span>
          <span>
            MLE s: <strong className="text-emerald-400">{zipfQ.data?.mle?.implied_zipf_s ?? "—"}</strong>{" "}
            (α={zipfQ.data?.mle?.alpha_mle ?? "—"})
          </span>
          <span>
            ZM s: <strong className="text-amber-400">{zipfQ.data?.mandelbrot?.s_exponent ?? "—"}</strong>{" "}
            (q={zipfQ.data?.mandelbrot?.q_shift ?? "—"})
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7">
          <ChartCard
            title={`Zipf Rank-Frequency Log-Log (${domain})`}
            subtitle="WebGL scattergl with OLS and Zipf-Mandelbrot fits over the active rank window"
            viewId="M3"
            pinParams={{ domain, rMin, rMax }}
            csvRows={scatter}
            csvFilename={`zipf-${domain}.csv`}
          >
            <PlotView
              height={360}
              data={[
                {
                  type: "scattergl",
                  mode: "markers",
                  name: "Observed",
                  x: scatter.map((p) => p.rank),
                  y: scatter.map((p) => p.freq),
                  marker: { color: "#6366f1", size: 4, opacity: 0.7 },
                },
                {
                  type: "scatter",
                  mode: "lines",
                  name: `OLS (s=${zipfQ.data?.ols?.slope_s ?? ""})`,
                  x: scatter.map((p) => p.rank),
                  y: scatter.map((p) => p.fit_ols),
                  line: { color: "#10b981", width: 2, dash: "dash" },
                },
                {
                  type: "scatter",
                  mode: "lines",
                  name: `Zipf-Mandelbrot (s=${zipfQ.data?.mandelbrot?.s_exponent ?? ""})`,
                  x: scatter.map((p) => p.rank),
                  y: scatter.map((p) => p.fit_zm),
                  line: { color: "#f59e0b", width: 2 },
                },
              ]}
              layout={{
                xaxis: { type: "log", title: "Rank (log)" },
                yaxis: { type: "log", title: "Frequency (log)" },
              }}
            />
          </ChartCard>
        </div>

        <div className="lg:col-span-5">
          <ChartCard
            title="Exponent Sensitivity vs Cutoff (r_min & r_max)"
            subtitle="Shows why power-law slope varies across head vs tail rank windows"
            viewId="M3"
          >
            <PlotView
              height={360}
              data={[
                {
                  type: "scatter",
                  mode: "lines+markers",
                  name: "Vary r_min",
                  x: sensMin.map((p) => p.cutoff),
                  y: sensMin.map((p) => p.slope_s),
                  line: { color: "#38bdf8" },
                },
                {
                  type: "scatter",
                  mode: "lines+markers",
                  name: "Vary r_max",
                  x: sensMax.map((p) => p.cutoff),
                  y: sensMax.map((p) => p.slope_s),
                  line: { color: "#f472b6" },
                },
              ]}
              layout={{
                xaxis: { type: "log", title: "Rank Cutoff" },
                yaxis: { title: "Estimated Zipf s" },
              }}
            />
          </ChartCard>
        </div>
      </div>

      {/* Heaps Law */}
      <ChartCard
        title={`Heaps' Law Vocabulary Growth V(n) = K·n^β (${domain})`}
        subtitle={`OLS β=${heapsQ.data?.beta_ols ?? "—"} (R²=${heapsQ.data?.r2_ols ?? "—"}) | NLS β=${heapsQ.data?.beta_nls ?? "—"} | Terminal dV/dn=${heapsQ.data?.terminal_growth_rate ?? "—"}`}
        viewId="M3"
        csvRows={heapsCurve}
        csvFilename={`heaps-${domain}.csv`}
        actionsExtra={
          <label className="inline-flex items-center gap-1.5 text-xs px-2 py-1 rounded bg-slate-800">
            <input type="checkbox" checked={heapsRaw} onChange={(e) => setHeapsRaw(e.target.checked)} />
            Raw S0 mode
          </label>
        }
      >
        <PlotView
          height={340}
          data={[
            {
              type: "scatter",
              mode: "lines",
              name: "Upper band (+1 SD)",
              x: heapsCurve.map((p) => p.tokens_n),
              y: heapsCurve.map((p) => p.vocab_high),
              line: { width: 0 },
              showlegend: false,
            },
            {
              type: "scatter",
              mode: "lines",
              name: "Permutation Mean ± SD",
              x: heapsCurve.map((p) => p.tokens_n),
              y: heapsCurve.map((p) => p.vocab_low),
              fill: "tonexty",
              fillcolor: "rgba(99,102,241,0.18)",
              line: { width: 0 },
            },
            {
              type: "scatter",
              mode: "lines+markers",
              name: "Mean V(n)",
              x: heapsCurve.map((p) => p.tokens_n),
              y: heapsCurve.map((p) => p.vocab_mean),
              line: { color: "#6366f1", width: 2.5 },
            },
            {
              type: "scatter",
              mode: "lines",
              name: `NLS Fit (K=${heapsQ.data?.k_nls ?? ""}, β=${heapsQ.data?.beta_nls ?? ""})`,
              x: heapsCurve.map((p) => p.tokens_n),
              y: heapsCurve.map((p) => p.fit_nls),
              line: { color: "#10b981", dash: "dash", width: 2 },
            },
          ]}
          layout={{
            xaxis: { title: "Tokens Seen (n)" },
            yaxis: { title: "Distinct Types V(n)" },
          }}
        />
      </ChartCard>
    </div>
  );
};
