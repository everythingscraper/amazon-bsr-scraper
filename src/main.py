"""Amazon BSR scraper — curl_cffi (chrome JA3) + Apify residential proxy.

Per skills/curl-cffi-expert/SKILL.md: AWS WAF (Amazon) is the easiest tier;
real-Chrome TLS fingerprint + clean residential IP is enough to pass the
silent check. No browser, no JS — just the right TLS handshake and a
cookie-warmed Session.

Flow per marketplace:
  1. AsyncSession(impersonate="chrome", proxy=<sticky residential>)
  2. GET homepage → seat session cookies
  3. Concurrent GET /dp/{asin} (semaphore-bounded)
  4. Block detection → rotate residential session_id and retry pending ASINs
"""
from __future__ import annotations

import asyncio
import os
import random
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin

from apify import Actor
from bs4 import BeautifulSoup
from curl_cffi import AsyncSession
from curl_cffi.requests.errors import RequestsError
from loguru import logger

logger.remove()
logger.add(sys.stdout, level="INFO", colorize=False, enqueue=False, backtrace=False)
sys.stdout.reconfigure(line_buffering=True)


# --------------------------------------------------------------------------
# Marketplace registry — TLD, locale, BSR heading translations
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Marketplace:
    id: str
    tld: str
    country: str
    currency: str
    accept_language: str
    bsr_heading: tuple[str, ...]


_MARKETPLACES: dict[str, Marketplace] = {
    "US": Marketplace("US", "amazon.com",    "US", "USD", "en-US,en;q=0.9",
                      ("Best Sellers Rank",)),
    "UK": Marketplace("UK", "amazon.co.uk",  "GB", "GBP", "en-GB,en;q=0.9",
                      ("Best Sellers Rank",)),
    "DE": Marketplace("DE", "amazon.de",     "DE", "EUR", "de-DE,de;q=0.9,en;q=0.5",
                      ("Amazon Bestseller-Rang", "Bestseller-Rang")),
    "FR": Marketplace("FR", "amazon.fr",     "FR", "EUR", "fr-FR,fr;q=0.9,en;q=0.5",
                      ("Classement des meilleures ventes d'Amazon",
                       "Classement des meilleures ventes")),
    "IT": Marketplace("IT", "amazon.it",     "IT", "EUR", "it-IT,it;q=0.9,en;q=0.5",
                      ("Posizione nella classifica Bestseller di Amazon",
                       "Posizione nella classifica Bestseller")),
    "ES": Marketplace("ES", "amazon.es",     "ES", "EUR", "es-ES,es;q=0.9,en;q=0.5",
                      ("Clasificación en los más vendidos de Amazon",
                       "Clasificación en los más vendidos")),
    "NL": Marketplace("NL", "amazon.nl",     "NL", "EUR", "nl-NL,nl;q=0.9,en;q=0.5",
                      ("Plaats op bestsellerlijst",)),
    "JP": Marketplace("JP", "amazon.co.jp",  "JP", "JPY", "ja-JP,ja;q=0.9,en;q=0.5",
                      ("Amazon 売れ筋ランキング", "売れ筋ランキング")),
    "CA": Marketplace("CA", "amazon.ca",     "CA", "CAD", "en-CA,en;q=0.9",
                      ("Best Sellers Rank",)),
    "AU": Marketplace("AU", "amazon.com.au", "AU", "AUD", "en-AU,en;q=0.9",
                      ("Best Sellers Rank",)),
}

_ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")
# AWS WAF on Amazon ramps suspicion fast. Keep ≤2 req/s per residential IP
# (per 2026 best-practice consensus) — concurrency=2 + 1.2-2.5s jitter floor
# stays under the threshold while still being ~3x faster than sequential.
CONCURRENCY = 2
MAX_BURN = 3
PER_REQUEST_TIMEOUT = 30
REQUEST_JITTER = (1.2, 2.5)  # seconds between PDP fetches


