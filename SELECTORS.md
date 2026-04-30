# Amazon PDP Selectors (verified per INFRA-11 / D-12)

**Verified:** 2026-04-25
**Method:** Live captures via curl_cffi `impersonate=chrome131` + warmup homepage hit (mirrors the production fetcher path); DOM inspected with BeautifulSoup + lxml.
**ASINs used:**
- US: `B0BDHB9Y8H` — https://www.amazon.com/dp/B0BDHB9Y8H (Apple AirPods 3rd Gen)
- UK: `B0CHX1W1XY` — https://www.amazon.co.uk/dp/B0CHX1W1XY (Apple iPhone 15 128 GB)
- DE: `B0CHX1W1XY` — https://www.amazon.de/dp/B0CHX1W1XY (Apple iPhone 15 128 GB)
- JP: deferred (no live capture — registry placeholder retained from research)

## Live-capture finding (CRITICAL)

Static HTML returned by `curl_cffi(impersonate=chrome131)` against `/dp/{ASIN}` returns **the page shell + `#productTitle` + `#landingImage` + JSON `offers` blob** but the **price feature div + Best Sellers Rank table are populated client-side** (post-hydration). Without cookies / without JS, BSR + final price are NOT in the response body.

**Implication:** The extractor is selector-correct against full PDPs (synthetic test fixtures `amazon_*_dp_test.html` cover the post-hydration markup), but live curl_cffi captures `amazon_*_dp_clean.html` will yield `bsr_rank=None`, `price=None` for most ASINs without a primed session.

**Production path:**
1. **BYOC cookies** (D-08) — when the user supplies an Amazon session cookie set, hydrated markup is returned by `curl_cffi`.
2. **nodriver fallback** — Plan 02-02's `nodriver_fallback_fetch` is the escape hatch; main loop currently gates it on captcha/WAF only (CD-08). For full-data runs without BYOC, an operator can change the gate to also escalate when `bsr_rank` AND `price` come back null after curl_cffi (selector-drift canary).

This finding is recorded in `data/research.md` under "Anti-bot findings" and is the primary 90-day risk.

## Shared selectors (stable across US / UK / DE)

- **Title**: `#productTitle`
- **Main image**: `#landingImage[src]`
- **Price container** (try in order):
  1. `#corePriceDisplay_desktop_feature_div .a-offscreen`
  2. `#corePrice_feature_div .a-offscreen`
  3. `#apex_desktop .a-offscreen`
  4. `#priceblock_ourprice` (legacy)
- **Buy Box "Sold by" / "Ships from"**:
  - Modern: `#tabular-buybox .tabular-buybox-text[tabular-attribute-name="Sold by"]`, `[tabular-attribute-name="Ships from"]`
  - Fallback: `#merchant-info` text matched with regex `Sold by\s+([^\.]+?)(?:\s+and\s+Fulfilled|\s*\.)` (and German: `Verkauf durch\s+...`)
- **BSR containers** (try in order):
  1. `#productDetails_detailBullets_sections1`
  2. `#detailBulletsWrapper_feature_div`
  3. `#detailBullets_feature_div`
- **Offer count**: anchor whose visible text matches `(See All|used & new)`; capture first integer.

## Localized BSR headings (closes A3)

| Marketplace | Heading strings (matched in priority order) |
|---|---|
| US | `Best Sellers Rank` |
| UK | `Best Sellers Rank` |
| DE | `Amazon Bestseller-Rang`, `Bestseller-Rang` |
| JP | `Amazon 売れ筋ランキング`, `売れ筋ランキング` *(deferred — no live capture)* |

## Notes / open items

- **Variation-ASIN redirects** — Amazon redirects parent ASINs to a child variant; the record reflects the user-supplied ASIN, NOT the redirect target (Open Question #7 — documented in README).
- **Single-offer items** lack the `(See All N offers)` link; extractor returns `offer_count=None` (not a crash).
- **DE rank text** uses `Nr. 78` (with non-breaking space + `Nr.`); the `_BSR_LINE_RE` regex is permissive enough but DE-specific match is via heading walk + structural ancestor parsing.
- **JP heading not live-verified** — registry retains research-derived placeholder. Plan 02-04 done-gate run on JP will validate; if mismatch, registry tightening is a Plan 02-04 collateral fix.
