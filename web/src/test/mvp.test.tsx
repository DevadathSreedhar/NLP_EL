import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  AKSHARA_VS_GRAPHEME_NOTE,
  countAksharas,
  countCodepoints,
  countGraphemes,
  segmentAksharasKn,
  truncateByGrapheme,
} from "../utils/akshara";
import { M1Pipeline } from "../modules/M1Pipeline";
import { M2Coverage } from "../modules/M2Coverage";
import { api } from "../api/client";

describe("Kannada akshara & Intl.Segmenter utilities", () => {
  it("computes aksharas, graphemes, and codepoints accurately", () => {
    expect(segmentAksharasKn("ಕನ್ನಡ")).toEqual(["ಕ", "ನ್ನ", "ಡ"]);
    expect(countAksharas("ಕನ್ನಡ")).toBe(3);
    expect(countCodepoints("ಕನ್ನಡ")).toBe(5);
    expect(countGraphemes("ಸ್ವಾತಂತ್ರ್ಯ")).toBeGreaterThanOrEqual(3);
    expect(countAksharas("ಸ್ವಾತಂತ್ರ್ಯ")).toBe(3);
    expect(truncateByGrapheme("ಕನ್ನಡ ಭಾಷೆ", 4)).toContain("…");
    expect(AKSHARA_VS_GRAPHEME_NOTE).toContain("Intl.Segmenter");
  });
});

describe("M1 Stage Stepper & M2 Coverage Marker", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("toggles pipeline stages in M1 and updates KPIs", async () => {
    vi.spyOn(api, "getMeta").mockResolvedValue({
      corpus_version: "1.0.0",
      domains: ["wiki"],
      default_config_hash: "stdhash",
      stages: [
        { id: "S0", name: "raw", title: "Raw", rationale: "", params_schema: {} },
        { id: "S1", name: "markup_strip", title: "Markup", rationale: "", params_schema: {} },
        { id: "S2", name: "unicode_norm", title: "Unicode", rationale: "", params_schema: {} },
        { id: "S3", name: "joiner_policy", title: "Joiners", rationale: "", params_schema: {} },
        { id: "S4", name: "punct_policy", title: "Punct", rationale: "", params_schema: {} },
        { id: "S5", name: "numeral_policy", title: "Numerals", rationale: "", params_schema: {} },
        { id: "S6", name: "script_filter", title: "Script", rationale: "", params_schema: {} },
        { id: "S7", name: "dedup", title: "Dedup", rationale: "", params_schema: {} },
        { id: "S8", name: "short_noise_filter", title: "Noise", rationale: "", params_schema: {} },
        { id: "S9", name: "min_freq_flag", title: "Flag", rationale: "", params_schema: {} },
      ],
      presets: {
        raw: { hash: "rawhash", stages: {} as any },
        minimal: { hash: "minhash", stages: {} as any },
        standard: { hash: "stdhash", stages: {} as any },
        aggressive: { hash: "agghash", stages: {} as any },
      },
    });
    vi.spyOn(api, "runPipeline").mockImplementation(async (body) => {
      const s6On = body.stages?.S6?.enabled ?? true;
      return {
        config_hash: s6On ? "stdhash" : "nos6hash",
        job_id: null,
        result: {
          total_elapsed_ms: 12,
          domains: {
            wiki: {
              tokens: s6On ? 1000 : 1250,
              types: 400,
              ttr: 0.4,
              hapax_pct: 50,
              cached: false,
              elapsed_ms: 10,
            },
          },
        },
      };
    });
    vi.spyOn(api, "getWaterfall").mockResolvedValue({ stages: [] });
    vi.spyOn(api, "getRemoved").mockResolvedValue({ items: [] });
    vi.spyOn(api, "getDiff").mockResolvedValue({ lines: [] });

    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <M1Pipeline />
      </QueryClientProvider>
    );

    await waitFor(() => expect(screen.getByTestId("kpi-tokens-wiki")).toHaveTextContent("1,000"));
    fireEvent.click(screen.getByRole("button", { name: "Toggle S6" }));
    await waitFor(() => expect(screen.getByTestId("kpi-tokens-wiki")).toHaveTextContent("1,250"));
  });

  it("updates M2 coverage marker readout on slider change", async () => {
    vi.spyOn(api, "getFreq").mockResolvedValue({ tokens: 5000, types: 1000, hapax_pct: 40, total_matching: 1000, rows: [] });
    vi.spyOn(api, "getCoverage").mockResolvedValue({ types: 1000, targets: [], curve: [] });
    vi.spyOn(api, "getCoverageInverse").mockImplementation(async (_h, _d, opts) =>
      opts.n != null
        ? { top_n: opts.n, coverage_pct: opts.n >= 500 ? 75.5 : 40.0, vocab_pct: 50 }
        : { types_needed: 120, coverage_pct: 50 }
    );

    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <M2Coverage />
      </QueryClientProvider>
    );

    const slider = screen.getByLabelText("Coverage rank marker");
    fireEvent.change(slider, { target: { value: "500" } });
    await waitFor(() =>
      expect(screen.getByTestId("coverage-marker-readout")).toHaveTextContent("75.50% coverage")
    );
  });
});