# --------------------------------------------------------------------------
# Input validation
# --------------------------------------------------------------------------
def validate_input(inp: dict[str, Any]) -> dict[str, Any]:
    out = dict(inp or {})

    asins = out.get("asins") or []
    if not isinstance(asins, list) or not asins:
        raise ValueError("asins must be a non-empty list")
    for i, a in enumerate(asins):
        if not isinstance(a, str) or not _ASIN_RE.match(a):
            raise ValueError(f"asins[{i}]={a!r} is not a valid ASIN")

    marketplaces = out.get("marketplaces") or []
    if not isinstance(marketplaces, list) or not marketplaces:
        raise ValueError("marketplaces must be a non-empty list")
    for mm in marketplaces:
        if mm not in _MARKETPLACES:
            raise ValueError(f"marketplace {mm!r} not in {sorted(_MARKETPLACES)}")

    mx = int(out.get("maxSnapshots", 100))
    if not (1 <= mx <= 1000):
        raise ValueError(f"maxSnapshots out of bounds [1,1000]: {mx}")

    return {"asins": asins, "marketplaces": marketplaces, "maxSnapshots": mx}


def build_url(asin: str, mm: Marketplace) -> str:
    return f"https://www.{mm.tld}/dp/{asin}"


# --------------------------------------------------------------------------
# Block detection
# --------------------------------------------------------------------------
_CAPTCHA_NEEDLES = (
    'id="captchacharacters"', "/errors/validateCaptcha",
    "images-amazon.com/captcha/", "Type the characters you see",
    "Enter the characters you see below", "Geben Sie die angezeigten Zeichen",
    "Saisissez les caractères", "Robot Check",
)
_WAF_NEEDLES = (
    "awswaf.com", "aws-waf-token", "challenge.js?",
    "To discuss automated access to Amazon",
)
_DEGRADED_NEEDLES = (
    "Sorry! Something went wrong on our end",
    "We're sorry. The Web address you entered is not a functioning page",
)
_CONTINUE_NEEDLES = (
    "Continue shopping", "Weiter einkaufen", "Continuer mes achats",
    "Continúa comprando", "Continua con gli acquisti",
)


def is_blocked(html: str | None, status: int) -> str | None:
    if status in (403, 429, 503):
        return f"http_{status}"
    if not html:
        return "empty"
    for needle in _CAPTCHA_NEEDLES:
        if needle in html:
            return "amazon_captcha"
    for needle in _WAF_NEEDLES:
        if needle in html:
            return "amazon_waf"
    for needle in _DEGRADED_NEEDLES:
        if needle in html:
            return "amazon_degraded"
    return None


def is_continue_interstitial(html: str | None) -> bool:
    if not html or len(html) > 200_000:
        return False
    return any(n in html for n in _CONTINUE_NEEDLES)


# --------------------------------------------------------------------------
# Field extraction — title / price / BSR / buy-box
# --------------------------------------------------------------------------
_PRICE_CONTAINERS = (
    "#corePriceDisplay_desktop_feature_div",
    "#corePrice_feature_div",
    "#apex_desktop",
    "#priceblock_ourprice",
)
_PRICE_FALLBACKS = (
    ".a-price.apex-price-to-pay-value .a-offscreen",
    ".a-price.priceToPay .a-offscreen",
    "span.priceToPay .a-offscreen",
    "#apex_desktop .a-offscreen",
)
_BSR_CONTAINERS = (
    "#productDetails_detailBullets_sections1",
    "#productDetails_techSpec_section_1",
    "#detailBulletsWrapper_feature_div",
    "#detailBullets_feature_div",
    "#productDetailsWithModules_feature_div",
    "#prodDetails",
    "#detailBullets",
)
# Optional `#`/`Nr.`/`Nº` prefix so primary "67 in Books" matches.
# Excludes `(` `)` from category capture so "(See Top 100 in Books)" doesn't leak.
_BSR_LINE_RE = re.compile(
    r"(?:#\s*|Nr\.\s*|Nº\s*)?([\d][\d\.,]{0,7})\s+(?:in|en|im)\s+"
    r"([^\(\)\n#]{1,80}?)(?:\s*\(|\s*\)|\s*#|$|\s*Nr\.|\s*Nº)",
    re.IGNORECASE,
)
_BSR_TOP_NOISE_RE = re.compile(r"see\s+top\b", re.IGNORECASE)


def _text(el) -> str | None:
    if el is None:
        return None
    t = el.get_text(" ", strip=True)
    return t or None


