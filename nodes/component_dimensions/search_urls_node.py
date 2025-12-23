# backend/nodes/component_dimensions/search_urls_node.py

import logging
import os
import re
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

from openai import OpenAI
from openai import BadRequestError  # openai>=1.x

logger = logging.getLogger(__name__)

# Prefer “real distributors” first (you can expand this list later)
PREFERRED_HOST_HINTS = (
    "digikey.", "mouser.", "arrow.", "farnell.", "newark.",
    "rs-online.", "tme.", "distrelec.", "heilind.", "octopart."
)

# Default allowlist (local filtering). Add mouser.ch because you explicitly want it.
DEFAULT_ALLOWED_DOMAINS = [
    # DigiKey
    "digikey.com",
    "digikey.de",

    # Mouser
    "mouser.com",
    # Note: mouser.ch removed due to Unicode character issues in URLs
]

# Query params we strip to avoid duplicates
TRACKING_QUERY_KEYS = {
    "srsltid", "gclid", "fbclid", "yclid", "mc_cid", "mc_eid"
}
TRACKING_PREFIXES = ("utm_",)

# Pages we do NOT want to return even if they match the domain
BAD_URL_SUBSTRINGS = (
    "/supplier-centers/", "/supplier-center/",
    "/suppliers/", "/supplier/",
    "/search", "/results", "/category", "/categories",
    "/help", "/support", "/community", "/forums",
    "/models/",  # DigiKey CAD/EDA models page (not product detail)
)

# Product detail page “shape” hints per site
DIGIKEY_DETAIL_PATH_HINT = "/products/detail/"
MOUSER_DETAIL_PATH_HINT = "/productdetail/"


def _is_pdf(url: str) -> bool:
    u = url.lower()
    return u.endswith(".pdf") or ".pdf?" in u or ".pdf#" in u


def _normalize_for_match(s: str) -> str:
    """
    Normalize strings so that 'XG8T-0831' matches 'xg8t0831' etc.
    Keep only a-z0-9.
    """
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def _url_contains_mpn(url: str, mpn: str) -> bool:
    """
    True if the URL contains the MPN, ignoring hyphens and case.
    """
    if not url or not mpn:
        return False
    return _normalize_for_match(mpn) in _normalize_for_match(url)


def _looks_like_product_detail(url: str) -> bool:
    """
    Hard filter: exclude obvious non-product pages, prefer known product detail patterns.
    This is intentionally conservative.
    """
    if not url:
        return False
    u = url.lower()

    # Exclude obvious junk pages
    if any(bad in u for bad in BAD_URL_SUBSTRINGS):
        return False

    # If it's a PDF, allow it only as a last resort (handled by scoring)
    if _is_pdf(u):
        return True

    host = urlparse(u).netloc.lower()
    path = urlparse(u).path.lower()

    # DigiKey product detail pages
    if "digikey." in host:
        return DIGIKEY_DETAIL_PATH_HINT in path

    # Mouser product detail pages
    if "mouser." in host:
        return MOUSER_DETAIL_PATH_HINT in path

    # Other sites: accept if not obviously non-product
    return True


def _score_url(url: str, mpn: str) -> int:
    """
    Higher is better.
    Strongly prefer:
    - exact mpn in URL
    - distributor product detail paths
    - preferred distributor hosts
    - HTML over PDF
    """
    if not url:
        return -10_000

    u = url.lower()
    host = urlparse(u).netloc
    path = urlparse(u).path

    score = 0

    # Exact MPN match is the most important
    if _url_contains_mpn(u, mpn):
        score += 500
    else:
        score -= 1000  # should be filtered out anyway, but keep defensive

    # Prefer known distributors
    if any(h in host for h in PREFERRED_HOST_HINTS):
        score += 150

    # Prefer product detail path patterns
    if DIGIKEY_DETAIL_PATH_HINT in path.lower():
        score += 150
    if MOUSER_DETAIL_PATH_HINT in path.lower():
        score += 150

    # Penalize PDFs (HTML preferred)
    if _is_pdf(u):
        score -= 200

    return score


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Safe getter for dicts or SDK objects."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _extract_urls_from_sources(resp: Any) -> List[str]:
    """
    Pull URLs from `web_search_call.action.sources` (enabled by include=["web_search_call.action.sources"]).
    Works with both dict-ish and typed SDK objects.
    Falls back to extracting URLs from message content if sources aren't available.
    """
    urls: List[str] = []
    output_items = _get(resp, "output", []) or []

    for item in output_items:
        item_type = _get(item, "type")

        if item_type == "web_search_call":
            action = _get(item, "action", {}) or {}
            sources = _get(action, "sources", []) or []
            for src in sources:
                url = _get(src, "url")
                if url:
                    urls.append(url)

        elif item_type == "message":
            # Fallback: Extract URLs from message content (if model wrote them)
            content = _get(item, "content")
            if content:
                content_str = str(content)
                url_pattern = r'https?://[^\s<>"{}|\\^`\[\]()]+[^\s<>"{}|\\^`\[\]().,;:\']'
                urls.extend(re.findall(url_pattern, content_str))

    # de-dupe, keep order
    urls = list(dict.fromkeys(urls))
    logger.info("Extracted %d URLs from web search", len(urls))
    return urls


