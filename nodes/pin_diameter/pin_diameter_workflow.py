"""Workflow for extracting pin diameter from datasheets."""

import logging
from typing import Dict, Any
from langchain_openai import ChatOpenAI
# from .web_search_node_new import WebSearchNode
from .web_search_node import WebSearchNode
from .scrape_pdf_node import ScrapePdfNode
from .pin_diameter_from_image_node import PinDiameterFromImageNode

logger = logging.getLogger(__name__)

class PinDiameterWorkflow:
    """Orchestrates the simplified pin diameter extraction workflow."""
    
    def __init__(self, llm: ChatOpenAI, llm_vision: ChatOpenAI, pdf_images_dir: str = "./pdf_images"):
        """Initialize the pin diameter workflow.
        
        Args:
            llm: Language model for general tasks
            llm_vision: Language model with vision capabilities
            pdf_images_dir: Directory to save extracted PDF images
        """
        self.llm = llm
        self.llm_vision = llm_vision
        
        # Initialize nodes (simplified workflow)
        self.web_search_node = WebSearchNode(llm)
        self.scrape_pdf_node = ScrapePdfNode(llm, pdf_images_dir)
        self.extract_data_node = PinDiameterFromImageNode(llm, llm_vision)
    
    def execute(self, ref_id: str, manufacturer_name: str, manufacturer_part_number: str) -> Dict[str, Any]:
        """Execute the complete pin diameter extraction workflow.
        
        Args:
            ref_id: Component reference ID
            manufacturer_name: Component manufacturer name
            manufacturer_part_number: Component part number
            
        Returns:
            Dictionary with complete state including all intermediate results
        """
        logger.info(f"Starting pin diameter workflow for {manufacturer_name} {manufacturer_part_number}")
        
        # Initialize state
        state: Dict[str, Any] = {
            "ref_id": ref_id,
            "manufacturer_name": manufacturer_name,
            "manufacturer_part_number": manufacturer_part_number,
            "retry_count": 0,
            "max_retries": 2,
            "search_query": "",
            "search_results": [],
            "candidate_pdf_urls": [],
            "candidate_page_urls": [],
            "final_pdf_url": None,
            "feedback": "",
            "pin_diameter": None,
            "hole_diameter": None,
            "pdf_text": None,
            "pdf_images": []
        }
        
        # Execute simplified workflow (only 3 nodes!)
        logger.info("Step 1: WebSearchNode - Find PDF datasheets")
        state = self.web_search_node.execute(state)
        
        logger.info("Step 2: ScrapePdfNode - Download and extract PDF content")
        state = self.scrape_pdf_node.execute(state)
        
        # Retry if needed
        if not state.get('pdf_text') and state['retry_count'] < state['max_retries']:
            logger.info(f"Retrying search (attempt {state['retry_count'] + 1}/{state['max_retries']})")
            state = self.web_search_node.execute(state)
            state = self.scrape_pdf_node.execute(state)
        
        logger.info("Step 3: PinDiameterFromImageNode - Extract pin diameter")
        state = self.extract_data_node.execute(state)
        
        # Return complete state
        return state