def _is_sponsored(el) -> bool:
    cur = el
    while cur is not None and getattr(cur, "name", None):
        eid = (cur.get("id") or "") if hasattr(cur, "get") else ""
        cls = " ".join(cur.get("class") or []) if hasattr(cur, "get") else ""
        dct = (cur.get("data-component-type") or "") if hasattr(cur, "get") else ""
        if eid.startswith(("sp_", "sponsored")) or "sp_" in eid:
            return True
        low = (cls + " " + dct).lower()
        if "sponsored" in low or "carousel" in low or "sp-" in low:
            return True
        cur = cur.parent
    return False


def _extract_price(soup) -> str | None:
    for sel in _PRICE_CONTAINERS:
        c = soup.select_one(sel)
        if c is None or _is_sponsored(c):
            continue
        off = c.select_one(".a-offscreen")
        if off is None or _is_sponsored(off):
            continue
        if (txt := _text(off)):
            return txt
    for sel in _PRICE_FALLBACKS:
        for off in soup.select(sel):
            if _is_sponsored(off):
                continue
            if (txt := _text(off)):
                return txt
    return None


def _bsr_blobs(soup, mm: Marketplace) -> list[str]:
    blobs: list[str] = []
    for sel in _BSR_CONTAINERS:
        el = soup.select_one(sel)
        if el is None:
            continue
        for heading in mm.bsr_heading:
            for node in el.find_all(string=lambda s, h=heading: s and h in s):
                ancestor = node.find_parent(["li", "tr", "td"]) or node.parent
                if ancestor is not None:
                    blob = ancestor.get_text(" ", strip=True)
                    if blob:
                        blobs.append(blob)
        if blobs:
            return blobs

    # Whole-soup fallback for unconventional layouts.
    for heading in mm.bsr_heading:
        for node in soup.find_all(string=lambda s, h=heading: s and h in s):
            ancestor = (
                node.find_parent(["li", "tr", "td"])
                or node.find_parent("div")
                or node.parent
            )
            if ancestor is None:
                continue
            blob = ancestor.get_text(" ", strip=True)
            if 0 < len(blob) < 4000:
                blobs.append(blob)
        if blobs:
            return blobs
    return blobs


def _extract_bsr(soup, mm: Marketplace) -> tuple[int | None, str | None, list[dict]]:
    blobs = _bsr_blobs(soup, mm)
    if not blobs:
        return (None, None, [])
    primary_rank: int | None = None
    primary_cat: str | None = None
    all_ranks: list[dict] = []
    seen: set[tuple[int, str]] = set()
    for blob in blobs:
        for m in _BSR_LINE_RE.finditer(blob):
            preceding = blob[max(0, m.start() - 15):m.start()]
            if _BSR_TOP_NOISE_RE.search(preceding):
                continue
            try:
                rnum = int(m.group(1).replace(",", "").replace(".", ""))
            except ValueError:
                continue
            cat = m.group(2).strip().rstrip(",").strip()
            if not cat:
                continue
            key = (rnum, cat.lower())
            if key in seen:
                continue
            seen.add(key)
            all_ranks.append({"rank": rnum, "category": cat})
            if primary_rank is None:
                primary_rank, primary_cat = rnum, cat
    return (primary_rank, primary_cat, all_ranks)


