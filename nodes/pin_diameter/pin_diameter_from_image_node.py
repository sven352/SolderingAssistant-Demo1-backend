"""Data extraction node for pin diameter."""

import logging
import re
import base64
from typing import Dict, Any
from langchain_openai import ChatOpenAI

logger = logging.getLogger(__name__)


class PinDiameterFromImageNode:
    """Extracts pin diameter from PDF text and images."""
    
    PIN_MM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*mm", re.I)
    
    def __init__(self, llm_json: ChatOpenAI, llm_vision: ChatOpenAI):
        """Initialize the extract data node.
        
        Args:
            llm_json: Language model for text extraction
            llm_vision: Language model with vision capabilities for image analysis
        """
        self.llm_json = llm_json
        self.llm_vision = llm_vision
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to extract pin diameter.
        
        Args:
            state: Current workflow state
            
        Returns:
            Updated state with extracted pin diameter
        """
        logger.info("Entering node_extract_data")
        
        # Guards
        if not state.get("pdf_text") or not state.get("final_pdf_url"):
            logger.warning("No valid PDF text or URL to extract data from")
            state["feedback"] = "No valid PDF text or URL for data extraction."
            state["retry_count"] += 1
            return state
        
        snippet = state["pdf_text"][:500].encode("utf-8", errors="replace").decode("utf-8")
        logger.info(f"PDF text snippet (first 500 chars): {snippet}")
        
        # Try extracting from images first
        if state.get("pdf_images"):
            pin_diameter, hole_diameter = self._extract_from_images(state)
            if pin_diameter or hole_diameter:
                if pin_diameter:
                    state["pin_diameter"] = pin_diameter
                if hole_diameter:
                    state["hole_diameter"] = hole_diameter
                state["feedback"] = "Found in image"
                return state
        
        # Fallback to text extraction
        pin_diameter, hole_diameter = self._extract_from_text(state)
        if pin_diameter:
            state["pin_diameter"] = pin_diameter
        if hole_diameter:
            state["hole_diameter"] = hole_diameter
        
        if pin_diameter or hole_diameter:
            state["feedback"] = "Found in text"
        else:
            state["feedback"] = "LLM could not find pin or hole diameter"
        
        return state
    
    def _extract_from_images(self, state: Dict[str, Any]) -> tuple[str, str]:
        """Extract pin diameter and hole diameter from images.
        
        Args:
            state: Current workflow state
            
        Returns:
            Tuple of (pin_diameter, hole_diameter) - each is a string or empty string if not found
        """
        logger.info(f"Starting image analysis for {len(state['pdf_images'])} images")
        
        img_prompt = (
            "Look at the image from a datasheet for a THT component. "
            "I need TWO values:\n"
            "1. Pin diameter (the diameter of the component's metal pin)\n"
            "2. Hole diameter (the diameter of the recommended PCB hole)\n\n"
            "Answer in this exact format:\n"
            "Pin diameter: <value> mm\n"
            "Hole diameter: <value> mm\n\n"
            "If you cannot find either value, write 'null' for that value.\n"
            "Example: Pin diameter: 0.5 mm\nHole diameter: 1.0 mm"
        )
        
        for idx, image in enumerate(state["pdf_images"], start=1):
            try:
                img_b64 = base64.b64encode(image).decode("utf-8")
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": img_prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}
                            }
                        ]
                    }
                ]
                
                response = self.llm_vision.invoke(messages)
                raw = response.content.strip()
                logger.info(f"Image {idx} raw response: {raw}")
                
                pin_diameter = ""
                hole_diameter = ""
                
                # Parse the response for both values
                lines = raw.lower().split('\n')
                for line in lines:
                    if 'pin diameter' in line:
                        m = self.PIN_MM_RE.search(line)
                        if m and 'null' not in line.lower():
                            pin_diameter = f"{m.group(1)} mm"
                            logger.info(f"Extracted pin_diameter from image {idx}: {pin_diameter}")
                    elif 'hole diameter' in line:
                        m = self.PIN_MM_RE.search(line)
                        if m and 'null' not in line.lower():
                            hole_diameter = f"{m.group(1)} mm"
                            logger.info(f"Extracted hole_diameter from image {idx}: {hole_diameter}")
                
                # If we found at least one value, return
                if pin_diameter or hole_diameter:
                    return pin_diameter, hole_diameter
                        
            except Exception as e:
                logger.error(f"Image {idx} processing failed: {e}")
        
        return "", ""
    
    def _extract_from_text(self, state: Dict[str, Any]) -> tuple[str, str]:
        """Extract pin diameter and hole diameter from text.
        
        Args:
            state: Current workflow state
            
        Returns:
            Tuple of (pin_diameter, hole_diameter) - each is a string or empty string if not found
        """
        txt_prompt = (
            f"From this datasheet text for a THT component manufactured by "
            f"'{state['manufacturer_name']}', part number '{state['manufacturer_part_number']}', "
            f"find TWO values:\n"
            f"1. Pin diameter (the diameter of the component's metal pin)\n"
            f"2. Hole diameter (the diameter of the recommended PCB hole)\n\n"
            f"Answer in this exact format:\n"
            f"Pin diameter: <value> mm\n"
            f"Hole diameter: <value> mm\n\n"
            f"If you cannot find either value, write 'null' for that value.\n\n"
            f"Datasheet text:\n{state['pdf_text'][:12000]}"
        )
        
        pin_diameter = ""
        hole_diameter = ""
        
        try:
            messages = [{"role": "user", "content": txt_prompt}]
            raw = self.llm_vision.invoke(messages).content.strip()
            logger.info(f"Text-based raw response: {raw}")
            
            # Parse the response for both values
            lines = raw.lower().split('\n')
            for line in lines:
                if 'pin diameter' in line:
                    m = self.PIN_MM_RE.search(line)
                    if m and 'null' not in line.lower():
                        pin_diameter = f"{m.group(1)} mm"
                        logger.info(f"Extracted pin_diameter from text: {pin_diameter}")
                elif 'hole diameter' in line:
                    m = self.PIN_MM_RE.search(line)
                    if m and 'null' not in line.lower():
                        hole_diameter = f"{m.group(1)} mm"
                        logger.info(f"Extracted hole_diameter from text: {hole_diameter}")
            
            if pin_diameter or hole_diameter:
                return pin_diameter, hole_diameter
        
        except Exception as e:
            logger.error(f"Text extraction failed: {e}")
        
        # Final regex sweep for pin diameter
        if not pin_diameter:
            m = self.PIN_MM_RE.search(state["pdf_text"])
            if m:
                pin_diameter = f"{m.group(1)} mm"
                logger.info(f"Regex fallback extracted pin_diameter: {pin_diameter}")
        
        return pin_diameter, hole_diameter
