"""Node for inferring component dimensions from attributes."""

import logging
import json
import re
from typing import Dict, Any
from langchain_openai import ChatOpenAI

logger = logging.getLogger(__name__)


class InferDimensionsNode:
    """Infers component width and length from attributes."""
    
    def __init__(self, llm: ChatOpenAI):
        """Initialize the infer dimensions node.
        
        Args:
            llm: Language model for dimension inference
        """
        self.llm = llm
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to infer dimensions.
        
        Args:
            state: Current workflow state
            
        Returns:
            Updated state with inferred dimensions
        """
        logger.info("Inferring component width and length from attributes")
        
        if not state.get("attributes"):
            logger.warning("No attributes available to infer dimensions")
            state["dimensions"] = {
                "width": "N/A",
                "length": "N/A",
                "width_explanation": "Not enough data",
                "length_explanation": "Not enough data"
            }
            return state
        
        try:
            prompt = (
                f"Given the following product attributes for {state['manufacturer']} {state['part_number']}: "
                f"{', '.join(f'{k}: {v}' for k, v in state['attributes'].items())}, "
                "infer the approximate width and length of the component in millimeters (mm) based on fields like: "
                "'Pitch - Mating', "
                "'Number of Positions', "
                "'Number of Rows', "
                "'Row Spacing - Mating' "
                "or similar. "
                "The number of Positions and Rows can help calculate overall dimensions when combined with Pitch and Row Spacing. "
                "Let's give these attributes a variable name for clarity: "
                "Pitch = Pitch - Mating, "
                "NumPos = Number of Positions, "
                "NumRows = Number of Rows, "
                "RowSpacing = Row Spacing - Mating. "
                "Use the following formulas if applicable: "
                "if NumRows > 1, Width = RowSpacing * NumRows; "
                "if NumRows == 1, Width = RowSpacing; "
                "Length = Pitch * (NumPos/NumRows). "
                "Return the result as a JSON dictionary in the format "
                "{'width': '<value>', 'length': '<value>', 'width_explanation': '<explanation>', 'length_explanation': '<explanation>'} "
                "with units (e.g., {'width': '10mm', 'length': '20mm', 'width_explanation': 'Calculated from Number of Positions and Pitch', "
                "'length_explanation': 'Based on Overall Contact Length'}) if inference is possible, or "
                "{'width': 'N/A', 'length': 'N/A', 'width_explanation': 'Not enough data', 'length_explanation': 'Not enough data'} if not."
            )
            
            response = self.llm.invoke(prompt)
            
            if isinstance(response.content, list):
                text_content = " ".join(
                    item.get("text", "")
                    for item in response.content
                    if isinstance(item, dict) and "text" in item
                )
            else:
                text_content = str(response.content).strip() if response.content else ""
            
            logger.info(f"Dimension inference response: {text_content}")
            
            # Parse the response into a dictionary
            dimensions: Dict[str, str] = {}
            
            # Try to extract JSON from the response
            try:
                # Look for JSON object in the response
                json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', text_content)
                if json_match:
                    json_str = json_match.group(0)
                    # Replace single quotes with double quotes for valid JSON
                    json_str = json_str.replace("'", '"')
                    dimensions = json.loads(json_str)
                    logger.info(f"Successfully parsed dimensions from JSON")
                else:
                    raise ValueError("No JSON object found in response")
                    
            except (json.JSONDecodeError, ValueError) as e:
                logger.error(f"Failed to parse dimensions as JSON: {str(e)}")
                # Fallback: try to extract key-value pairs manually
                try:
                    dimensions = {}
                    for key in ['width', 'length', 'width_explanation', 'length_explanation']:
                        # Look for patterns like "width': '10mm'" or "'width': '10mm'"
                        pattern = rf"['\"]?{key}['\"]?\s*:\s*['\"]([^'\"]+)['\"]"
                        match = re.search(pattern, text_content)
                        if match:
                            dimensions[key] = match.group(1)
                    
                    if not dimensions:
                        raise ValueError("Could not extract any dimensions")
                        
                except Exception as fallback_error:
                    logger.error(f"Fallback parsing also failed: {str(fallback_error)}")
                    dimensions = {
                        "width": "N/A",
                        "length": "N/A",
                        "width_explanation": "Not enough data",
                        "length_explanation": "Not enough data"
                    }
            
            state["dimensions"] = dimensions
            logger.info(f"Inferred dimensions: {dimensions}")
            
        except Exception as e:
            logger.error(f"Dimension inference failed: {str(e)}")
            state["dimensions"] = {
                "width": "N/A",
                "length": "N/A",
                "width_explanation": "Not enough data",
                "length_explanation": "Not enough data"
            }
        
        return state
