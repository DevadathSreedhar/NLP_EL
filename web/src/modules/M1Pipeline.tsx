import React from "react";
import { useQuery } from "@tanstack/react-query";
import { SlidersHorizontal, RotateCcw, RefreshCw } from "lucide-react";
import { api, type StageId, type StageMeta } from "../api/client";
import { DEFAULT_STAGES, useAppStore } from "../store/useAppStore";
import { ChartCard } from "../components/ChartCard";
import { PlotView } from "../components/PlotView";

const STAGE_ORDER: StageId[] = ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"];

export const M1Pipeline: React.FC = () => {
  const {
    stages,
    configHash,
    presetName,
    selectedDomains,
    abCompare,
    compareHash,
    setStages,
    toggleStage,
    updateStageParam,
    setConfigHash,
    setCompareHash,
    openWordCard,
  } = useAppStore();

  const [activeParamStage, setActiveParamStage] = React.useState<StageId | null>(null);
  const [selectedStageForRemoved, setSelectedStageForRemoved] = React.useState<StageId>("S6");
  const [removedSearch, setRemovedSearch] = React.useState("");
  const [removedSort, setRemovedSort] = React.useState<"freq_desc" | "freq_asc" | "token">("freq_desc");
  const [diffDomain, setDiffDomain] = React.useState<string>(selectedDomains[0] ?? "wiki");
  const [diffRandSeed, setDiffRandSeed] = React.useState(0);

  const metaQ = useQuery({ queryKey: ["meta"], queryFn: () => api.getMeta() });

  // Debounced pipeline run whenever stages or selectedDomains change
  const [debouncedStages, setDebouncedStages] = React.useState(stages);
  React.useEffect(() => {
    const t = setTimeout(() => setDebouncedStages(stages), 220);
    return () => clearTimeout(t);
  }, [stages]);

  const runQ = useQuery({
    queryKey: ["pipelineRun", debouncedStages, selectedDomains],
    queryFn: () => api.runPipeline({ stages: debouncedStages, domains: selectedDomains }),
  });

  React.useEffect(() => {
    if (runQ.data?.config_hash && runQ.data.config_hash !== configHash) {
      setConfigHash(runQ.data.config_hash);
    }
  }, [runQ.data?.config_hash, configHash, setConfigHash]);

  const activeHash = runQ.data?.config_hash || configHash || metaQ.data?.default_config_hash || "";
  const rawHash = metaQ.data?.presets?.raw?.hash ?? "";

  const compareQ = useQuery({
    queryKey: ["pipelineSummaryCompare", compareHash || rawHash, selectedDomains],
    queryFn: () => api.getSummary(compareHash || rawHash, selectedDomains),
    enabled: Boolean(abCompare && (compareHash || rawHash)),
  });

  const waterfallDomain = selectedDomains[0] ?? "wiki";
  const waterfallQ = useQuery({
    queryKey: ["waterfall", activeHash, waterfallDomain],
    queryFn: () => api.getWaterfall(activeHash, waterfallDomain),
    enabled: Boolean(activeHash),
  });

  const removedQ = useQuery({
    queryKey: ["removed", activeHash, selectedStageForRemoved, waterfallDomain, removedSearch, removedSort],
    queryFn: () =>
      api.getRemoved(activeHash, selectedStageForRemoved, waterfallDomain, 1, removedSearch, removedSort),
    enabled: Boolean(activeHash),
  });

  const diffQ = useQuery({
    queryKey: ["diff", diffDomain, activeHash, compareHash, diffRandSeed],
    queryFn: () => api.getDiff(diffDomain, activeHash, compareHash || undefined, diffRandSeed),
    enabled: Boolean(activeHash),
  });

  const applyPreset = (name: string) => {
    const p = metaQ.data?.presets?.[name];
    if (p) {
      setStages(p.stages, p.hash, name);
    }
  };

  const resetToFinal = () => {
    const p = metaQ.data?.presets?.standard;
    if (p) setStages(p.stages, p.hash, "standard");
    else setStages(DEFAULT_STAGES, "", "standard");
  };

  const domainResults = (runQ.data?.result?.domains ?? {}) as Record<string, any>;
  const wfStages = (waterfallQ.data?.stages ?? []) as any[];
  const stageMetas = Object.fromEntries(
    ((metaQ.data?.stages ?? []) as StageMeta[]).map((s) => [s.id, s])
  );

  return (
    <div className="space-y-5">
      {/* Presets & status strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-slate-400 uppercase mr-1">Presets:</span>
          {(["raw", "minimal", "standard", "aggressive"] as const).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => applyPreset(p)}
              className={`px-2.5 py-1 rounded-md text-xs font-medium capitalize ${
                presetName === p
                  ? "bg-indigo-600 text-white"
                  : "bg-slate-100 dark:bg-slate-800 hover:bg-slate-700 text-slate-300"
              }`}
            >
              {p}
            </button>
          ))}
          <button
            type="button"
            onClick={resetToFinal}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs bg-slate-800 hover:bg-slate-700 text-slate-200"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Reset to final
          </button>
        </div>

        <div className="flex items-center gap-3 text-xs">
          {abCompare && (
            <label className="flex items-center gap-1.5">
              <span className="text-slate-400">Baseline A:</span>
              <select
                value={compareHash || rawHash}
                onChange={(e) => setCompareHash(e.target.value)}
                className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs"
              >
                {Object.entries(metaQ.data?.presets ?? {}).map(([pname, pinfo]) => (
                  <option key={pname} value={pinfo.hash}>
                    {pname} ({pinfo.hash.slice(0, 8)})
                  </option>
                ))}
              </select>
            </label>
          )}
          <span className="text-slate-400">
            {runQ.isFetching
              ? "Recomputing…"
              : `${runQ.data?.result?.total_elapsed_ms ?? 0} ms`}
          </span>
        </div>
      </div>

      {/* Horizontal Stage Stepper S0..S9 */}
      <div className="grid grid-cols-2 sm:grid-cols-5 lg:grid-cols-10 gap-2">
        {STAGE_ORDER.map((sid) => {
          const scfg = stages[sid];
          const smeta = stageMetas[sid];
          return (
            <div
              key={sid}
              className={`relative rounded-lg border p-2.5 transition ${
                scfg.enabled
                  ? "border-indigo-500/50 bg-indigo-500/10"
                  : "border-slate-700 bg-slate-900/40 opacity-65"
              }`}
            >
              <div className="flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => toggleStage(sid)}
                  disabled={sid === "S0"}
                  aria-label={`Toggle ${sid}`}
                  className="text-xs font-mono font-bold text-left hover:underline"
                >
                  {sid} {scfg.enabled ? "ON" : "OFF"}
                </button>
                {Object.keys(scfg.params ?? {}).length > 0 && (
                  <button
                    type="button"
                    aria-label={`Configure ${sid}`}
                    onClick={() => setActiveParamStage(activeParamStage === sid ? null : sid)}
                    className="p-1 rounded hover:bg-slate-800"
                  >
                    <SlidersHorizontal className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
              <div className="text-[11px] font-medium truncate mt-1" title={smeta?.title}>
                {smeta?.name ?? sid}
              </div>

              {activeParamStage === sid && (
                <div className="absolute left-0 top-full mt-1 z-30 w-60 rounded-lg border border-slate-700 bg-slate-900 p-3 shadow-xl space-y-2 text-xs">
                  <div className="font-semibold text-indigo-400">{smeta?.title}</div>
                  <p className="text-[11px] text-slate-400">{smeta?.rationale}</p>
                  {Object.entries(scfg.params ?? {}).map(([pkey, pval]) => {
                    const schemaVal = smeta?.params_schema?.[pkey];
                    if (Array.isArray(schemaVal)) {
                      return (
                        <label key={pkey} className="block">
                          <span className="text-slate-400">{pkey}</span>
                          <select
                            value={String(pval)}
                            onChange={(e) => updateStageParam(sid, pkey, e.target.value)}
                            className="mt-0.5 w-full px-2 py-1 rounded bg-slate-800 border border-slate-700"
                          >
                            {schemaVal.map((opt) => (
                              <option key={String(opt)} value={String(opt)}>
                                {String(opt)}
                              </option>
                            ))}
                          </select>
                        </label>
                      );
                    }
                    if (typeof pval === "boolean") {
                      return (
                        <label key={pkey} className="flex items-center justify-between">
                          <span>{pkey}</span>
                          <input
                            type="checkbox"
                            checked={pval}
                            onChange={(e) => updateStageParam(sid, pkey, e.target.checked)}
                          />
                        </label>
                      );
                    }
                    return (
                      <label key={pkey} className="block">
                        <span className="text-slate-400">{pkey}</span>
                        <input
                          type="number"
                          step="0.05"
                          value={Number(pval)}
                          onChange={(e) => updateStageParam(sid, pkey, Number(e.target.value))}
                          className="mt-0.5 w-full px-2 py-1 rounded bg-slate-800 border border-slate-700"
                        />
                      </label>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* KPI Strip per domain */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
        {Object.entries(domainResults).map(([dom, info]) => {
          const baseDom = compareQ.data?.domains?.[dom];
          const tokDelta = baseDom ? Number(info.tokens) - Number(baseDom.tokens) : null;
          return (
            <div
              key={dom}
              data-testid={`kpi-${dom}`}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-3.5"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="font-mono text-xs font-bold uppercase text-indigo-400">{dom}</span>
                <span
                  className={`text-[10px] px-1.5 py-0.5 rounded ${
                    info.cached ? "bg-emerald-500/15 text-emerald-400" : "bg-sky-500/15 text-sky-400"
                  }`}
                >
                  {info.cached ? "cached" : `${info.elapsed_ms}ms`}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div>
                  <div className="text-slate-400">Tokens (N)</div>
                  <div className="text-base font-bold" data-testid={`kpi-tokens-${dom}`}>
                    {Number(info.tokens).toLocaleString()}
                  </div>
                  {tokDelta !== null && (
                    <div className="text-[11px] text-amber-400">
                      Δ {tokDelta >= 0 ? "+" : ""}
                      {tokDelta.toLocaleString()}
                    </div>
                  )}
                </div>
                <div>
                  <div className="text-slate-400">Types (V)</div>
                  <div className="text-base font-bold">{Number(info.types).toLocaleString()}</div>
                </div>
                <div>
                  <div className="text-slate-400">TTR</div>
                  <div className="font-semibold">{Number(info.ttr).toFixed(4)}</div>
                </div>
                <div>
                  <div className="text-slate-400">Hapax %</div>
                  <div className="font-semibold">{Number(info.hapax_pct).toFixed(2)}%</div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Waterfall + Removed Tokens */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7">
          <ChartCard
            title={`Stage Waterfall (${waterfallDomain})`}
            subtitle="Tokens and types removed per stage — click a stage bar to inspect removed tokens"
            viewId="M1"
            pinParams={{ domain: waterfallDomain, configHash: activeHash }}
            csvRows={wfStages}
            csvFilename={`waterfall-${waterfallDomain}.csv`}
          >
            <PlotView
              height={340}
              data={[
                {
                  type: "bar",
                  name: "Tokens Removed",
                  x: wfStages.map((s) => s.stage_id),
                  y: wfStages.map((s) => s.tokens_delta),
                  marker: { color: "#6366f1" },
                },
                {
                  type: "bar",
                  name: "Types Removed",
                  x: wfStages.map((s) => s.stage_id),
                  y: wfStages.map((s) => s.types_delta),
                  marker: { color: "#f59e0b" },
                },
              ]}
              layout={{ barmode: "group", yaxis: { title: "Delta Count" } }}
              onClick={(ev) => {
                const sid = ev.points?.[0]?.x as StageId | undefined;
                if (sid) setSelectedStageForRemoved(sid);
              }}
            />
          </ChartCard>
        </div>

        <div className="lg:col-span-5">
          <ChartCard
            title={`Removed / Changed Tokens (${selectedStageForRemoved})`}
            subtitle="Inspect stage output samples with frequency & script class"
            viewId="M1"
          >
            <div className="flex flex-wrap gap-2 mb-2">
              <select
                value={selectedStageForRemoved}
                onChange={(e) => setSelectedStageForRemoved(e.target.value as StageId)}
                className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs"
              >
                {STAGE_ORDER.map((sid) => (
                  <option key={sid} value={sid}>
                    {sid}
                  </option>
                ))}
              </select>
              <input
                value={removedSearch}
                onChange={(e) => setRemovedSearch(e.target.value)}
                placeholder="Search token…"
                className="flex-1 min-w-[120px] px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs"
              />
              <select
                value={removedSort}
                onChange={(e) => setRemovedSort(e.target.value as any)}
                className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs"
              >
                <option value="freq_desc">Freq ↓</option>
                <option value="freq_asc">Freq ↑</option>
                <option value="token">Token</option>
              </select>
            </div>
            <div className="max-h-72 overflow-y-auto divide-y divide-slate-800 text-xs">
              {(removedQ.data?.items ?? []).map((it: any, idx: number) => (
                <div key={idx} className="py-1.5 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <button
                      type="button"
                      lang="kn"
                      onClick={() => openWordCard(it.raw_token)}
                      className="font-medium text-rose-300 hover:underline truncate block max-w-[180px]"
                    >
                      {it.raw_token}
                    </button>
                    <div lang="kn" className="text-[11px] text-slate-400">
                      → {it.after_tokens?.length ? it.after_tokens.join(" ") : "∅ (removed)"}
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="font-semibold">{Number(it.frequency).toLocaleString()}</div>
                    <div className="text-[10px] text-slate-500">{it.script_class}</div>
                  </div>
                </div>
              ))}
              {(!removedQ.data?.items || removedQ.data.items.length === 0) && (
                <div className="py-6 text-center text-slate-500">
                  No token-level changes sampled for {selectedStageForRemoved}.
                </div>
              )}
            </div>
          </ChartCard>
        </div>
      </div>

      {/* Raw vs Cleaned Span Diff Viewer */}
      <ChartCard
        title={`Raw vs Cleaned Diff Viewer (${diffQ.data?.doc_id ?? ""})`}
        subtitle="Hover highlighted spans to see which pipeline stages transformed or removed them"
        viewId="M1"
        actionsExtra={
          <div className="flex items-center gap-1.5">
            <select
              value={diffDomain}
              onChange={(e) => setDiffDomain(e.target.value)}
              className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs"
            >
              {selectedDomains.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => setDiffRandSeed((s) => s + 1)}
              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Random Doc
            </button>
          </div>
        }
      >
        <div className="space-y-2 max-h-80 overflow-y-auto text-sm leading-relaxed">
          {(diffQ.data?.lines ?? []).slice(0, 15).map((ln: any, lidx: number) => (
            <div key={lidx} className="p-2 rounded bg-slate-100 dark:bg-slate-950/60 flex flex-wrap gap-1.5">
              {(ln.spans ?? []).map((sp: any, sidx: number) => (
                <span
                  key={sidx}
                  lang="kn"
                  title={
                    sp.stages?.length
                      ? `Stages: ${sp.stages.join(", ")} | Cleaned: ${sp.cleaned.join(" ") || "removed"}`
                      : "Unchanged"
                  }
                  onClick={() => openWordCard(sp.cleaned?.[0] ?? sp.raw)}
                  className={`cursor-pointer px-1 rounded ${
                    sp.status === "removed"
                      ? "bg-rose-500/20 text-rose-300 line-through"
                      : sp.status === "transformed"
                        ? "bg-amber-500/20 text-amber-200 underline decoration-dotted"
                        : "hover:bg-slate-800"
                  }`}
                >
                  {sp.raw}
                </span>
              ))}
            </div>
          ))}
        </div>
      </ChartCard>
    </div>
  );
};
