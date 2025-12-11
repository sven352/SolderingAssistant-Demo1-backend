"""Node for searching component URLs."""

import logging
from typing import Dict, Any, List
from langchain_openai import ChatOpenAI

logger = logging.getLogger(__name__)


class SearchUrlsNode:
    """Searches for component information URLs."""
    
    def __init__(self, llm: ChatOpenAI):
        """Initialize the search URLs node.
        
        Args:
            llm: Language model for web search
        """
        self.llm = llm
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to search for URLs.
        
        Args:
            state: Current workflow state
            
        Returns:
            Updated state with search query and candidate URLs
        """
        logger.info(f"Starting search for {state['manufacturer']} {state['part_number']}")
        
        state["search_query"] = (
            f"{state['manufacturer']} {state['part_number']} "
            "site:*.com site:*.org -inurl:(login | signup)"
        )
        logger.info(f"Generated search query: {state['search_query']}")
        
        state["candidate_urls"] = []
        state["attributes"] = {}
        state["dimensions"] = {}
        
        try:
            response = self.llm.invoke(
                f"Perform a web search for: {state['search_query']}. "
                "Return only a comma-separated list of up to 3 unique URLs that contain "
                "product information or datasheets for the specified component, with no "
                "additional text or formatting (e.g., https://www.example.com, https://www.example2.com).",
                tools=[{"type": "web_search"}]
            )
            
            if isinstance(response.content, list):
                text_content = " ".join(
                    item.get("text", "")
                    for item in response.content
                    if isinstance(item, dict) and "text" in item
                )
            else:
                text_content = str(response.content).strip() if response.content else ""
            
            logger.info(f"Raw web search response: {text_content}")
            
            # Extract URLs (assuming comma-separated list)
            urls = [url.strip() for url in text_content.split(",") if url.strip().startswith("http")]
            state["candidate_urls"] = list(dict.fromkeys(urls))[:3]  # Remove duplicates and limit to 3
            logger.info(f"Found {len(state['candidate_urls'])} URLs")
            
        except Exception as e:
            logger.error(f"Web search failed: {str(e)}")
            state["candidate_urls"] = []
        
        return state
