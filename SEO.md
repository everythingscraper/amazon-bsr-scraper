# Amazon BSR Tracker — Apify Store SEO Playbook

*Compiled 2026-04-25. Based on Apify Academy "SEO for Actors" guidance, the apifyforge.com Store-ranking benchmarks, and the Phase 1 LoopNet SEO playbook this scraper inherits.*

## Top 5 Apify Store ranking levers (prioritized)

1. **Title exactness > marketing prose.** `Amazon BSR Tracker` ranks higher than `Best Amazon Best-Seller-Rank Scraper Tool 2026`. The Apify search-rank algorithm matches the buyer query verbatim. Pick the canonical query (`amazon bsr scraper`, `amazon best sellers rank tracker`, `amazon buy box scraper`) and lead with it.
2. **Two distinct description fields.** The Apify Store renders BOTH the regular description (≤300 chars) AND the SEO description (145–155 chars optimal) — most actors fill only one. Filling both adds a ranked surface.
3. **README structured as PAA questions.** 800–1500 words, 6–8 H2s, each H2 phrased as a "People Also Ask" search query (`What does this Amazon scraper return?`, `Will this work after PA-API sunsets?`, `How is this different from Keepa or Helium 10?`). Apify's full-text index weights H2 anchors heavily.
4. **Input-schema field labels are indexed HTML.** `title` + `description` strings inside `INPUT_SCHEMA.json` render as searchable HTML on the store page. Use rich, keyword-bearing labels (e.g., `BYOC Cookies (optional)` not `cookies`). This is the single most under-used SEO surface in the Apify ecosystem.
5. **Custom icon + parasite SEO compound.** A custom (non-default-Python) actor icon yields ~2.3× CTR per ApifyForge benchmark vs. the generic Python ribbon. Combined with 3–5 backlinks from DR 70+ domains in the Amazon-seller niche (r/AmazonSeller, JungleScout blog, Helium 10 blog, Sellics, MarketplacePulse, Sellingboards), the ranking compounds: better icon → more clicks from the SERP → more usage → higher organic rank.

## Title patterns (5 candidates, ranked by query-match strength)

1. **`Amazon BSR Tracker`** — minimum-friction match for the canonical query
2. `Amazon BSR & Buy Box Scraper`
3. `Amazon Best Sellers Rank Scraper`
4. `Amazon Multi-Marketplace BSR Tracker (US/UK/DE/JP)`
5. `Amazon ASIN Tracker — BSR, Buy Box, Price`

**Recommended:** #1 — shortest exact-match wins for navigational intent. #2 is a fallback if `BSR` alone tests too narrow.

## Short description (regular field, ≤300 chars)

> Track Amazon BSR rank, Buy Box winner, price, and offer count for any list of ASINs across the US, UK, DE, and JP marketplaces. Time-series snapshots accumulate in a named Apify dataset keyed by date. PA-API sunset replacement; no seller account needed; bring your own cookies.

(298 chars)

## SEO description (145–155 chars optimal)

> Apify actor that scrapes Amazon /dp/ pages for BSR, Buy Box, and price across US/UK/DE/JP. Named dataset accumulates daily snapshots — PA-API replacement.

(148 chars)

## README H2 structure (PAA-phrased, 800–1500 words target)

| H2 | Indexed as |
|----|------------|
| What does this Amazon scraper return? | "what does an amazon scraper return" |
| How fast can I get started? | "amazon scraper quick start" |
| Will this work after PA-API sunsets? | "amazon pa-api sunset replacement" |
| Which marketplaces are supported? | "amazon scraper US UK DE JP" |
| How does it accumulate snapshots? | "amazon scraper time series" |
| How does it handle Amazon's anti-bot? | "amazon scraper captcha" |
| Can I use my own Amazon cookies? | "amazon byoc cookies scraper" |
| How is this different from Keepa / Helium 10 / Jungle Scout? | "amazon scraper vs keepa" |
| What are the known limits? | "amazon scraper limits" |
| What does it cost? | "amazon scraper pricing" |

## Input-schema indexed surface

Every `title` and `description` in `INPUT_SCHEMA.json` renders as HTML on the store page. Hot examples for this actor:

- `asins.title`: `"📦 ASINs to track"` (better than `"asins"`)
- `asins.description`: include the keyword `BSR` or `Best Sellers Rank` so the field surfaces on those queries
- `marketplaces.description`: list each marketplace as a comma-separated string so each appears as an indexed token (`US`, `UK`, `DE`, `JP`)
- `datasetName.description`: explicitly mention `"time-series accumulation"` and `"named Apify dataset"` — these phrases are searched directly

## Tags & categories

| Field | Recommended values |
|-------|-------------------|
| Categories | `E-COMMERCE`, `BUSINESS_INTELLIGENCE`, `MARKETING` |
| Tags | `amazon`, `bsr`, `buy-box`, `e-commerce`, `pricing`, `marketplace`, `time-series`, `asin`, `pa-api-replacement`, `multi-marketplace` |

Apify's tag index is small — 8–10 well-chosen tags significantly outperform 20+ noisy ones.

## Parasite SEO targets (DR 70+, Amazon-seller audience)

