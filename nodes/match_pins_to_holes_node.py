"""
Node for matching pins to holes
"""
from typing import List, Dict
import logging

from .base_node import BaseNode
from models import THTComponent, Hole


logger = logging.getLogger(__name__)


class MatchPinsToHolesNode(BaseNode):
    """
    Matches component pins to PCB holes based on spatial proximity
    """

    def __init__(self, default_pin_factor: float = 0.7):
        """
        Initialize the node

        Args:
            default_pin_factor: Default factor to calculate pin diameter from hole diameter
        """
        super().__init__("MatchPinsToHoles")
        self.default_pin_factor = default_pin_factor

    def execute(self, tht_components: List[THTComponent], holes: List[Hole]) -> List[Dict[str, float]]:
        """
        Match pins to holes based on component area

        Args:
            tht_components: List of THT components
            holes: List of holes

        Returns:
            List of dictionaries containing match information
        """
        matches = []
        for component in tht_components:
            # Calculate component bounding box
            x_min = component.center_x - component.width / 2
            x_max = component.center_x + component.width / 2
            y_min = component.center_y - component.length / 2
            y_max = component.center_y + component.length / 2

            for hole in holes:
                # Check if hole is within component bounds
                if (x_min <= hole.x <= x_max and y_min <= hole.y <= y_max):
                    for pin in component.pins:
                        matches.append({
                            'component_id': component.ref_id,
                            'hole_x': hole.x,
                            'hole_y': hole.y,
                            'hole_diameter': hole.diameter,
                            'hole_depth': hole.depth,
                            'pin_diameter': pin.get('diameter', hole.diameter * self.default_pin_factor)
                        })

        logger.info(f"matches_length: {len(matches)}")
        return matches
