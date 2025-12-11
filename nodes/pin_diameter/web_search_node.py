"""Web search node for finding datasheets."""

import logging
from typing import Dict, Any, List
from langchain_openai import ChatOpenAI

logger = logging.getLogger(__name__)


class WebSearchNode:
    """Performs web search to find datasheet URLs."""
    
    def __init__(self, llm: ChatOpenAI):
        """Initialize the web search node.
        
        Args:
            llm: Language model with web search capability
        """
        self.llm = llm
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to perform web search.
        
        Args:
            state: Current workflow state
            
        Returns:
            Updated state with search results
        """
        logger.info(f"Starting web search for query: {state['search_query']}")
        
        try:
            response = self.llm.invoke(
                f"Perform a web search for: {state['search_query']}",
                tools=[{"type": "web_search"}]
            )
            logger.info("OpenAI web search response received")
            
            results: List[Dict[str, str]] = []
            if hasattr(response, "content") and response.content:
                for item in response.content:
                    if isinstance(item, dict) and item.get("type") == "text" and "annotations" in item:
                        for annotation in item.get("annotations", []):
                            if annotation.get("type") == "url_citation":
                                url = annotation.get("url", "")
                                title = annotation.get("title", "")
                                snippet = item.get("text", "")[:200]
                                if url and title:
                                    results.append({
                                        "url": url,
                                        "title": title,
                                        "snippet": snippet
                                    })
            else:
                logger.warning("No valid content or annotations found in response")
                state["feedback"] = "No web search results returned by OpenAI API"
                state["retry_count"] += 1
            
            state["search_results"] = results[:5]
            logger.info(f"Found {len(results)} search results, stored {len(state['search_results'])}")
            logger.debug(f"Search results: {state['search_results']}")
            
        except Exception as e:
            logger.error(f"Web search failed: {str(e)}")
            state["feedback"] = f"Search failed: {str(e)}"
            state["retry_count"] += 1
        
        return state
