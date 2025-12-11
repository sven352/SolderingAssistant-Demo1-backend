"""Node for scraping component attributes from URLs."""

import logging
from typing import Dict, Any
from langchain_openai import ChatOpenAI

logger = logging.getLogger(__name__)


class ScrapeAttributesNode:
    """Scrapes component attributes from product pages."""
    
    def __init__(self, llm: ChatOpenAI):
        """Initialize the scrape attributes node.
        
        Args:
            llm: Language model for content extraction
        """
        self.llm = llm
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to scrape attributes.
        
        Args:
            state: Current workflow state
            
        Returns:
            Updated state with extracted attributes
        """
        logger.info("Scraping attributes from the first URL")
        
        if not state.get("candidate_urls"):
            logger.warning("No URLs available to scrape")
            return state
        
        first_url = state["candidate_urls"][0]
        
        try:
            response = self.llm.invoke(
                f"Visit the following URL: {first_url} for a product page of a component with "
                f"manufacturer '{state['manufacturer']}' and part number '{state['part_number']}'. "
                "Extract all available product attributes from the specifications table or related sections. "
                "Return only a list of attributes in the format '- <attribute_name>: <attribute_value>', "
                "with one attribute per line, and do not include any introductory text, additional comments, or the URL.",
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
            
            logger.info(f"Attribute extraction response: {text_content}")
            
            # Parse the text into a dictionary and remove duplicates
            attributes: Dict[str, str] = {}
            if text_content:
                lines = text_content.split("\n")
                for line in lines:
                    line = line.strip()
                    if line.startswith("- ") and ": " in line:
                        key_value = line[2:].split(": ", 1)  # Split on first occurrence of ": "
                        if len(key_value) == 2:
                            key, value = key_value
                            attributes[key.strip()] = value.strip()
            
            state["attributes"] = attributes
            logger.info(f"Extracted {len(attributes)} attributes")
            
        except Exception as e:
            logger.error(f"Attribute extraction failed: {str(e)}")
            state["attributes"] = {}
        
        return state
