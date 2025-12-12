"""Workflow for extracting pin diameter from datasheets."""

import logging
from typing import Dict, Any
from langchain_openai import ChatOpenAI
from .start_node import StartNode
from .generate_query_node import GenerateQueryNode
from .web_search_node import WebSearchNode
from .analyze_links_node import AnalyzeLinksNode
from .scrape_page_node import ScrapePageNode
from .scrape_pdf_node import ScrapePdfNode
from .pin_diameter_from_image_node import PinDiameterFromImageNode

logger = logging.getLogger(__name__)


class PinDiameterWorkflow:
    """Orchestrates the pin diameter extraction workflow."""
    
    def __init__(self, llm_json: ChatOpenAI, llm_vision: ChatOpenAI, pdf_images_dir: str = "./pdf_images"):
        """Initialize the pin diameter workflow.
        
        Args:
            llm_json: Language model for general tasks
            llm_vision: Language model with vision capabilities
            pdf_images_dir: Directory to save extracted PDF images
        """
        self.llm_json = llm_json
        self.llm_vision = llm_vision
        
        # Initialize nodes
        self.start_node = StartNode()
        self.generate_query_node = GenerateQueryNode(llm_json)
        self.web_search_node = WebSearchNode(llm_json)
        self.analyze_links_node = AnalyzeLinksNode()
        self.scrape_page_node = ScrapePageNode()
        self.scrape_pdf_node = ScrapePdfNode(llm_json, pdf_images_dir)
        self.extract_data_node = PinDiameterFromImageNode(llm_json, llm_vision)
    
    def execute(self, ref_id: str, manufacturer_name: str, manufacturer_part_number: str) -> Dict[str, Any]:
        """Execute the complete pin diameter extraction workflow.
        
        Args:
            ref_id: Component reference ID
            manufacturer_name: Component manufacturer name
            manufacturer_part_number: Component part number
            
        Returns:
            Dictionary with pin diameter and metadata
        """
        logger.info(f"Starting pin diameter workflow for {manufacturer_name} {manufacturer_part_number}")
        
        # Initialize state
        state: Dict[str, Any] = {
            "ref_id": ref_id,
            "manufacturer_name": manufacturer_name,
            "manufacturer_part_number": manufacturer_part_number,
            "search_query": "",
            "search_results": [],
            "candidate_pdf_urls": [],
            "candidate_page_urls": [],
            "final_pdf_url": None,
            "retry_count": 0,
            "max_retries": 2,
            "feedback": "",
            "pin_diameter": None,
            "pdf_text": None,
            "pdf_images": []
        }
        
        # Execute workflow
        state = self.start_node.execute(state)
        
        while state["retry_count"] < state["max_retries"]:
            # Generate query
            state = self.generate_query_node.execute(state)
            if state.get("final_pdf_url") is None and state["retry_count"] >= state["max_retries"]:
                break
            
            # Search web
            state = self.web_search_node.execute(state)
            
            # Analyze links
            state = self.analyze_links_node.execute(state)
            
            # If we have candidate pages, scrape them
            if state.get("candidate_page_urls"):
                state = self.scrape_page_node.execute(state)
            
            # If we have candidate PDFs, process them
            if state.get("candidate_pdf_urls"):
                state = self.scrape_pdf_node.execute(state)
                
                # If we found a valid PDF, extract data
                if state.get("final_pdf_url") and state.get("pdf_text"):
                    state = self.extract_data_node.execute(state)
                    
                    # If we found pin diameter, we're done
                    if state.get("pin_diameter"):
                        break
            
            # If nothing found, increment retry
            if not state.get("pin_diameter"):
                state["retry_count"] += 1
        
        # Return results with defaults if not found
        return {
            "pdf_url": state.get("final_pdf_url"),
            "pin_diameter": state.get("pin_diameter", "0.5mm"),  # Default value
            "feedback": state.get("feedback", "No datasheet found")
        }
