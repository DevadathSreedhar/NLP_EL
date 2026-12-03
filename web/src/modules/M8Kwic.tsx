import React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAppStore } from "../store/useAppStore";
import { ChartCard } from "../components/ChartCard";

export const M8Kwic: React.FC = () => {
  const { selectedDomains, openWordCard } = useAppStore();
  const [query, setQuery] = React.useState("ಕನ್ನಡ");
  const [domain, setDomain] = React.useState("all");
  const [isRegex, setIsRegex] = React.useState(false);
  const [sortBy, setSortBy] = React.useState<"center" | "left" | "right">("center");

  const kwicQ = useQuery({
    queryKey: ["kwic", query, domain, isRegex, sortBy],
    queryFn: () => api.getKwic(query, domain, isRegex, sortBy, 0),
    enabled: query.trim().length > 0,
  });

  const items = (kwicQ.data?.items ?? []) as any[];

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 flex flex-wrap items-center gap-2 text-xs">
        <input
          lang="kn"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search Kannada word or regex…"
          className="flex-1 min-w-[200px] px-3 py-1.5 rounded bg-slate-800 border border-slate-700"
        />
        <select
          value={domain}
          onChange={(e) => setDomain(e.target.value)}
          className="px-2 py-1.5 rounded bg-slate-800 border border-slate-700"
        >
          <option value="all">all domains</option>
          {selectedDomains.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
        <label className="inline-flex items-center gap-1">
          <input type="checkbox" checked={isRegex} onChange={(e) => setIsRegex(e.target.checked)} />
          Regex
        </label>
        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as any)}
          className="px-2 py-1.5 rounded bg-slate-800 border border-slate-700"
        >
          <option value="center">Sort: Match</option>
          <option value="left">Sort: Left Context</option>
          <option value="right">Sort: Right Context</option>
        </select>
      </div>

      <ChartCard
        title={`KWIC Concordance (${kwicQ.data?.total ?? 0} hits)`}
        subtitle="Click any matched word to open its full Word Card"
        viewId="M8"
        csvRows={items}
        csvFilename={`kwic-${query}.csv`}
      >
        <div className="overflow-x-auto max-h-[540px] overflow-y-auto">
          <table className="w-full text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-2 text-left">Domain</th>
                <th className="py-2 pr-2 text-right">Left Context</th>
                <th className="py-2 px-2 text-center">Match</th>
                <th className="py-2 pl-2 text-left">Right Context</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {items.map((it, idx) => (
                <tr key={idx} className="hover:bg-slate-800/40">
                  <td className="py-1.5 pr-2 font-mono text-[11px] text-slate-400">{it.domain}</td>
                  <td lang="kn" className="py-1.5 pr-2 text-right text-slate-300">
                    {it.left}
                  </td>
                  <td className="py-1.5 px-2 text-center">
                    <button
                      type="button"
                      lang="kn"
                      onClick={() => openWordCard(it.match)}
                      className="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 font-semibold hover:bg-amber-500/30"
                    >
                      {it.match}
                    </button>
                  </td>
                  <td lang="kn" className="py-1.5 pl-2 text-left text-slate-300">
                    {it.right}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ChartCard>
    </div>
  );
};
