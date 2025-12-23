# backend/nodes/component_dimensions/scrape_attributes_node.py

import json
import logging
import re
from typing import Dict, Any, Optional, Tuple, List

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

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

    # Number of Positions
    "numberofpositions": "Number of Positions",
    "positions": "Number of Positions",
    "pos": "Number of Positions",
    "position": "Number of Positions",

    # Number of Rows
    "numberofrows": "Number of Rows",
    "rows": "Number of Rows",
    "rowcount": "Number of Rows",

    # Row Spacing - Mating
    "rowspacingmating": "Row Spacing - Mating",
    "rowspacing": "Row Spacing - Mating",
    "rowpitch": "Row Spacing - Mating",
    "spacingbetweenrows": "Row Spacing - Mating",
}

def _match_target_key(raw_key: str) -> Optional[str]:
    nk = _normalize_key(raw_key)
    return DIRECT_KEY_MAP.get(nk)

# ---------------------------------------------------------------------
# Extractors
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
    v1-style JSON-LD extraction but returns generic (key, value) pairs
    so we can map them to our 4 target keys.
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

            # Many sites store specs in additionalProperty: [{name, value}]
            ap = node.get("additionalProperty")
            if isinstance(ap, list):
                for p in ap:
                    if not isinstance(p, dict):
                        continue
                    name = p.get("name") or p.get("propertyID")
                    value = p.get("value")
                    if name and value:
                        pairs.append((str(name), str(value)))

            # Some sites store a flat dict of properties
            for k, v in node.items():
                if isinstance(v, (str, int, float)) and isinstance(k, str):
                    pairs.append((k, str(v)))

    return pairs

def _extract_target_attributes_from_html(html: str) -> Dict[str, str]:
    """
    Parse HTML and extract ONLY the target attributes if present.
    Uses JSON-LD + tables + dl.
    """
    soup = BeautifulSoup(html, "html.parser")

    found: Dict[str, str] = {}

    pairs: List[Tuple[str, str]] = []
    pairs.extend(_extract_pairs_from_jsonld(soup))       # ✅ added (this is why v1 worked)
    pairs.extend(_extract_pairs_from_tables(soup))
    pairs.extend(_extract_pairs_from_dl(soup))

    for raw_k, raw_v in pairs:
        target = _match_target_key(raw_k)
        if not target:
            continue

        val = _normalize_val(raw_v)
        if val and target not in found:
            found[target] = val

        if len(found) == len(TARGET_ATTRS):
            break

    # Only the 4 keys, nothing else
    return {k: v for k, v in found.items() if k in TARGET_ATTRS and v}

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
        # kept for compatibility with your test harness
        self.llm = llm

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        urls = state.get("candidate_urls") or []
        if not urls:
            logger.warning("No URLs available to scrape")
            state["attributes"] = {}
            return state

        state["attributes"] = {}

        # Try URL #1 -> #2 -> #3
        for idx, url in enumerate(urls[:3], start=1):
            if not url or _is_pdf_url(url):
                continue

            logger.info("Scraping URL #%d: %s", idx, url)

            try:
                headers = {
                    # Browser-like headers (sometimes helps)
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    ),
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
                    "Connection": "keep-alive",
                }

                r = requests.get(url, headers=headers, timeout=25, allow_redirects=True)

                # Handle 403 / bot blocks gracefully and move on
                if _is_blocked_status(r.status_code):
                    raise requests.HTTPError(f"{r.status_code} blocked", response=r)

                r.raise_for_status()

                ctype = (r.headers.get("Content-Type") or "").lower()
                if "application/pdf" in ctype:
                    continue

                found_here = _extract_target_attributes_from_html(r.text)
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

        # Final guarantee: only the 4 keys
        state["attributes"] = {k: v for k, v in state["attributes"].items() if k in TARGET_ATTRS and v}
        return state