def _extract_buybox(soup) -> dict:
    sold_by: str | None = None
    ships_from: str | None = None

    tabular = soup.select_one("#tabular-buybox")
    if tabular is not None:
        for el in tabular.select(".tabular-buybox-text"):
            attr = el.get("tabular-attribute-name") or ""
            val = _text(el)
            if attr == "Ships from":
                ships_from = val
            elif attr == "Sold by":
                sold_by = val

    if sold_by is None:
        merchant = soup.select_one("#merchant-info")
        if merchant is not None:
            txt = _text(merchant) or ""
            for pat in (
                r"Sold by\s+([^\.]+?)(?:\s+and\s+Fulfilled|\s*\.|\s*$)",
                r"Verkauf durch\s+([^\.]+?)(?:\s*\.|\s*$)",
                r"Vendu par\s+([^\.]+?)(?:\s*\.|\s*$)",
            ):
                m = re.search(pat, txt, flags=re.IGNORECASE)
                if m:
                    sold_by = m.group(1).strip()
                    break

    if ships_from is None or sold_by is None:
        page_text = _text(soup) or ""
        m = re.search(r"Ships from and sold by\s+([^\.]+?)\.", page_text, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            ships_from = ships_from or val
            sold_by = sold_by or val

    winner: str | None = None
    if sold_by:
        low = sold_by.lower()
        if low.startswith(("amazon.com", "amazon.co.uk", "amazon.de",
                           "amazon.co.jp", "amazon ", "amazon")):
            winner = "Amazon"
        elif ships_from and "amazon" in ships_from.lower():
            winner = "FBA"
        else:
            winner = "FBM"

    offer_count: int | None = None
    link = soup.find("a", string=re.compile(r"(See All|used & new)", re.I))
    if link is not None:
        m = re.search(r"\b(\d+[\d,]*)\b", link.get_text(" ", strip=True))
        if m:
            try:
                offer_count = int(m.group(1).replace(",", ""))
            except ValueError:
                pass

    return {
        "buy_box_seller_name": sold_by,
        "ships_from": ships_from,
        "buy_box_winner": winner,
        "offer_count": offer_count,
    }


def extract_fields(html: str, asin: str, mm: Marketplace) -> dict:
    soup = BeautifulSoup(html, "lxml")

    def _safe(label, fn, *args):
        try:
            return fn(*args)
        except Exception as e:
            logger.warning(f"extract {label} failed for {asin}@{mm.id}: {e}")
            return None

    title = _safe("title", lambda s: _text(s.select_one("#productTitle")), soup)
    price = _safe("price", _extract_price, soup)
    bsr = _safe("bsr", _extract_bsr, soup, mm) or (None, None, [])
    bsr_rank, bsr_cat, bsr_all = bsr if isinstance(bsr, tuple) else (None, None, [])
    buybox = _safe("buybox", _extract_buybox, soup) or {}

    img_el = soup.select_one("#landingImage")
    img = img_el.get("src") if img_el is not None else None

    return {
        "asin": asin,
        "marketplace": mm.id,
        "url": build_url(asin, mm),
        "title": title,
        "price": price,
        "currency": mm.currency,
        "bsr_rank": bsr_rank,
        "bsr_category": bsr_cat,
        "bsr_categories_all": bsr_all,
        "buy_box_winner": buybox.get("buy_box_winner"),
        "buy_box_seller_name": buybox.get("buy_box_seller_name"),
        "ships_from": buybox.get("ships_from"),
        "offer_count": buybox.get("offer_count"),
        "main_image_url": img,
    }


# --------------------------------------------------------------------------
# HTTP — curl_cffi async session per marketplace
# --------------------------------------------------------------------------
def _session_headers(mm: Marketplace) -> dict[str, str]:
    """impersonate=chrome auto-supplies UA + Sec-CH-UA-* + Accept-Encoding.
    We only need to override Accept-Language to match the marketplace locale
    so Amazon serves localised price/BSR strings."""
    return {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": mm.accept_language,
        "Upgrade-Insecure-Requests": "1",
    }


async def _submit_continue_form(session, html: str, base: str) -> bool:
    """The 'Continue shopping' interstitial submits a tiny form to
    /errors/validateCaptcha which mints a session ticket cookie. We mimic
    the click by re-submitting the same form parameters."""
    soup = BeautifulSoup(html, "lxml")
    form = soup.select_one('form[action*="validateCaptcha"]')
    if form is None:
        return False
    action = form.get("action") or ""
    method = (form.get("method") or "get").lower()
    full = action if action.startswith("http") else urljoin(base, action)
    params = {
        i.get("name"): i.get("value", "")
        for i in form.select("input[name]")
        if i.get("name")
    }
    try:
        if method == "post":
            r = await session.post(full, data=params, timeout=PER_REQUEST_TIMEOUT)
        else:
            r = await session.get(full, params=params, timeout=PER_REQUEST_TIMEOUT)
    except RequestsError as e:
        logger.warning(f"[interstitial] form submit failed: {e}")
        return False
    cleared = r.status_code == 200 and not is_continue_interstitial(r.text)
    logger.info(
        f"[interstitial] form-submit status={r.status_code} cleared={cleared}"
    )
    return cleared


async def _warmup(session, mm: Marketplace) -> bool:
    homepage = f"https://www.{mm.tld}/"
    logger.info(f"[warmup] {mm.id}: {homepage}")
    try:
        r = await session.get(homepage, timeout=PER_REQUEST_TIMEOUT)
    except RequestsError as e:
        logger.warning(f"[warmup] {mm.id} failed: {e}")
        return False
    if is_continue_interstitial(r.text):
        logger.warning(f"[warmup] {mm.id}: 'Continue shopping' interstitial")
        if not await _submit_continue_form(session, r.text, homepage):
            return False
    block = is_blocked(r.text, r.status_code)
    if block:
        logger.warning(f"[warmup] {mm.id} blocked: {block}")
        return False
    return True


async def _fetch_pdp(
    session, asin: str, mm: Marketplace
) -> tuple[str | None, str | None]:
    url = build_url(asin, mm)
    # Referer chain mimics homepage→PDP navigation. Direct deep-links with
    # no Referer score worse on AWS WAF than referred clicks from the same
    # origin, per 2026 anti-bot best practice.
    pdp_headers = {"Referer": f"https://www.{mm.tld}/"}
    try:
        r = await session.get(url, headers=pdp_headers, timeout=PER_REQUEST_TIMEOUT)
    except RequestsError as e:
        return None, f"http_error:{e.__class__.__name__}"

    text = r.text
    status = r.status_code

    if is_continue_interstitial(text):
        logger.info(f"[{mm.id}] {asin}: 'Continue shopping' interstitial")
        if await _submit_continue_form(session, text, url):
            try:
                r = await session.get(url, headers=pdp_headers, timeout=PER_REQUEST_TIMEOUT)
                text, status = r.text, r.status_code
            except RequestsError as e:
                return None, f"http_error:{e.__class__.__name__}"
        else:
            return text, "amazon_continue_interstitial"

    block = is_blocked(text, status)
    if block:
        return text, block

    if len(text) < 100_000 or (
        '"productTitle"' not in text and 'id="productTitle"' not in text
    ):
        return text, "amazon_stripped"
    return text, None


# --------------------------------------------------------------------------
# Per-marketplace orchestration — burn & rotate session on block
# --------------------------------------------------------------------------
def _redact_proxy(url: str) -> str:
    return re.sub(r"://[^@]+@", "://***@", url)


async def _scrape_one(
    session, asin: str, mm: Marketplace, sem: asyncio.Semaphore, remaining: list[int]
) -> tuple[str, str | None, dict | None]:
    """Returns (asin, block_reason_or_None, record_or_None).
    The semaphore caps concurrency; the remaining-budget check makes the
    coroutine a no-op once the run cap is hit."""
    async with sem:
        if remaining[0] <= 0:
            return asin, "budget_exhausted", None
        # Per-request jitter; bot-like cadence triggers WAF ramp-up. With
        # CONCURRENCY=2 and ~1.85s mean delay we stay under 2 req/s/IP.
        await asyncio.sleep(random.uniform(*REQUEST_JITTER))
        html, block = await _fetch_pdp(session, asin, mm)
        if block:
            return asin, block, None
        try:
            rec = extract_fields(html, asin, mm)
        except Exception as e:
            logger.error(f"[{mm.id}] extract {asin}: {e}")
            return asin, "extract_error", None
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        rec["snapshot_date"] = ts[:10]
        rec["snapshot_ts"] = ts
        return asin, None, rec


async def scrape_marketplace(
    asins: list[str],
    mm: Marketplace,
    proxy_cfg,
    run_id: str,
    remaining: list[int],
) -> None:
    pending: list[str] = list(asins)
    burn = 0
    session_suffix = 0

    while pending and remaining[0] > 0 and burn < MAX_BURN:
        proxy_url: str | None = None
        if proxy_cfg is not None:
            try:
                proxy_url = await proxy_cfg.new_url(
                    session_id=f"{run_id}_{mm.id}_{session_suffix}".replace("-", "_")
                )
            except Exception as e:
                logger.warning(f"[{mm.id}] proxy_url failed: {e}")
        if proxy_url:
            logger.info(f"[{mm.id}] proxy: {_redact_proxy(proxy_url)}")

        kw: dict[str, Any] = {
            "impersonate": "chrome",
            "headers": _session_headers(mm),
            "timeout": PER_REQUEST_TIMEOUT,
        }
        if proxy_url:
            kw["proxy"] = proxy_url

        try:
            async with AsyncSession(**kw) as session:
                if not await _warmup(session, mm):
                    burn += 1
                    session_suffix += 1
                    logger.warning(
                        f"[{mm.id}] warmup burn {burn}/{MAX_BURN}; rotating"
                    )
                    await asyncio.sleep(random.uniform(2, 4))
                    continue

                sem = asyncio.Semaphore(CONCURRENCY)
                tasks = [
                    _scrape_one(session, a, mm, sem, remaining) for a in pending
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                next_pending: list[str] = []
                session_dirty = False
                for res in results:
                    if isinstance(res, Exception):
                        logger.error(f"[{mm.id}] task error: {res}")
                        continue
                    asin, block, rec = res
                    if rec is not None:
                        try:
                            await Actor.push_data(rec)
                            try:
                                await Actor.charge("snapshot-scraped", count=1)
                            except Exception as e:
                                logger.debug(f"charge skipped: {e}")
                            remaining[0] -= 1
                            logger.info(
                                f"[{mm.id}] {asin}: bsr={rec.get('bsr_rank')} "
                                f"price={rec.get('price')} "
                                f"buybox={rec.get('buy_box_winner')}"
                            )
                        except Exception as e:
                            logger.error(f"[{mm.id}] push {asin}: {e}")
                        continue
                    if block in ("budget_exhausted",):
                        next_pending.append(asin)
                        continue
                    logger.warning(f"[{mm.id}] {asin} blocked: {block}")
                    # WAF / captcha / interstitial → session is burned. Hold
                    # the ASIN for the next residential session.
                    if block in (
                        "amazon_captcha", "amazon_waf", "amazon_continue_interstitial",
                        "amazon_stripped", "http_403", "http_429", "http_503",
                    ):
                        session_dirty = True
                        next_pending.append(asin)
                    elif block == "amazon_degraded":
                        # Server hiccup, retry once on same session.
                        next_pending.append(asin)

                pending = next_pending
                if pending and session_dirty:
                    burn += 1
                    session_suffix += 1
                    logger.warning(
                        f"[{mm.id}] burn {burn}/{MAX_BURN} ({len(pending)} pending); rotating"
                    )
                    await asyncio.sleep(random.uniform(3, 6))
                else:
                    return
        except Exception as e:
            logger.error(
                f"[{mm.id}] session error: {e.__class__.__name__}: {e}"
            )
            burn += 1
            session_suffix += 1
            await asyncio.sleep(random.uniform(2, 4))

    if pending:
        logger.warning(f"[{mm.id}] giving up; {len(pending)} ASINs unscraped")


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------
async def main() -> None:
    async with Actor:
        raw_input: dict[str, Any] = await Actor.get_input() or {}
        params = validate_input(raw_input)

        run_id = os.environ.get("APIFY_ACTOR_RUN_ID", "local")

        proxy_input = raw_input.get("proxyConfiguration") or {}
        use_proxy = bool(proxy_input.get("useApifyProxy", True))
        proxy_groups = proxy_input.get("apifyProxyGroups") or ["RESIDENTIAL"]

        remaining = [params["maxSnapshots"]]

        for mm_id in params["marketplaces"]:
            if remaining[0] <= 0:
                break
            mm = _MARKETPLACES[mm_id]
            proxy_cfg = None
            if use_proxy:
                try:
                    proxy_cfg = await Actor.create_proxy_configuration(
                        groups=proxy_groups, country_code=mm.country,
                    )
                except Exception as e:
                    logger.warning(f"[{mm.id}] proxy config failed: {e}")

            await scrape_marketplace(
                params["asins"], mm, proxy_cfg, run_id, remaining,
            )

        logger.info(f"Run complete. Snapshots remaining budget: {remaining[0]}")


if __name__ == "__main__":
    asyncio.run(main())
