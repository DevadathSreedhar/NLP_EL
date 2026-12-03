import React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { ChartCard } from "../components/ChartCard";

export const M0Audit: React.FC = () => {
  const { data, isLoading } = useQuery({
    queryKey: ["audit"],
    queryFn: () => api.getAudit(),
  });

  if (isLoading) {
    return <div className="p-6 text-slate-400">Loading corpus manifest & format audit…</div>;
  }

  const sources = Object.values((data?.manifest?.sources ?? {}) as Record<string, any>);
  const audits = (data?.format_audit ?? []) as any[];
  const exclusions = (data?.legacy_exclusions ?? []) as any[];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        {sources.map((src: any) => (
          <div
            key={src.domain}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono uppercase px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-400">
                {src.domain}
              </span>
              <span className="text-xs text-slate-400">{src.license}</span>
            </div>
            <h3 className="font-semibold text-base mt-2">{src.name}</h3>
            <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
              <div>
                <div className="text-slate-400">Documents</div>
                <div className="font-semibold text-sm">{Number(src.doc_count ?? 0).toLocaleString()}</div>
              </div>
              <div>
                <div className="text-slate-400">Raw S0 Tokens</div>
                <div className="font-semibold text-sm">
                  {Number(src.token_counts?.raw_s0 ?? 0).toLocaleString()}
                </div>
              </div>
              <div>
                <div className="text-slate-400">Raw Size</div>
                <div className="font-semibold">{(Number(src.raw_bytes ?? 0) / 1e6).toFixed(2)} MB</div>
              </div>
              <div>
                <div className="text-slate-400">Legacy Excluded</div>
                <div className="font-semibold text-amber-400">{src.excluded_legacy_docs ?? 0}</div>
              </div>
            </div>
            <div className="mt-2 text-[11px] text-slate-500 truncate" title={src.url}>
              {src.url}
            </div>
          </div>
        ))}
      </div>

      <ChartCard
        title="Format Audit: file / iconv / dos2unix (Before vs After)"
        subtitle="Encoding, BOM, CRLF/CR/LF line endings, and NUL byte normalization"
        viewId="M0"
        csvRows={audits.map((a) => ({
          domain: a.domain,
          before_enc: a.before?.file_mime_encoding,
          after_enc: a.after?.file_mime_encoding,
          before_crlf: a.before?.crlf_count,
          after_crlf: a.after?.crlf_count,
          before_bom: a.before?.bom_type,
          after_bom: a.after?.bom_type,
        }))}
        csvFilename="format-audit.csv"
      >
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Domain</th>
                <th className="py-2 pr-3">Before Encoding</th>
                <th className="py-2 pr-3">After Encoding</th>
                <th className="py-2 pr-3">Before CRLF / BOM</th>
                <th className="py-2 pr-3">After CRLF / NUL</th>
                <th className="py-2">Shell Commands</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {audits.map((a) => (
                <tr key={a.domain}>
                  <td className="py-2 pr-3 font-mono font-semibold">{a.domain}</td>
                  <td className="py-2 pr-3">{a.before?.file_mime_encoding}</td>
                  <td className="py-2 pr-3 text-emerald-400 font-semibold">
                    {a.after?.file_mime_encoding}
                  </td>
                  <td className="py-2 pr-3">
                    {a.before?.crlf_count ?? 0} / {a.before?.bom_type ?? "none"}
                  </td>
                  <td className="py-2 pr-3">
                    {a.after?.crlf_count ?? 0} / {a.after?.nul_bytes ?? 0}
                  </td>
                  <td className="py-2 font-mono text-[11px] text-slate-400">
                    {(a.commands_run ?? []).slice(0, 2).join(" | ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ChartCard>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ChartCard
          title={`Legacy ASCII Kannada Exclusions (${data?.legacy_exclusion_total ?? 0})`}
          subtitle="Nudi/Baraha mojibake or non-Unicode ASCII documents excluded prior to TypeTable"
          viewId="M0"
        >
          {exclusions.length === 0 ? (
            <div className="text-xs text-slate-400">No legacy ASCII documents flagged.</div>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto text-xs">
              {exclusions.map((ex, i) => (
                <div key={i} className="p-2 rounded bg-slate-100 dark:bg-slate-800">
                  <div className="flex justify-between font-mono text-[11px] text-amber-400">
                    <span>
                      {ex.domain} / {ex.doc_id}
                    </span>
                    <span>{ex.reason}</span>
                  </div>
                  <div className="text-slate-400 mt-1 truncate">{ex.sample_snippet}</div>
                </div>
              ))}
            </div>
          )}
        </ChartCard>

        <ChartCard title="Corpus Manifest JSON" subtitle="SHA-256 hashes, versions, and overlap stats" viewId="M0">
          <pre className="text-[11px] font-mono bg-slate-100 dark:bg-slate-950 p-3 rounded-lg max-h-64 overflow-auto">
            {JSON.stringify(data?.manifest ?? {}, null, 2)}
          </pre>
        </ChartCard>
      </div>
    </div>
  );
};
