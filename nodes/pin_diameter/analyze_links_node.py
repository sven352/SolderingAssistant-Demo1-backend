"""Link analysis node for categorizing search results."""

import logging
from typing import Dict, Any, List, Set

logger = logging.getLogger(__name__)


class AnalyzeLinksNode:
    """Analyzes search results to identify PDF and page URLs."""
    
    TRUSTED_DOMAINS = ["digikey.com", "mouser.com", "omron.com"]
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to analyze links.
        
        Args:
            state: Current workflow state
            
        Returns:
            Updated state with categorized URLs
        """
        logger.info("Entering node_analyze_links")
        
        if not state.get("search_results"):
            logger.warning("No search results found")
            state["feedback"] = "No search results found."
            state["retry_count"] += 1
            return state
        
        pdf_urls: List[str] = []
        page_urls: List[str] = []
        seen_urls: Set[str] = set()
        
        for result in state["search_results"]:
            url = result["url"]
            if url in seen_urls:
                continue
            seen_urls.add(url)
            
            # Check if URL points to a PDF (handle query parameters)
            url_path = url.split('?')[0].lower()  # Remove query parameters
            if url_path.endswith(".pdf"):
                pdf_urls.append(url)
            elif any(domain in url.lower() for domain in self.TRUSTED_DOMAINS):
                page_urls.append(url)
        
        state["candidate_pdf_urls"] = pdf_urls[:3]
        state["candidate_page_urls"] = page_urls[:3]
        
        logger.info(f"Found {len(pdf_urls)} candidate PDF URLs: {pdf_urls}")
        logger.info(f"Found {len(page_urls)} candidate page URLs: {page_urls}")
        
        if not pdf_urls and not page_urls:
            state["feedback"] = "No PDF or relevant page links found in search results."
            state["retry_count"] += 1
        
        return state
