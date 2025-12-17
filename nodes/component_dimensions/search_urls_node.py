# backend/nodes/component_dimensions/search_urls_node.py

import logging
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse

from openai import OpenAI
from openai import BadRequestError  # openai>=1.x

logger = logging.getLogger(__name__)

PREFERRED_HOST_HINTS = (
    "digikey.", "mouser.", "arrow.", "farnell.", "newark.",
    "rs-online.", "tme.", "distrelec.", "heilind.", "octopart."
)

DEFAULT_ALLOWED_DOMAINS = [
    # IMPORTANT (per docs): omit http/https, subdomains are included automatically
    # We'll only use this when the model supports `filters`.
    "digikey.com",
    "mouser.com",
    "arrow.com",
    "farnell.com",
    "newark.com",
    "rs-online.com",
    "tme.eu",
    "distrelec.com",
    "heilind.com",
    "octopart.com",
]

def _is_pdf(url: str) -> bool:
    u = url.lower()
    return u.endswith(".pdf") or ".pdf?" in u or ".pdf#" in u

def _score_url(url: str, mpn: str) -> int:
    """
    Higher is better.
    Prefer distributor HTML product detail pages with specs tables.
    """
    u = url.lower()
    score = 0

    if _is_pdf(u):
        score -= 100

    # Prefer URLs that actually contain the MPN
    if mpn and mpn.lower() in u:
        score += 40

    host = urlparse(u).netloc
    if any(h in host for h in PREFERRED_HOST_HINTS):
        score += 50

    # likely product detail patterns
    if "/products/detail/" in u or "/productdetail/" in u:
        score += 25
    if "product" in u and ("detail" in u or "products" in u):
        score += 10

    # datasheet keywords are usually less ideal than product pages
    if "datasheet" in u:
        score -= 10

    # penalize obvious non-product pages
    if any(x in u for x in ("/search", "/category", "/categories", "/results", "/help", "/support")):
        score -= 5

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
    """
    urls: List[str] = []
    output_items = _get(resp, "output", []) or []

    for item in output_items:
        if _get(item, "type") != "web_search_call":
            continue

        action = _get(item, "action", {}) or {}
        sources = _get(action, "sources", []) or []

        for src in sources:
            url = _get(src, "url")
            if url:
                urls.append(url)

    # de-dupe, keep order
    logger.info(f"Extracted {len(urls)} URLs from web search")
    return list(dict.fromkeys(urls))

class SearchUrlsNode:
    """
    Finds candidate product detail pages (HTML preferred) for a component.
    Uses OpenAI Responses API + web_search tool and then harvests the returned sources list.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-4o-mini",
        enable_domain_filtering: bool = False,
        allowed_domains: Optional[List[str]] = None,
    ):
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.enable_domain_filtering = enable_domain_filtering
        self.allowed_domains = allowed_domains or DEFAULT_ALLOWED_DOMAINS

    def _make_tools(self, with_filters: bool) -> List[dict]:
        if with_filters:
            return [{
                "type": "web_search",
                "filters": {"allowed_domains": self.allowed_domains},
            }]
        return [{"type": "web_search"}]

    def _do_search(self, prompt: str, with_filters: bool) -> Any:
        """
        One Responses API call.
        """
        return self.client.responses.create(
            model=self.model,
            tools=self._make_tools(with_filters=with_filters),
            include=["web_search_call.action.sources"],
            input=prompt,
        )

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        mfr = state.get("manufacturer", "").strip()
        mpn = state.get("part_number", "").strip()

        # Keep state fields consistent
        state["search_query"] = f"{mfr} {mpn} product detail specifications"
        state["candidate_urls"] = []
        state["attributes"] = {}
        state["dimensions"] = {}

        # Steer search towards product pages + preferred distributors even if filters are unavailable.
        site_hint = (
            "digikey OR mouser OR arrow OR farnell OR newark OR rs-online OR tme OR distrelec OR heilind OR octopart"
        )
        query = f"\"{mpn}\" {mfr} ({site_hint}) product detail specifications -pdf -datasheet"

        prompt = (
            f"Find HTML product detail pages for the electronic component:\n"
            f"- Manufacturer: {mfr}\n"
            f"- Part number (MPN): {mpn}\n\n"
            f"Use this search intent/query:\n{query}\n\n"
            f"Goal: pages that contain a specifications/attributes table. Prefer distributor product pages. Avoid PDFs."
        )

        try:
            # Try with filters only if enabled, but transparently fall back if the model rejects it.
            if self.enable_domain_filtering:
                try:
                    resp = self._do_search(prompt, with_filters=True)
                except BadRequestError as e:
                    msg = str(e)
                    if "filters" in msg and "not supported" in msg:
                        logger.warning("Model rejected web_search filters; retrying without filters.")
                        resp = self._do_search(prompt, with_filters=False)
                    else:
                        raise
            else:
                resp = self._do_search(prompt, with_filters=False)

            urls = _extract_urls_from_sources(resp)

            # Rank and prefer non-PDF
            urls_sorted = sorted(urls, key=lambda u: _score_url(u, mpn), reverse=True)
            html_urls = [u for u in urls_sorted if not _is_pdf(u)]
            pdf_urls = [u for u in urls_sorted if _is_pdf(u)]

            # Keep up to 3, HTML preferred
            state["candidate_urls"] = html_urls[:3] if html_urls else pdf_urls[:3]

        except Exception:
            logger.exception("Web search failed")
            state["candidate_urls"] = []

        return state
