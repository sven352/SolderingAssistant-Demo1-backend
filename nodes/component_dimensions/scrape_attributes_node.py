# backend/nodes/component_dimensions/scrape_attributes_node.py

import json
import logging
import re
from typing import Dict, Any, Optional, Tuple, List

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# Playwright import (optional - will fallback if not available)
try:
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning("Playwright not available - will use basic HTTP fetching only")

TARGET_ATTRS = [
    "Pitch - Mating",
    "Number of Positions",
    "Number of Rows",
    "Row Spacing - Mating",
]

# ---------------------------------------------------------------------
# Cleaning / normalization
# ---------------------------------------------------------------------

def _clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()

def _normalize_key(s: str) -> str:
    """
    Normalize a key so variants match:
    "Pitch - Mating:" -> "pitchmating"
    "No. of Rows" -> "noofrows"
    """
    s = _clean_text(s).lower().rstrip(":")
    return re.sub(r"[^a-z0-9]+", "", s)

def _normalize_val(s: str) -> str:
    return _clean_text(s)

def _is_pdf_url(url: str) -> bool:
    u = (url or "").lower()
    return u.endswith(".pdf") or ".pdf?" in u or ".pdf#" in u

def _is_blocked_status(code: int) -> bool:
    return code in (401, 403, 406, 429)

# ---------------------------------------------------------------------
# Mapping scraped keys -> our canonical 4 keys
# ---------------------------------------------------------------------

DIRECT_KEY_MAP = {
    # Pitch - Mating
    "pitchmating": "Pitch - Mating",
    "pitch": "Pitch - Mating",
    "matingpitch": "Pitch - Mating",
    "contactpitch": "Pitch - Mating",
    "pitchm": "Pitch - Mating",
    "pitchmm": "Pitch - Mating",
    "pitchcenter": "Pitch - Mating",
    "pitchcenterline": "Pitch - Mating",
    "contactpitchmm": "Pitch - Mating",
    "centers": "Pitch - Mating",
    "center": "Pitch - Mating",

    # Number of Positions
    "numberofpositions": "Number of Positions",
    "positions": "Number of Positions",
    "pos": "Number of Positions",
    "position": "Number of Positions",
    "noofpositions": "Number of Positions",
    "numberofcontacts": "Number of Positions",
    "contacts": "Number of Positions",

    # Number of Rows
    "numberofrows": "Number of Rows",
    "rows": "Number of Rows",
    "rowcount": "Number of Rows",
    "noofrows": "Number of Rows",

    # Row Spacing - Mating
    "rowspacingmating": "Row Spacing - Mating",
    "rowspacing": "Row Spacing - Mating",
    "rowpitch": "Row Spacing - Mating",
    "spacingbetweenrows": "Row Spacing - Mating",
    "rowspacingmm": "Row Spacing - Mating",
    "rowpitchmm": "Row Spacing - Mating",
    "rowcenter": "Row Spacing - Mating",
    "rowcenters": "Row Spacing - Mating",
}

def _match_target_key(raw_key: str) -> Optional[str]:
    nk = _normalize_key(raw_key)
    return DIRECT_KEY_MAP.get(nk)

# ---------------------------------------------------------------------
# Extractors (HTML -> generic key/value pairs)
# ---------------------------------------------------------------------

def _extract_pairs_from_tables(soup: BeautifulSoup) -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = tr.find_all(["th", "td"])
            if len(cells) >= 2:
                k = _clean_text(cells[0].get_text(" ", strip=True))
                v = _clean_text(cells[1].get_text(" ", strip=True))
                if k and v:
                    pairs.append((k, v))
    return pairs

def _extract_pairs_from_dl(soup: BeautifulSoup) -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    for dl in soup.find_all("dl"):
        dts = dl.find_all("dt")
        dds = dl.find_all("dd")
        for dt, dd in zip(dts, dds):
            k = _clean_text(dt.get_text(" ", strip=True))
            v = _clean_text(dd.get_text(" ", strip=True))
            if k and v:
                pairs.append((k, v))
    return pairs

