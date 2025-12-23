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
        self.search_urls_node = SearchUrlsNode(model="gpt-4o")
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
        print("🔍 Step 1: Searching for product pages...")
        state = self.search_urls_node.execute(state)
        print(f" Found {len(state.get('candidate_urls', []))} candidate URL(s)")
       
        if not state.get('candidate_urls'):
            logger.warning("No URLs found, cannot proceed with dimension extraction")
            print("⚠️ No URLs found, cannot proceed with dimension extraction")
            return state
       
        logger.info("Step 2: ScrapeAttributesNode - Extract specifications")
        print("📄 Step 2: Scraping product attributes...")
        state = self.scrape_attributes_node.execute(state)
        print(f" Extracted {len(state.get('attributes', {}))} attribute(s)")
       
        logger.info("Step 3: InferDimensionsNode - Extract dimensions")
        print("📐 Step 3: Inferring dimensions from attributes...")
        state = self.infer_dimensions_node.execute(state)
        print(f" Dimensions: {state.get('dimensions', {})}")
       
        # Return complete state
        return state