# backend/nodes/component_dimensions/scrape_attributes_node.py

import logging
from typing import Dict, Any
import json
import re

import requests
from bs4 import BeautifulSoup

from langchain_openai import ChatOpenAI

logger = logging.getLogger(__name__)

def _clean_key(k: str) -> str:
    k = re.sub(r"\s+", " ", k).strip()
    return k[:-1].strip() if k.endswith(":") else k

def _clean_val(v: str) -> str:
    return re.sub(r"\s+", " ", v).strip()

def _extract_from_jsonld(soup: BeautifulSoup) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.get_text(strip=True))
        except Exception:
            continue

        # json-ld can be dict or list
        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue

            # common fields
            for k in ("name", "mpn", "sku", "brand", "manufacturer"):
                if k in node and isinstance(node[k], (str, int, float)):
                    out[_clean_key(k)] = _clean_val(str(node[k]))

            # additionalProperty is often a list of {name, value}
            ap = node.get("additionalProperty")
            if isinstance(ap, list):
                for p in ap:
                    if isinstance(p, dict):
                        name = p.get("name") or p.get("propertyID")
                        value = p.get("value")
                        if name and value:
                            out[_clean_key(str(name))] = _clean_val(str(value))
    return out

def _extract_from_tables_and_dl(soup: BeautifulSoup) -> Dict[str, str]:
    out: Dict[str, str] = {}

    # tables
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = tr.find_all(["th", "td"])
            if len(cells) >= 2:
                key = _clean_key(cells[0].get_text(" ", strip=True))
                val = _clean_val(cells[1].get_text(" ", strip=True))
                if key and val:
                    out[key] = val

    # definition lists
    for dl in soup.find_all("dl"):
        dts = dl.find_all("dt")
        dds = dl.find_all("dd")
        for dt, dd in zip(dts, dds):
            key = _clean_key(dt.get_text(" ", strip=True))
            val = _clean_val(dd.get_text(" ", strip=True))
            if key and val:
                out[key] = val

    return out

class ScrapeAttributesNode:
    def __init__(self, llm: ChatOpenAI):
        self.llm = llm

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        logger.info("Scraping attributes from the first NON-PDF URL")

        if not state.get("candidate_urls"):
            logger.warning("No URLs available to scrape")
            return state

        # choose first HTML-ish URL
        urls = state["candidate_urls"]
        first_url = next((u for u in urls if ".pdf" not in u.lower()), urls[0])

        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (compatible; component-dimensions-bot/1.0)"
            }
            r = requests.get(first_url, headers=headers, timeout=25)
            r.raise_for_status()

            # If we accidentally got a PDF, skip
            ctype = (r.headers.get("Content-Type") or "").lower()
            if "application/pdf" in ctype:
                logger.warning("Got a PDF response; skipping HTML parse")
                state["attributes"] = {}
                return state

            soup = BeautifulSoup(r.text, "html.parser")

            attributes = {}
            attributes.update(_extract_from_jsonld(soup))
            attributes.update(_extract_from_tables_and_dl(soup))

            # Basic sanity filtering (avoid huge blobs)
            attributes = {
                k: v for k, v in attributes.items()
                if 1 <= len(k) <= 80 and 1 <= len(v) <= 200
            }

            state["attributes"] = attributes
            logger.info(f"Extracted {len(attributes)} attributes from HTML")

            # Optional: LLM fallback if HTML parsing found too little
            if len(attributes) < 5:
                logger.info("Too few attributes from HTML; falling back to LLM extraction")
                response = self.llm.invoke(
                    f"Visit the following URL: {first_url}. "
                    "Extract all available product attributes from the specifications/attributes table. "
                    "Return only '- <attribute_name>: <attribute_value>' lines.",
                    tools=[{"type": "web_search"}],
                )
                text_content = (
                    " ".join(i.get("text", "") for i in response.content if isinstance(i, dict))
                    if isinstance(response.content, list)
                    else str(response.content).strip()
                )
                parsed = {}
                for line in text_content.split("\n"):
                    line = line.strip()
                    if line.startswith("- ") and ": " in line:
                        k, v = line[2:].split(": ", 1)
                        parsed[_clean_key(k)] = _clean_val(v)
                if parsed:
                    state["attributes"] = parsed

        except Exception as e:
            logger.error(f"Attribute extraction failed: {str(e)}")
            state["attributes"] = {}

        return state
