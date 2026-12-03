# Data Sources & Licensing (`docs/DATA_SOURCES.md`)

- **Corpus version:** `1.0.0`
- **Sample mode:** `False`
- **Last updated:** `2026-12-03T16:23:07.016902+00:00`

## Policy
- **Academic Use Only:** Scraped news articles (`news`) are stored strictly locally for academic NLP research and must never be redistributed.
- **Open Licenses:** Kannada Wikipedia (`wiki`) is CC BY-SA 4.0; Kannada Wikisource (`lit`) is Public Domain / CC BY-SA; web slice (`web`) follows upstream open dataset licenses.

## Domain Inventory

| Domain | Source | License | Docs | Raw S0 Tokens | Raw Bytes | Legacy Excluded |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| `wiki` | Kannada Wikipedia | CC BY-SA 4.0 | 35,954 | 19,510,007 | 443,843,390 | 0 |
| `news` | Kannada News Portals | Academic Use Only (Non-Redistributable) | 17 | 1,514 | 29,963 | 0 |
| `web` | IndicCorp / Sangraha Kannada Web Slice | CC0 / Upstream Open License | 11,696 | 2,999,584 | 64,323,008 | 1 |
| `lit` | Kannada Wikisource (Public Domain) | Public Domain / CC BY-SA | 14,788 | 8,293,135 | 195,967,783 | 0 |

## Cross-Domain Overlap (`news` vs `web`)
- News docs indexed: 17
- Web docs checked: 11,696
- Near-duplicates in web matching news (MinHash Jaccard >= 0.85): 0 (0.00%)
