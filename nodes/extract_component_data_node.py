"""
ExtractComponentDataNode - Integrates dimension and pin diameter extraction workflows.

This node combines two workflows:
1. Component dimensions (width, length) extraction
2. Pin diameter extraction from datasheets

Each workflow is implemented as a separate modular workflow in subdirectories.
"""

import logging
import os
from typing import Dict, Any, List
from pathlib import Path
from langchain_openai import ChatOpenAI
from openai import OpenAI

from .component_dimensions import DimensionWorkflow
from .pin_diameter import PinDiameterWorkflow

logger = logging.getLogger(__name__)


class ExtractComponentDataNode:
    """
    Node for extracting component data (dimensions and pin diameter).
    
    Integrates two workflows:
    - DimensionWorkflow: Extracts width and length from product pages
    - PinDiameterWorkflow: Extracts pin diameter from datasheets
    """
    
    def __init__(self, project_dir: Path, llm_json: ChatOpenAI, openai_client: OpenAI):
        """
        Initialize the component data extraction node.
        
        Args:
            project_dir: Path to the project directory
            llm_json: Language model for general tasks (NOT USED - kept for compatibility)
            openai_client: OpenAI client for web search and vision tasks
        """
        self.project_dir = project_dir
        self.openai_client = openai_client
        
        # Create LLM instances WITHOUT JSON mode for web search compatibility
        self.llm_search = ChatOpenAI(
            model="gpt-4o-mini",
            api_key=os.getenv("OPENAI_API_KEY"),
            temperature=0
        )
        
        # Initialize vision model (gpt-4o for image analysis)
        self.llm_vision = ChatOpenAI(
            model="gpt-4o",
            api_key=os.getenv("OPENAI_API_KEY"),
            temperature=0
        )
        
        # Create temporary directory for PDF images
        self.temp_dir = project_dir / "temp"
        self.temp_dir.mkdir(exist_ok=True)
        self.pdf_images_dir = str(self.temp_dir / "pdf_images")
        
        # Initialize workflows
        self.dimension_workflow = DimensionWorkflow(self.llm_search)
        self.pin_diameter_workflow = PinDiameterWorkflow(
            self.llm_search,
            self.llm_vision,
            self.pdf_images_dir
        )
        
        logger.info(f"Initialized ExtractComponentDataNode with temp_dir: {self.temp_dir}")
    
    def execute(self, component_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the component data extraction.
        
        Args:
            component_info: Dictionary containing:
                - ref_id: Component reference ID
                - manufacturer: Manufacturer name
                - part_number: Part number
        
        Returns:
            Dictionary with extracted data:
                - pin_diameter: Pin diameter (mm)
                - width: Component width (mm)
                - length: Component length (mm)
                - datasheet_url: URL to datasheet (if found)
        """
        ref_id = component_info.get("ref_id", "")
        manufacturer = component_info.get("manufacturer", "")
        part_number = component_info.get("part_number", "")
        
        logger.info(f"Extracting component data for {ref_id}: {manufacturer} {part_number}")
        
        # Default values
        result = {
            "pin_diameter": 0.5,  # mm
            "width": 5.0,  # mm
            "length": 5.0,  # mm
            "datasheet_url": None
        }
        
        try:
            # Execute dimension workflow
            logger.info(f"Starting dimension extraction for {manufacturer} {part_number}")
            dimension_result = self.dimension_workflow.execute(manufacturer, part_number)
            
            # Parse dimensions (remove 'mm' suffix if present)
            width_str = dimension_result.get("width", "5.0mm")
            length_str = dimension_result.get("length", "5.0mm")
            
            try:
                result["width"] = float(width_str.replace("mm", "").strip())
            except (ValueError, AttributeError):
                logger.warning(f"Could not parse width: {width_str}, using default")
            
            try:
                result["length"] = float(length_str.replace("mm", "").strip())
            except (ValueError, AttributeError):
                logger.warning(f"Could not parse length: {length_str}, using default")
            
            logger.info(f"Dimension extraction complete: width={result['width']}mm, length={result['length']}mm")
            
        except Exception as e:
            logger.error(f"Dimension extraction failed: {str(e)}", exc_info=True)
        
        try:
            # Execute pin diameter workflow
            logger.info(f"Starting pin diameter extraction for {manufacturer} {part_number}")
            pin_result = self.pin_diameter_workflow.execute(ref_id, manufacturer, part_number)
            
            # Parse pin diameter
            pin_diameter_str = pin_result.get("pin_diameter", "0.5mm")
            result["datasheet_url"] = pin_result.get("pdf_url")
            
            try:
                result["pin_diameter"] = float(pin_diameter_str.replace("mm", "").strip())
            except (ValueError, AttributeError):
                logger.warning(f"Could not parse pin diameter: {pin_diameter_str}, using default")
            
            logger.info(
                f"Pin diameter extraction complete: pin_diameter={result['pin_diameter']}mm, "
                f"datasheet_url={result['datasheet_url']}"
            )
            
        except Exception as e:
            logger.error(f"Pin diameter extraction failed: {str(e)}", exc_info=True)
        
        logger.info(f"Component data extraction complete for {ref_id}: {result}")
        return result