def _extract_pairs_from_jsonld(soup: BeautifulSoup) -> List[Tuple[str, str]]:
    """
    JSON-LD extraction but returns generic (key, value) pairs so we can map them.
    """
    pairs: List[Tuple[str, str]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        txt = script.get_text(strip=True)
        if not txt:
            continue
        try:
            data = json.loads(txt)
        except Exception:
            continue

        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue

            ap = node.get("additionalProperty")
            if isinstance(ap, list):
                for p in ap:
                    if not isinstance(p, dict):
                        continue
                    name = p.get("name") or p.get("propertyID")
                    value = p.get("value")
                    if name and value:
                        pairs.append((str(name), str(value)))

            for k, v in node.items():
                if isinstance(v, (str, int, float)) and isinstance(k, str):
                    pairs.append((k, str(v)))

    return pairs

def _extract_pairs_from_common_div_patterns(soup: BeautifulSoup) -> List[Tuple[str, str]]:
    """
    Many modern sites have spec grids like:
      <div class="label">Pitch</div><div class="value">2.54 mm</div>
    We try a few generic patterns.
    """
    pairs: List[Tuple[str, str]] = []

    # Pattern A: elements with data-* label/value
    for row in soup.select("[data-spec-name][data-spec-value]"):
        k = _clean_text(row.get("data-spec-name") or "")
        v = _clean_text(row.get("data-spec-value") or "")
        if k and v:
            pairs.append((k, v))

    # Pattern B: class contains "label" and next sibling contains "value"
    label_nodes = soup.select(".label, .spec-label, .field__label, .attr-name, .name")
    for lab in label_nodes:
        k = _clean_text(lab.get_text(" ", strip=True))
        # Try next siblings / parent structure
        v = ""
        sib = lab.find_next_sibling()
        if sib:
            v = _clean_text(sib.get_text(" ", strip=True))
        if not v:
            parent = lab.parent
            if parent:
                # try to find a "value" class inside same parent
                val_node = parent.select_one(".value, .spec-value, .field__item, .attr-value, .val")
                if val_node:
                    v = _clean_text(val_node.get_text(" ", strip=True))
        if k and v:
            pairs.append((k, v))

    # Pattern C: <li><p>Key: Value</p></li> (common in product specs)
    for li in soup.find_all("li"):
        p = li.find("p")
        if p:
            text = _clean_text(p.get_text(" ", strip=True))
            # Try to split on colon
            if ":" in text:
                parts = text.split(":", 1)
                if len(parts) == 2:
                    k = _clean_text(parts[0])
                    v = _clean_text(parts[1])
                    if k and v:
                        pairs.append((k, v))

    return pairs

def _extract_pairs_from_text_fallback(soup: BeautifulSoup) -> List[Tuple[str, str]]:
    """
    Last resort: look for "Key: Value" patterns in visible text.
    This is noisy but sometimes rescues pages.
    """
    pairs: List[Tuple[str, str]] = []
    text = _clean_text(soup.get_text(" ", strip=True))
    if not text:
        return pairs

    # Grab small windows around relevant words to reduce noise
    hints = ["pitch", "positions", "contacts", "rows", "row spacing", "row pitch"]
    for h in hints:
        idx = text.lower().find(h)
        if idx == -1:
            continue
        window = text[max(0, idx - 200): idx + 400]

        # Find "something: something" inside window
        for m in re.finditer(r"([A-Za-z0-9 .\-/()]+)\s*:\s*([A-Za-z0-9 .,/+\-()]+)", window):
            k = _clean_text(m.group(1))
            v = _clean_text(m.group(2))
            if k and v and len(k) <= 60 and len(v) <= 80:
                pairs.append((k, v))

    return pairs

def _extract_target_attributes_from_html(html: str) -> Dict[str, str]:
    """
    Parse HTML and extract ONLY the target attributes if present.
    Uses JSON-LD + tables + dl + common div patterns + text fallback.
    """
    soup = BeautifulSoup(html, "html.parser")

    found: Dict[str, str] = {}

    pairs: List[Tuple[str, str]] = []
    pairs.extend(_extract_pairs_from_jsonld(soup))
    pairs.extend(_extract_pairs_from_tables(soup))
    pairs.extend(_extract_pairs_from_dl(soup))
    pairs.extend(_extract_pairs_from_common_div_patterns(soup))
    pairs.extend(_extract_pairs_from_text_fallback(soup))

    for raw_k, raw_v in pairs:
        target = _match_target_key(raw_k)
        if not target:
            continue

        val = _normalize_val(raw_v)
        if val and target not in found:
            found[target] = val

        if len(found) == len(TARGET_ATTRS):
            break

    return {k: v for k, v in found.items() if k in TARGET_ATTRS and v}

# ---------------------------------------------------------------------
# HTTP fetching with Cloudflare-friendly fallbacks
# ---------------------------------------------------------------------

def _make_session() -> requests.Session:
    s = requests.Session()
    # Keep retries modest (Cloudflare blocks won't be fixed by retrying)
    adapter = requests.adapters.HTTPAdapter(max_retries=2)
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    return s

def _default_headers() -> Dict[str, str]:
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }

def _fetch_html_with_playwright(url: str, timeout: int = 45000) -> Optional[str]:
    """
    Fetch HTML using Playwright browser automation.
    This executes JavaScript and can bypass anti-bot protection.
    
    Args:
        url: URL to fetch
        timeout: Timeout in milliseconds (default 45s)
    
    Returns:
        HTML content or None if failed
    """
    if not PLAYWRIGHT_AVAILABLE:
        return None
    
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/122.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1920, "height": 1080},
                locale="en-US",
            )
            page = context.new_page()
            
            # Navigate with a more forgiving wait condition
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            except PlaywrightTimeoutError:
                # If domcontentloaded times out, try load
                page.goto(url, wait_until="load", timeout=timeout)
            
            # Wait for any dynamic content (but don't fail if it takes too long)
            try:
                page.wait_for_timeout(3000)
            except:
                pass
            
            # Get the fully rendered HTML
            html = page.content()
            
            browser.close()
            
            # Check if it's a PDF
            if "content-type" in html.lower() and "pdf" in html.lower():
                return None
            
            return html
            
    except PlaywrightTimeoutError:
        logger.info("Playwright timeout fetching %s", url)
        return None
    except Exception as e:
        logger.info("Playwright fetch failed (%s): %s", url, str(e))
        return None

