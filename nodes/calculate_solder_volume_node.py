"""
Node for calculating solder volume
"""
from typing import List, Dict
import logging

from .base_node import BaseNode


logger = logging.getLogger(__name__)


class CalculateSolderVolumeNode(BaseNode):
    """
    Calculates solder volume for each pin-hole match
    """

    def __init__(self):
        """Initialize the node"""
        super().__init__("CalculateSolderVolume")

    def execute(self, matches: List[Dict[str, float]]) -> List[Dict[str, float]]:
        """
        Calculate solder volume for each pin-hole match

        Args:
            matches: List of pin-hole match dictionaries with flat structure
                    containing component_id, hole_x, hole_y, hole_diameter, 
                    hole_layer_thickness, pin_diameter, etc.

        Returns:
            List of dictionaries containing solder volume results
        """
        results = []
        for match in matches:
            # Extract values - handle both string and numeric formats
            hole_diameter = float(str(match['hole_diameter']).replace('mm', '').strip())
            pin_diameter = float(str(match['pin_diameter']).replace('mm', '').strip())
            layer_thickness = float(str(match['hole_layer_thickness']).replace('mm', '').strip())
            
            # Calculate areas and volume
            hole_area = 3.14159 * (hole_diameter / 2) ** 2
            pin_area = 3.14159 * (pin_diameter / 2) ** 2
            volume = (hole_area - pin_area) * layer_thickness
            
            # Build result with all relevant match info
            result = {
                'component_id': match['component_id'],
                'hole_x': match['hole_x'],
                'hole_y': match['hole_y'],
                'hole_diameter': hole_diameter,
                'pin_diameter': pin_diameter,
                'hole_layer_thickness': layer_thickness,
                'solder_volume_mm3': volume
            }
            
            # Include optional fields if present
            for key in ['match_method', 'hole_index', 'tool_id', 'original_cord_value']:
                if key in match:
                    result[key] = match[key]
                    
            results.append(result)

        logger.info(f"Calculated solder volumes for {len(results)} pin-hole matches")
        return results
