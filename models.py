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


@dataclass
class Hole:
    """Data class to store hole information"""
    x: float
    y: float
    diameter: float
    depth: float
