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
            matches: List of pin-hole match dictionaries

        Returns:
            List of dictionaries containing solder volume results
        """
        results = []
        for match in matches:
            hole_area = 3.14159 * (match['hole_diameter'] / 2) ** 2
            pin_area = 3.14159 * (match['pin_diameter'] / 2) ** 2
            volume = (hole_area - pin_area) * match['hole_layer_thickness']
            results.append({
                'component_id': match['component_id'],
                'hole_x': match['hole_x'],
                'hole_y': match['hole_y'],
                'solder_volume_mm3': volume
            })

        logger.info(f"solder_volume_results_length: {len(results)}")
        return results