def _strip_tracking(url: str) -> str:
    """
    Remove tracking params (utm_*, srsltid, gclid, ...) and fragments.
    """
    try:
        p = urlparse(url)
        kept = []
        for (k, v) in parse_qsl(p.query, keep_blank_values=True):
            kl = k.lower()
            if kl in TRACKING_QUERY_KEYS:
                continue
            if any(kl.startswith(pref) for pref in TRACKING_PREFIXES):
                continue
            kept.append((k, v))

        new_q = urlencode(kept, doseq=True)
        return urlunparse((p.scheme, p.netloc, p.path, p.params, new_q, ""))
    except Exception:
        return url


def _is_domain_allowed(url: str, allowed_domains: List[str]) -> bool:
    """
    Check if a URL's domain matches any of the allowed domains.
    Supports subdomain matching (e.g., www.digikey.com matches digikey.com).
    """
    try:
        host = urlparse(url).netloc.lower()
        for domain in allowed_domains:
            d = domain.lower().strip()
            if host == d or host.endswith("." + d):
                return True
        return False
    except Exception:
        return False


class SearchUrlsNode:
    """
    Finds candidate product detail pages (HTML preferred) for a component.
    Uses OpenAI Responses API + web_search tool and harvests sources.

    Key behavior (FIXED):
    - Uses `site:` queries for DigiKey/Mouser to dramatically reduce garbage.
    - Only returns URLs that match the exact MPN (ignoring hyphens/case).
    - NEVER falls back to wrong part numbers.
    - Optional: tool-level filters (if supported), plus local allowlist filtering.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-4o",

        # Legacy name kept:
        # True  -> try tool-level filters first (may be rejected by some models)
        # False -> never pass `filters` to web_search
        enable_domain_filtering: bool = False,

        allowed_domains: Optional[List[str]] = None,

        # New: local filtering on extracted URLs 
        enforce_allowed_domains: bool = False,
 
        # How many URLs to return
        max_urls: int = 3,
    ):
        if api_key is None:
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                logger.warning("No OPENAI_API_KEY found in environment!")

        self.client = OpenAI(api_key=api_key)
        self.model = model

        self.enable_domain_filtering = enable_domain_filtering
        self.enforce_allowed_domains = enforce_allowed_domains
        self.allowed_domains = allowed_domains or DEFAULT_ALLOWED_DOMAINS

        self.max_urls = max_urls

    def _make_tools(self, with_filters: bool) -> List[dict]:
        if with_filters:
            # NOTE: `filters` support depends on the model
            return [{
                "type": "web_search",
                "filters": {"allowed_domains": self.allowed_domains},
            }]
        return [{"type": "web_search"}]

    def _do_search(self, prompt: str, with_filters: bool) -> Any:
        return self.client.responses.create(
            model=self.model,
            tools=self._make_tools(with_filters=with_filters),
            include=["web_search_call.action.sources"],
            input=prompt,
        )

    def _search_once(self, prompt: str) -> List[str]:
        """
        One search call with graceful fallback if `filters` are rejected.
        """
        if self.enable_domain_filtering:
            try:
                resp = self._do_search(prompt, with_filters=True)
            except BadRequestError as e:
                msg = str(e)
                if "filters" in msg and ("not supported" in msg or "unsupported" in msg):
                    logger.warning("Model rejected web_search filters; retrying without filters.")
                    resp = self._do_search(prompt, with_filters=False)
                else:
                    raise
        else:
            resp = self._do_search(prompt, with_filters=False)

        urls = _extract_urls_from_sources(resp)
        urls = [_strip_tracking(u) for u in urls]
        urls = list(dict.fromkeys(urls))
        # print out url
        for u in urls:
            logger.debug(f"Found URL: {u}")
        return urls

    def _build_prompt(self, manufacturer: str, mpn: str, query: str) -> str:
        """
        Strongly instruct the model to use the exact query.
        """
        return (
            "Use the web_search tool.\n"
            "You MUST use the following search query exactly (copy/paste):\n"
            f"{query}\n\n"
            "Goal:\n"
            f"- Find the exact distributor PRODUCT DETAIL page URL for MPN: {mpn}\n"
            f"- Manufacturer: {manufacturer}\n\n"
            "Rules:\n"
            "- Prefer DigiKey and Mouser product detail pages.\n"
            "- Do NOT return supplier pages, category pages, search result pages, or CAD/model pages.\n"
            "- The URL MUST contain the exact MPN (case-insensitive; hyphens may be ignored).\n"
            "- Return sources normally.\n"
        )

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        mfr = (state.get("manufacturer") or "").strip()
        mpn = (state.get("part_number") or "").strip()

        state["search_query"] = f"{mfr} {mpn} product detail URL"
        state["candidate_urls"] = []
        state["attributes"] = {}
        state["dimensions"] = {}

        if not mpn:
            logger.warning("No part_number provided; cannot search.")
            return state

        # ✅ IMPORTANT: use site: constraints (this is the main fix)
        queries = [
            # DigiKey (US/global)
            f'site:digikey.com "{mpn}" "{DIGIKEY_DETAIL_PATH_HINT}"',
            # DigiKey (DE)
            f'site:digikey.de "{mpn}" "{DIGIKEY_DETAIL_PATH_HINT}"',
            # Mouser (global)
            f'site:mouser.com "{mpn}" "{MOUSER_DETAIL_PATH_HINT}"',
            # Mouser (CH)
            f'site:mouser.ch "{mpn}" "{MOUSER_DETAIL_PATH_HINT}"',
            # Broader fallback (still tries to hint product detail)
            f'"{mpn}" (digikey OR mouser) (productdetail OR "{DIGIKEY_DETAIL_PATH_HINT}")',
        ]

        found_allowed: List[str] = []
        found_any_exact: List[str] = []

        try:
            for q in queries:
                prompt = self._build_prompt(mfr, mpn, q)
                urls = self._search_once(prompt)

                # 1) Keep only exact MPN matches (ignoring hyphens/case)
                exact = [u for u in urls if _url_contains_mpn(u, mpn)]
                # 2) Keep only pages that look like product detail pages
                exact = [u for u in exact if _looks_like_product_detail(u)]
                # 3) Prefer HTML over PDF by scoring later

                if not exact:
                    continue

                # Save exact from ANY domain (for last-resort fallback)
                for u in exact:
                    if u not in found_any_exact:
                        found_any_exact.append(u)

                # Optionally enforce allowlist
                if self.enforce_allowed_domains:
                    allowed = [u for u in exact if _is_domain_allowed(u, self.allowed_domains)]
                    filtered_out = [u for u in exact if not _is_domain_allowed(u, self.allowed_domains)]
                    
                    if filtered_out:
                        logger.info(f"Filtered out {len(filtered_out)} URL(s) not in allowed domains:")
                        for u in filtered_out:
                            logger.info(f"  ❌ {u}")
                    
                    if allowed:
                        logger.info(f"Remaining {len(allowed)} URL(s) after domain filtering:")
                        for u in allowed:
                            logger.info(f"  ✅ {u}")
                else:
                    allowed = exact

                for u in allowed:
                    if u not in found_allowed:
                        found_allowed.append(u)

                # Stop early if we already have enough good URLs
                if len(found_allowed) >= self.max_urls:
                    break

            # Choose best pool: prefer allowlisted, else any exact
            final_pool = found_allowed if found_allowed else found_any_exact

            # ✅ NEVER return wrong parts:
            # If even final_pool is empty, we return [] (no bogus fallbacks).
            if not final_pool:
                logger.warning("No exact product detail URLs found for %s.", mpn)
                state["candidate_urls"] = []
                return state

            # Rank and return top N
            final_sorted = sorted(final_pool, key=lambda u: _score_url(u, mpn), reverse=True)

            # Prefer non-PDF if available
            html = [u for u in final_sorted if not _is_pdf(u)]
            pdf = [u for u in final_sorted if _is_pdf(u)]
            chosen = (html if html else pdf)[: self.max_urls]

            state["candidate_urls"] = chosen
            return state

        except Exception:
            logger.exception("Web search failed")
            state["candidate_urls"] = []
            return state
