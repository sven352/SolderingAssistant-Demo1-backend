"""Workflow for extracting component dimensions.

This module wires together the nodes that search for candidate URLs, scrape
their attributes, and infer final component dimensions. The workflow keeps a
shared state dictionary that is passed through each step, enriching it with the
data required for the next node.
"""

import logging
from typing import Dict, Any, Optional
from langchain_openai import ChatOpenAI
from .search_urls_node import SearchUrlsNode
from .scrape_attributes_node import ScrapeAttributesNode
from .infer_dimensions_node import InferDimensionsNode

logger = logging.getLogger(__name__)


class DimensionWorkflow:
    """Coordinated pipeline to extract dimensions for a given component."""

    def __init__(self, llm: ChatOpenAI):
        """Initialize the workflow with the LLM-backed nodes."""

        # Downstream nodes share the same LLM instance for consistent behavior
        self.llm = llm
        self.search_urls_node = SearchUrlsNode(llm)
        self.scrape_attributes_node = ScrapeAttributesNode(llm)
        self.infer_dimensions_node = InferDimensionsNode(llm)
    
    def execute(self, manufacturer: str, part_number: str) -> Dict[str, Any]:
        """Run the dimension extraction flow for a specific part.

        Args:
            manufacturer: Component manufacturer name.
            part_number: Component part number or ID.

        Returns:
            A dictionary with width/length estimates, explanations, candidate
            URLs, and any scraped attributes.
        """

        logger.info(f"Starting dimension workflow for {manufacturer} {part_number}")
        

        state: Dict[str, Any] = {
            "manufacturer": manufacturer,
            "part_number": part_number,
            "search_query": "",
            "candidate_urls": [],
            "attributes": {},
            "dimensions": {}
        }
        
        state = self.search_urls_node.execute(state)
        
        if state.get("candidate_urls"):
            state = self.scrape_attributes_node.execute(state)
            
            if state.get("attributes"):
                state = self.infer_dimensions_node.execute(state)
        

        dimensions = state.get("dimensions", {})
        return {
            "width": dimensions.get("width", "5.0mm"),  # Default value
            "length": dimensions.get("length", "5.0mm"),  # Default value
            "width_explanation": dimensions.get("width_explanation", "Default value used"),
            "length_explanation": dimensions.get("length_explanation", "Default value used"),
            "candidate_urls": state.get("candidate_urls", []),
            "attributes": state.get("attributes", {})
        }
