"""Workflow for extracting component dimensions from product pages."""

import logging
from typing import Dict, Any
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
            llm: Language model for tasks
        """
        self.llm = llm
        
        # Initialize nodes
        self.search_urls_node = SearchUrlsNode()
        self.scrape_attributes_node = ScrapeAttributesNode(llm)
        self.infer_dimensions_node = InferDimensionsNode(llm)
    
    def execute(self, manufacturer: str, part_number: str) -> Dict[str, Any]:
        """Execute the complete dimension extraction workflow.
        
        Args:
            manufacturer: Component manufacturer name
            part_number: Component part number
            
        Returns:
            Dictionary with complete state including dimensions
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
        
        # Execute workflow
        logger.info("Step 1: SearchUrlsNode - Find product pages")
        state = self.search_urls_node.execute(state)
        
        if not state.get('candidate_urls'):
            logger.warning("No URLs found, cannot proceed with dimension extraction")
            return state
        
        logger.info("Step 2: ScrapeAttributesNode - Extract specifications")
        state = self.scrape_attributes_node.execute(state)
        
        logger.info("Step 3: InferDimensionsNode - Extract dimensions")
        state = self.infer_dimensions_node.execute(state)
        
        # Return complete state
        return state
