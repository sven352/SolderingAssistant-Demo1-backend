"""
Data models for THT Solder Calculator
"""
from dataclasses import dataclass
from typing import List, Dict


@dataclass
class THTComponent:
    """Data class to store THT component information"""
    ref_id: str
    center_x: float
    center_y: float
    width: float
    length: float
    pins: List[Dict[str, float]]
    rotation: float = 0.0  # Rotation angle in degrees


@dataclass
class Hole:
    """Data class to store hole information"""
    x: float
    y: float
    diameter: float
    layer_thickness: float
    tool_id: str = None  # Tool identifier (e.g., 'T01')
    original_cord_value: str = None  # Original coordinate string (e.g., 'X-00037515Y-00053875')