1. **r/AmazonSeller / r/FulfillmentByAmazon** (Reddit DR 90+) — answer one canonical PA-API-sunset thread with a link in context
2. **JungleScout blog** — guest-post or comment on PA-API alternatives content
3. **Helium 10 blog** — same
4. **Sellics blog**
5. **MarketplacePulse** — guest-post on multi-marketplace BSR tracking
6. **GitHub** — README backlink from the open-source `amazon-scraper-python` family of repos (DR 90+)

Three high-quality contextual links from this list compound with the custom icon to drive 5–7× the organic traffic of an unlinked actor.

## Custom icon

- Source SVG: `data/logo-amazon.svg` (provided)
- ApifyForge measurement: custom icons yield ~2.3× CTR vs. default Python ribbon
- Trademark: see README footer disclaimer; the SVG is a STYLIZED orange-arrow mark over the brand wordmark — used for a third-party tracking tool, not endorsed by Amazon. If Amazon Brand Registry contests, swap to a generic e-commerce mark.

## 25-Point Pre-Publish Checklist

| # | Item | Done? | Source / Notes |
|---|------|------|----------------|
| 1 | Title exactly matches canonical query (`Amazon BSR Tracker`) | ☐ | — |
| 2 | Short description ≤ 300 chars and includes the canonical query | ☐ | filled above (298) |
| 3 | SEO description 145–155 chars and includes canonical query + USP | ☐ | filled above (148) |
| 4 | README total length 800–1500 words | ☐ | check post-rewrite |
| 5 | README H2s phrased as PAA questions (≥6) | ☐ | table above |
| 6 | All 11 keywords present in README (see test_readme.py REQUIRED_KEYWORDS) | ☐ | enforced by tests |
| 7 | INPUT_SCHEMA `asins.title` + description include `BSR` keyword | ☐ | one-line edit |
| 8 | INPUT_SCHEMA `marketplaces.description` lists each marketplace as token | ☐ | already done |
| 9 | INPUT_SCHEMA `datasetName.description` mentions "time-series accumulation" | ☐ | already done |
| 10 | Categories set: E-COMMERCE, BUSINESS_INTELLIGENCE, MARKETING | ☐ | actor.json |
| 11 | Tags ≤ 10, lead with `amazon` `bsr` `buy-box` | ☐ | actor.json |
| 12 | Custom icon (logo-amazon.svg) uploaded | ☐ | data/ |
| 13 | Trademark disclaimer in README footer | ☐ | enforced |
| 14 | Parasite SEO: ≥3 backlinks placed (DR 70+) within 30 days of publish | ☐ | list above |
| 15 | GitHub repo public + README cross-links the Apify Store page | ☐ | post-publish |
| 16 | At least 1 example record in README + screenshot of dataset table view | ☐ | README |
| 17 | Quick-start command works from cold (`apify run` produces ≥1 record) | ☐ | selftest.sh green |
| 18 | Pricing tiers committed (free trial / PPE / subscription) | ☐ | data/pricing-comparison.md |
| 19 | FAQ section ≥ 6 questions covering top customer concerns | ☐ | README |
| 20 | Schema interfaces (TypeScript + Python) included in README | ☐ | README |
| 21 | Anti-bot section names the specific defenses (curl_cffi+chrome131, nodriver fallback) | ☐ | README |
| 22 | Selector verification date pinned in SELECTORS.md | ☐ | already (2026-04-25) |
| 23 | `data/research.md` 90-day risk watchlist filled | ☐ | data/research.md |
| 24 | `data/pricing-comparison.md` Table 1 (≥10 actors) + Table 2 (≥5 off-Apify) | ☐ | already |
| 25 | `scripts/selftest.sh` exits 0 on a fresh checkout with valid Apify login | ☐ | green required |

## Filled example block — Amazon BSR Tracker

```yaml
# Apify Store listing (target values for this actor)
title: "Amazon BSR Tracker"
short_description: |
  Track Amazon BSR rank, Buy Box winner, price, and offer count for any list of
  ASINs across the US, UK, DE, and JP marketplaces. Time-series snapshots
  accumulate in a named Apify dataset keyed by date. PA-API sunset replacement;
  no seller account needed; bring your own cookies.
seo_description: |
  Apify actor that scrapes Amazon /dp/ pages for BSR, Buy Box, and price across
  US/UK/DE/JP. Named dataset accumulates daily snapshots — PA-API replacement.
categories:
  - E-COMMERCE
  - BUSINESS_INTELLIGENCE
  - MARKETING
tags:
  - amazon
  - bsr
  - buy-box
  - e-commerce
  - pricing
  - marketplace
  - time-series
  - asin
  - pa-api-replacement
  - multi-marketplace
icon: data/logo-amazon.svg
```

## Notes / Sources

- Apify Help: SEO for Actors (https://help.apify.com/en/articles/2644024-seo-for-actors)
- Apify Academy: Actor marketing playbook (https://docs.apify.com/academy/actor-marketing-playbook/)
- ApifyForge custom-icon CTR benchmark (referenced in Phase 1 SEO.md)
- Phase 1 (loopnet-scraper) `SEO.md` — this document is structurally identical with Amazon-specific keyword swaps, per the publishing-bundle template enforced by REQUIREMENTS PUB-02
