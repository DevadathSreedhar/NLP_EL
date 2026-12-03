import { expect, test } from "@playwright/test";

const ARTIFACT_DIR =
  "C:/Users/Sreedhar Prasad/.gemini/antigravity/brain/8e423e3a-b1a4-4628-86a9-b043e14b6a29";

test("full E2E flow: M1 toggle -> KPI delta -> M0..M6 -> WordCard -> Notebook Pin -> Report Export", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));

  await page.goto("/");
  await expect(page.getByText("Kannada Corpus Observatory")).toBeVisible();

  // M1: Wait for KPI cards (using web/news/lit/wiki)
  const webTokens = page.getByTestId("kpi-tokens-web");
  await expect(webTokens).toBeVisible({ timeout: 30_000 });
  const beforeText = (await webTokens.innerText()).trim();
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${ARTIFACT_DIR}/m1_pipeline.png`, fullPage: false });

  // Toggle S6 OFF -> KPI token count for web must increase (includes Latin/mixed/other tokens)
  await page.getByRole("button", { name: "Toggle S6" }).click();
  await expect(webTokens).not.toHaveText(beforeText, { timeout: 30_000 });
  const afterToggleText = (await webTokens.innerText()).trim();
  expect(afterToggleText).not.toBe(beforeText);

  // Toggle S6 back ON
  await page.getByRole("button", { name: "Toggle S6" }).click();
  await expect(webTokens).toHaveText(beforeText, { timeout: 30_000 });

  // M0: Audit
  await page.getByRole("button", { name: /M0\s*Audit/i }).click();
  await expect(page.getByText(/Format Audit/i)).toBeVisible({ timeout: 25_000 });
  await page.screenshot({ path: `${ARTIFACT_DIR}/m0_audit.png`, fullPage: false });

  // M2: Frequency & Coverage + Word Card
  await page.getByRole("button", { name: /M2\s*Coverage/i }).click();
  await expect(page.getByTestId("coverage-marker-readout")).toBeVisible({ timeout: 45_000 });
  const firstWordBtn = page
    .locator("div.grid button[lang='kn']")
    .filter({ hasNotText: "<NUM>" })
    .first();
  await expect(firstWordBtn).toBeVisible({ timeout: 45_000 });
  await firstWordBtn.click();
  await expect(page.getByText("Word Card", { exact: true })).toBeVisible({ timeout: 45_000 });
  await expect(page.getByText("Orthographic Segmentation")).toBeVisible({ timeout: 45_000 });
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${ARTIFACT_DIR}/m2_wordcard.png`, fullPage: false });
  await page.getByRole("button", { name: "Close word card" }).click();

  // M3: Zipf & Heaps
  await page.getByRole("button", { name: /M3\s*Zipf\/Heaps/i }).click();
  await expect(page.getByText(/Zipf Rank-Frequency/i)).toBeVisible({ timeout: 45_000 });
  await expect(page.locator("text=OLS s:").locator("..")).not.toContainText("—", { timeout: 60_000 });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: `${ARTIFACT_DIR}/m3_zipf_heaps.png`, fullPage: false });

  // M4: Domain Comparison
  await page.getByRole("button", { name: /M4\s*Compare/i }).click();
  await expect(page.getByText(/Jensen-Shannon Divergence/i)).toBeVisible({ timeout: 60_000 });
  await expect(page.locator(".js-plotly-plot svg .yaxislayer-above text").first()).toBeVisible({
    timeout: 60_000,
  });
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${ARTIFACT_DIR}/m4_compare.png`, fullPage: false });

  // M5: Morphology Lens
  await page.getByRole("button", { name: /M5\s*Morphology/i }).click();
  await expect(page.getByText(/Root Explorer/i)).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/Gold accuracy:/i)).toBeVisible({ timeout: 60_000 });
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${ARTIFACT_DIR}/m5_morphology.png`, fullPage: false });

  // M6: Segmentation Arena & Annotation Mode
  await page.getByRole("button", { name: /M6\s*Segment/i }).click();
  await expect(page.getByText(/Parallel Sentence Segmentation Arena/i)).toBeVisible({ timeout: 25_000 });
  await page.getByRole("button", { name: "Annotation Mode" }).click();
  await expect(page.getByText(/Candidate 1 \/ 497/i)).toBeVisible({ timeout: 25_000 });
  await page.screenshot({ path: `${ARTIFACT_DIR}/m6_segment.png`, fullPage: false });

  // Pin to Notebook -> verify in M10 -> Export Report
  await page.getByRole("button", { name: /Pin to Notebook/i }).click();
  await page.getByPlaceholder(/e\.g\., Impact of S6/i).fill("Playwright E2E Observation");
  await page.getByPlaceholder(/Record observed numbers/i).fill("S6 script filter removes Latin/mixed noise tokens cleanly.");
  await page.getByPlaceholder(/Explain linguistic/i).fill("Web domain contains higher code-mixing than literary Wikisource.");
  await page.getByRole("button", { name: "Save to Lab Notebook" }).click();

  await page.getByRole("button", { name: /M10\s*Notebook/i }).click();
  await expect(page.getByText("Playwright E2E Observation").first()).toBeVisible({ timeout: 15_000 });
  await page.screenshot({ path: `${ARTIFACT_DIR}/m10_notebook.png`, fullPage: false });

  // Clean up test entry or leave? Let's test Export Report Bundle!
  await page.getByRole("button", { name: "Export Report Bundle" }).click();
  await expect(page.getByText(/Report built at/i)).toBeVisible({ timeout: 60_000 });

  expect(errors).toEqual([]);
});
