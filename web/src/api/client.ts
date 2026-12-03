export type StageId =
  | "S0"
  | "S1"
  | "S2"
  | "S3"
  | "S4"
  | "S5"
  | "S6"
  | "S7"
  | "S8"
  | "S9";

export interface StageConfig {
  enabled: boolean;
  params: Record<string, unknown>;
}

export type PipelineStagesMap = Record<StageId, StageConfig>;

export interface StageMeta {
  id: StageId;
  name: string;
  title: string;
  rationale: string;
  params_schema: Record<string, unknown>;
}

export interface MetaResponse {
  corpus_version: string;
  domains: string[];
  default_config_hash: string;
  stages: StageMeta[];
  presets: Record<string, { hash: string; stages: PipelineStagesMap }>;
}

const API_BASE = "/api/v1";

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`API ${res.status}: ${txt}`);
  }
  return (await res.json()) as T;
}

export const api = {
  getHealth: () => fetchJson<{ status: string; version: string }>("/health"),
  getMeta: () => fetchJson<MetaResponse>("/meta"),
  getAudit: () => fetchJson<Record<string, any>>("/audit"),

  runPipeline: (body: {
    stages?: PipelineStagesMap;
    preset?: string;
    domains?: string[];
    async_mode?: boolean;
  }) =>
    fetchJson<{ config_hash: string; job_id: string | null; result: Record<string, any> | null }>(
      "/pipeline/run",
      { method: "POST", body: JSON.stringify(body) }
    ),

  getSummary: (hash: string, domains?: string[]) =>
    fetchJson<Record<string, any>>(
      `/pipeline/${hash}/summary${domains?.length ? `?domains=${domains.join(",")}` : ""}`
    ),

  getWaterfall: (hash: string, domain: string) =>
    fetchJson<Record<string, any>>(`/pipeline/${hash}/waterfall?domain=${encodeURIComponent(domain)}`),

  getRemoved: (hash: string, stage: StageId, domain: string, page = 1, q = "", sort = "freq_desc") =>
    fetchJson<Record<string, any>>(
      `/pipeline/${hash}/removed?stage=${stage}&domain=${encodeURIComponent(domain)}&page=${page}&page_size=50&q=${encodeURIComponent(q)}&sort=${sort}`
    ),

  getDiff: (domain: string, configB: string, configA?: string, randomDoc = 0) =>
    fetchJson<Record<string, any>>(
      `/diff?domain=${encodeURIComponent(domain)}&config_b=${configB}${configA ? `&config_a=${configA}` : ""}&random=${randomDoc}`
    ),

  getFreq: (
    hash: string,
    domain: string,
    page = 1,
    pageSize = 100,
    q = "",
    isRegex = false,
    sort = "freq_desc"
  ) =>
    fetchJson<Record<string, any>>(
      `/freq?hash=${hash}&domain=${encodeURIComponent(domain)}&page=${page}&page_size=${pageSize}&q=${encodeURIComponent(q)}&regex=${isRegex}&sort=${sort}`
    ),

  getWordCard: (token: string, hash: string, domain = "all") =>
    fetchJson<Record<string, any>>(
      `/word/${encodeURIComponent(token)}?hash=${hash}&domain=${encodeURIComponent(domain)}`
    ),

  getCoverage: (hash: string, domain: string) =>
    fetchJson<Record<string, any>>(`/coverage?hash=${hash}&domain=${encodeURIComponent(domain)}`),

  getCoverageInverse: (hash: string, domain: string, opts: { n?: number; pct?: number }) => {
    const q = opts.n != null ? `n=${opts.n}` : `pct=${opts.pct ?? 50}`;
    return fetchJson<Record<string, any>>(
      `/coverage/inverse?hash=${hash}&domain=${encodeURIComponent(domain)}&${q}`
    );
  },

  getZipf: (hash: string, domain: string, rMin?: number, rMax?: number) => {
    const extra = `${rMin ? `&r_min=${rMin}` : ""}${rMax ? `&r_max=${rMax}` : ""}`;
    return fetchJson<Record<string, any>>(
      `/zipf?hash=${hash}&domain=${encodeURIComponent(domain)}${extra}`
    );
  },

  getHeaps: (hash: string, domain: string, raw = false) =>
    fetchJson<Record<string, any>>(
      `/heaps?hash=${hash}&domain=${encodeURIComponent(domain)}&raw=${raw}`
    ),

  getLengths: (hash: string, domain: string, metric: "aksharas" | "graphemes" | "codepoints") =>
    fetchJson<Record<string, any>>(
      `/lengths?hash=${hash}&domain=${encodeURIComponent(domain)}&metric=${metric}`
    ),

  getAbbreviationLaw: (
    hash: string,
    domain: string,
    metric: "aksharas" | "graphemes" | "codepoints"
  ) =>
    fetchJson<Record<string, any>>(
      `/lengths/abbreviation?hash=${hash}&domain=${encodeURIComponent(domain)}&metric=${metric}`
    ),

  getCompare: (hash: string, matched = true) =>
    fetchJson<Record<string, any>>(`/compare?hash=${hash}&matched=${matched}`),

  getLogOdds: (hash: string, a: string, b: string, top = 50) =>
    fetchJson<Record<string, any>>(
      `/compare/logodds?hash=${hash}&a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}&top=${top}`
    ),

  getKwic: (q: string, domain = "all", isRegex = false, sortBy = "center", offset = 0) =>
    fetchJson<Record<string, any>>(
      `/kwic?q=${encodeURIComponent(q)}&domain=${encodeURIComponent(domain)}&regex=${isRegex}&sort_by=${sortBy}&offset=${offset}`
    ),

  getScriptHeatmap: (domain = "all") =>
    fetchJson<Record<string, any>>(`/script/heatmap?domain=${encodeURIComponent(domain)}`),

  getScriptWorstDocs: (domain = "all") =>
    fetchJson<Record<string, any>>(`/script/worst-docs?domain=${encodeURIComponent(domain)}`),

  getMorphStem: (q: string, hash: string) =>
    fetchJson<Record<string, any>>(`/morph/stem?q=${encodeURIComponent(q)}&hash=${hash}`),

  getMorphReduction: (hash: string) =>
    fetchJson<Record<string, any>>(`/morph/reduction?hash=${hash}`),

  getMorphSpm: (vocab: number) => fetchJson<Record<string, any>>(`/morph/spm?vocab=${vocab}`),

  getSegSample: (domain?: string, difficulty?: string) =>
    fetchJson<Record<string, any>>(
      `/seg/sample?limit=500${domain ? `&domain=${encodeURIComponent(domain)}` : ""}${difficulty ? `&difficulty=${encodeURIComponent(difficulty)}` : ""}`
    ),

  compareSeg: (text: string) =>
    fetchJson<Record<string, any>>("/seg/compare", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),

  saveSegAnnotation: (body: {
    candidate_id: string;
    annotator: string;
    gold_offsets: number[];
    adjudicated?: boolean;
    notes?: string;
  }) => fetchJson<Record<string, any>>("/seg/annotations", { method: "POST", body: JSON.stringify(body) }),

  getSegEval: (annotator?: string, adjudicated = true) =>
    fetchJson<Record<string, any>>(
      `/seg/eval?adjudicated=${adjudicated}${annotator ? `&annotator=${encodeURIComponent(annotator)}` : ""}`
    ),

  listNotebook: () => fetchJson<{ entries: Record<string, any>[] }>("/notebook/entries"),
  createNotebook: (entry: Record<string, unknown>) =>
    fetchJson<Record<string, any>>("/notebook/entries", {
      method: "POST",
      body: JSON.stringify(entry),
    }),
  updateNotebook: (id: number, patch: Record<string, unknown>) =>
    fetchJson<Record<string, any>>(`/notebook/entries/${id}`, {
      method: "PUT",
      body: JSON.stringify(patch),
    }),
  deleteNotebook: (id: number) =>
    fetchJson<Record<string, any>>(`/notebook/entries/${id}`, { method: "DELETE" }),

  exportReport: (config_hash?: string) =>
    fetchJson<Record<string, any>>("/export/report", {
      method: "POST",
      body: JSON.stringify({ config_hash, include_pdf: true }),
    }),
  exportPhase2: (config_hash?: string) =>
    fetchJson<Record<string, any>>("/export/phase2", {
      method: "POST",
      body: JSON.stringify({ config_hash, seed: 42 }),
    }),
};
