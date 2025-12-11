"""Workflow for extracting component dimensions."""

import logging
from typing import Dict, Any, Optional
from langchain_openai import ChatOpenAI
from .search_urls_node import SearchUrlsNode
from .scrape_attributes_node import ScrapeAttributesNode
from .infer_dimensions_node import InferDimensionsNode

logger = logging.getLogger(__name__)


class DimensionWorkflow:
    """Orchestrates the component dimension extraction workflow."""
    
    def __init__(self, llm: ChatOpenAI):
        """Initialize the dimension workflow.
        
        Args:
            llm: Language model for the workflow
        """
        self.llm = llm
        self.search_urls_node = SearchUrlsNode(llm)
        self.scrape_attributes_node = ScrapeAttributesNode(llm)
        self.infer_dimensions_node = InferDimensionsNode(llm)
    
    def execute(self, manufacturer: str, part_number: str) -> Dict[str, Any]:
        """Execute the complete dimension extraction workflow.
        
        Args:
            manufacturer: Component manufacturer name
            part_number: Component part number
            
        Returns:
            Dictionary with width and length information
        """
        logger.info(f"Starting dimension workflow for {manufacturer} {part_number}")
        
        # Initialize state
        state: Dict[str, Any] = {
            "manufacturer": manufacturer,
            "part_number": part_number,
            "search_query": "",
            "candidate_urls": [],
            "attributes": {},
            "dimensions": {}
        }
        
        # Execute nodes in sequence
        state = self.search_urls_node.execute(state)
        
        if state.get("candidate_urls"):
            state = self.scrape_attributes_node.execute(state)
            
            if state.get("attributes"):
                state = self.infer_dimensions_node.execute(state)
        
        # Return dimensions with defaults if not found
        dimensions = state.get("dimensions", {})
        return {
            "width": dimensions.get("width", "5.0mm"),  # Default value
            "length": dimensions.get("length", "5.0mm"),  # Default value
            "width_explanation": dimensions.get("width_explanation", "Default value used"),
            "length_explanation": dimensions.get("length_explanation", "Default value used"),
            "candidate_urls": state.get("candidate_urls", []),
            "attributes": state.get("attributes", {})
        }