def _fetch_html(url: str, timeout: int = 25) -> Optional[str]:
    """
    Try (in order of effectiveness):
      1) Playwright (best - executes JS, bypasses bots)
      2) curl_cffi impersonation
      3) cloudscraper
      4) requests (basic)
    """
    headers = _default_headers()
    
    # 1) Playwright - BEST option for modern sites
    if PLAYWRIGHT_AVAILABLE:
        html = _fetch_html_with_playwright(url, timeout * 1000)
        if html:
            logger.info("✅ Playwright fetch successful (%s)", url)
            return html
        logger.info("Playwright fetch failed, trying fallbacks...")

    # 2) curl_cffi (pip install curl_cffi)
    try:
        from curl_cffi import requests as crequests  # type: ignore
        r = crequests.get(url, headers=headers, timeout=timeout, allow_redirects=True, impersonate="chrome")
        if _is_blocked_status(r.status_code):
            raise requests.HTTPError(f"{r.status_code} blocked (curl_cffi)", response=r)
        r.raise_for_status()
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "application/pdf" in ctype:
            return None
        return r.text
    except Exception as e:
        logger.info("curl_cffi fetch failed (%s): %s", url, str(e))

    # 3) cloudscraper (pip install cloudscraper)
    try:
        import cloudscraper  # type: ignore
        scraper = cloudscraper.create_scraper(browser={"browser": "chrome", "platform": "windows", "mobile": False})
        r = scraper.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        if _is_blocked_status(r.status_code):
            raise requests.HTTPError(f"{r.status_code} blocked (cloudscraper)", response=r)
        r.raise_for_status()
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "application/pdf" in ctype:
            return None
        return r.text
    except Exception as e:
        logger.info("cloudscraper fetch failed (%s): %s", url, str(e))

    # 4) requests (basic)
    try:
        sess = _make_session()
        r = sess.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        if _is_blocked_status(r.status_code):
            raise requests.HTTPError(f"{r.status_code} blocked", response=r)
        r.raise_for_status()

        ctype = (r.headers.get("Content-Type") or "").lower()
        if "application/pdf" in ctype:
            return None
        return r.text
    except Exception as e:
        logger.info("requests fetch failed (%s): %s", url, str(e))

    return None

# ---------------------------------------------------------------------
# Node logic: try URL1 -> URL2 -> URL3, stop once all 4 found
# ---------------------------------------------------------------------

def _merge_found(base: Dict[str, str], new: Dict[str, str]) -> Dict[str, str]:
    out = dict(base)
    for k, v in new.items():
        if k in TARGET_ATTRS and k not in out and v:
            out[k] = v
    return out

def _all_found(found: Dict[str, str]) -> bool:
    return all(k in found and found[k] for k in TARGET_ATTRS)

class ScrapeAttributesNode:
    """
    Tries candidate URLs in order (up to 3).
    Extracts ONLY:
      - Pitch - Mating
      - Number of Positions
      - Number of Rows
      - Row Spacing - Mating

    Stops early if all 4 are found.
    """

    def __init__(self, llm=None):
        self.llm = llm

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        urls = state.get("candidate_urls") or []
        if not urls:
            logger.warning("No URLs available to scrape")
            state["attributes"] = {}
            return state

        state["attributes"] = {}

        for idx, url in enumerate(urls[:3], start=1):
            if not url or _is_pdf_url(url):
                continue

            logger.info("Scraping URL #%d: %s", idx, url)

            try:
                html = _fetch_html(url, timeout=25)
                if not html:
                    logger.warning("No HTML fetched from URL #%d: %s", idx, url)
                    continue

                found_here = _extract_target_attributes_from_html(html)
                state["attributes"] = _merge_found(state["attributes"], found_here)

                logger.info(
                    "After URL #%d: found %d/%d target attributes: %s",
                    idx,
                    len(state["attributes"]),
                    len(TARGET_ATTRS),
                    sorted(state["attributes"].keys()),
                )

                if _all_found(state["attributes"]):
                    logger.info("All target attributes found. Stopping.")
                    break

            except Exception as e:
                logger.warning("Failed scraping URL #%d (%s): %s", idx, url, str(e))
                continue

        state["attributes"] = {k: v for k, v in state["attributes"].items() if k in TARGET_ATTRS and v}
        return state
