# backend/nodes/component_dimensions/search_urls_node.py

import logging
import os
import re
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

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
    # "arrow.com",
    # "farnell.com",
    # "newark.com",
    # "rs-online.com",
    # "tme.eu",
    # "distrelec.com",
    # "heilind.com",
    # "octopart.com",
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
            # Fallback: Extract URLs from message content (where the AI writes the results)
            content = _get(item, "content")
            if content:
                content_str = str(content)
                # Extract URLs using regex
                url_pattern = r'https?://[^\s<>"{}|\\^`\[\]()]+[^\s<>"{}|\\^`\[\]().,;:\']'
                found_urls = re.findall(url_pattern, content_str)
                urls.extend(found_urls)

    # de-dupe, keep order
    logger.info(f"Extracted {len(urls)} URLs from web search")
    return list(dict.fromkeys(urls))


def _strip_tracking(url: str) -> str:
    """
    Remove common tracking params (utm_*) and fragments, so we don't keep duplicates like
    ?utm_source=openai. Also keeps stable ordering when de-duping.
    """
    try:
        p = urlparse(url)
        if not p.query and not p.fragment:
            return url

        kept = [(k, v) for (k, v) in parse_qsl(p.query, keep_blank_values=True)
                if not k.lower().startswith("utm_")]
        new_q = urlencode(kept, doseq=True)

        # drop fragment entirely
        return urlunparse((p.scheme, p.netloc, p.path, p.params, new_q, ""))
    except Exception:
        # if anything goes wrong, just return original
        return url


def _is_domain_allowed(url: str, allowed_domains: List[str]) -> bool:
    """
    Check if a URL's domain matches any of the allowed domains.
    Supports subdomain matching (e.g., www.digikey.com matches digikey.com).
    """
    try:
        host = urlparse(url).netloc.lower()
        for domain in allowed_domains:
            # Check if host ends with the domain (supports subdomains)
            if host == domain.lower() or host.endswith("." + domain.lower()):
                return True
        return False
    except Exception:
        return False


class SearchUrlsNode:
    """
    Finds candidate product detail pages (HTML preferred) for a component.
    Uses OpenAI Responses API + web_search tool and then harvests the returned sources list.

    Key behavior:
    - Ranks sources by distributor preference + URL patterns
    - Enforces EXACT MPN match in URL when possible (prevents XG8T-0231 vs XG8T-0831 mixups)
    - Falls back to best-ranked results if no exact matches were found
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-4o-mini",
        enable_domain_filtering: bool = True,  # Enable by default to restrict to allowed domains
        allowed_domains: Optional[List[str]] = None,
    ):
        # Explicitly read API key from environment if not provided
        if api_key is None:
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                logger.warning("No OPENAI_API_KEY found in environment!")
        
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

        if not mpn:
            logger.warning("No part_number provided; cannot search.")
            return state

        # Steer search towards product pages + preferred distributors even if filters are unavailable.
        # (You can broaden this again later; keeping it tight helps reduce near-matches.)
        site_hint = "digikey.com OR mouser.com"
        # Negative terms reduce leakage into similar part numbers (optional but helps).
        query = f"\"{mpn}\" \"{mfr}\" ({site_hint})"

        prompt = (
            f"Find product detail pages for the electronic component:\n"
            f"- Manufacturer: {mfr}\n"
            f"- Part number (MPN): {mpn}\n\n"
            f"Use this search intent/query:\n{query}\n\n"
            f"Return distributor product detail pages (HTML) that match the exact MPN."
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
            logger.info(f"Extracted {len(urls)} raw URLs before filtering")

            # Filter to only allowed domains
            urls = [u for u in urls if _is_domain_allowed(u, self.allowed_domains)]
            logger.info(f"After domain filtering: {len(urls)} URLs from allowed domains")

            # Normalize + de-dupe (remove utm_*, fragments) to avoid duplicates
            urls = [_strip_tracking(u) for u in urls]
            urls = list(dict.fromkeys(urls))

            # Rank
            urls_sorted = sorted(urls, key=lambda u: _score_url(u, mpn), reverse=True)

            # ✅ HARD FILTER: exact MPN must appear in URL (prevents XG8T-0231 when you want XG8T-0831)
            mpn_l = mpn.lower()
            exact_urls = [u for u in urls_sorted if mpn_l in u.lower()]

            # Prefer non-PDF among exact matches
            exact_html = [u for u in exact_urls if not _is_pdf(u)]
            exact_pdf = [u for u in exact_urls if _is_pdf(u)]

            if exact_html or exact_pdf:
                # Keep up to 3, HTML preferred
                state["candidate_urls"] = exact_html[:3] if exact_html else exact_pdf[:3]
            else:
                logger.warning("No exact-MPN URLs found for %s; falling back to best matches.", mpn)
                html_urls = [u for u in urls_sorted if not _is_pdf(u)]
                pdf_urls = [u for u in urls_sorted if _is_pdf(u)]
                state["candidate_urls"] = html_urls[:3] if html_urls else pdf_urls[:3]

        except Exception:
            logger.exception("Web search failed")
            state["candidate_urls"] = []

        return state
