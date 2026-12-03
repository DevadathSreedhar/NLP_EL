import React from "react";
import { Download, Link2, Pin } from "lucide-react";
import { useAppStore } from "../store/useAppStore";

interface ChartCardProps {
  title: string;
  subtitle?: string;
  viewId: string;
  pinParams?: Record<string, unknown>;
  csvRows?: Record<string, unknown>[];
  csvFilename?: string;
  children: React.ReactNode;
  actionsExtra?: React.ReactNode;
}

export const ChartCard: React.FC<ChartCardProps> = ({
  title,
  subtitle,
  viewId,
  pinParams = {},
  csvRows,
  csvFilename = "kobs-export.csv",
  children,
  actionsExtra,
}) => {
  const { setNotebookDrawerOpen, buildPermalink } = useAppStore();
  const [copied, setCopied] = React.useState(false);

  const exportCsv = () => {
    if (!csvRows || csvRows.length === 0) return;
    const cols = Object.keys(csvRows[0]);
    const header = cols.join(",");
    const lines = csvRows.map((r) =>
      cols.map((c) => JSON.stringify(r[c] ?? "")).join(",")
    );
    const blob = new Blob(["\ufeff" + [header, ...lines].join("\n")], {
      type: "text/csv;charset=utf-8;",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = csvFilename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copyLink = async () => {
    const link = buildPermalink();
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard fallback ignored in headless mode
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h3>
          {subtitle && (
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{subtitle}</p>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          {actionsExtra}
          {csvRows && csvRows.length > 0 && (
            <button
              type="button"
              onClick={exportCsv}
              className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-md border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300"
              title="Download CSV"
            >
              <Download className="w-3.5 h-3.5" /> CSV
            </button>
          )}
          <button
            type="button"
            onClick={copyLink}
            className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-md border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300"
            title="Copy permalink"
          >
            <Link2 className="w-3.5 h-3.5" /> {copied ? "Copied" : "Link"}
          </button>
          <button
            type="button"
            onClick={() => setNotebookDrawerOpen(true, { view: viewId, title, params: pinParams })}
            className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-md bg-indigo-600 hover:bg-indigo-500 text-white"
            title="Pin to Lab Notebook"
          >
            <Pin className="w-3.5 h-3.5" /> Pin
          </button>
        </div>
      </div>
      {children}
    </div>
  );
};
