"""
Node for matching PCB holes to THT components by rectangle containment.

This implements the SAME geometric logic as the React Viewer:
- Component is drawn as a rectangle centered at (center_x, center_y)
- Rectangle dimensions come from component_width_and_length_results (with fallbacks)
- Rectangle rotation uses (rotation - 90) degrees by default (matches the Viewer)

A hole is considered "matched" to a component if the hole center lies within the
component rectangle (optionally with a small padding margin).
"""

from __future__ import annotations

import logging
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from .base_node import BaseNode

logger = logging.getLogger(__name__)


class MatchPinsToHolesNode(BaseNode):
    """
    Matches holes to THT components by checking which holes lie within the component rectangle.
    Output rows are "hole-level matches" (one match per hole) suitable for solder volume calculation.
    """

    def __init__(
        self,
        rotation_offset_deg: float = -90.0,   # <-- matches your Konva viewer: rotation={pos.rotation - 90}
        padding_mm: float = 0.0,             # expand rectangle half-extents by this margin
        assign_strategy: str = "nearest_center",  # if a hole lies in multiple rectangles
        default_width_mm: float = 5.0,
        default_length_mm: float = 10.0,
        default_pin_diameter_mm: float = 0.5,
        fallback_pin_factor: float = 0.7,    # if pin diameter unknown: pin = hole_diameter * factor
    ):
        super().__init__("MatchPinsToHoles")

        self.rotation_offset_deg = float(rotation_offset_deg)
        self.padding_mm = float(padding_mm)
        self.assign_strategy = str(assign_strategy)

        self.default_width_mm = float(default_width_mm)
        self.default_length_mm = float(default_length_mm)
        self.default_pin_diameter_mm = float(default_pin_diameter_mm)
        self.fallback_pin_factor = float(fallback_pin_factor)

    # ---------------------------
    # Logging overrides (avoid massive logs)
    # ---------------------------
    def log_input(self, **kwargs) -> None:
        tht_components = kwargs.get("tht_components", []) or []
        holes = kwargs.get("holes", []) or []
        logger.info(f"[{self.node_name}] INPUT (summary):")
        logger.info(f"  tht_components: {len(tht_components)}")
        logger.info(f"  holes: {len(holes)}")
        logger.info(f"  rotation_offset_deg: {self.rotation_offset_deg}")
        logger.info(f"  padding_mm: {self.padding_mm}")
        logger.info(f"  assign_strategy: {self.assign_strategy}")

        # show available keys but not full blobs
        for k in ["component_center_positions", "component_width_and_length_results", "pin_diameter_results"]:
            if k in kwargs:
                v = kwargs.get(k)
                logger.info(f"  {k}: <{type(v).__name__}>")

    def log_output(self, output: Any) -> None:
        if isinstance(output, list):
            logger.info(f"[{self.node_name}] OUTPUT: matches={len(output)}")
        else:
            logger.info(f"[{self.node_name}] OUTPUT: <{type(output).__name__}>")
        logger.info(f"[{self.node_name}] COMPLETED")
        logger.info("========================================")

    # ---------------------------
    # Parsing helpers
    # ---------------------------
    @staticmethod
    def _parse_first_float(value: Any) -> Optional[float]:
        """
        Parse a float from:
          - float/int
          - strings like "0.635 mm", "5.08mm", "9.80"
        Returns None if not parseable.
        """
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if not isinstance(value, str):
            return None
        m = re.search(r"[-+]?\d+(?:\.\d+)?", value.replace(",", "."))
        if not m:
            return None
        try:
            return float(m.group(0))
        except ValueError:
            return None

    def _extract_global_dims_mm(self, component_width_and_length_results: Any) -> Tuple[float, float]:
        """
        Your state JSON can store dims in multiple shapes.
        Viewer expects:
          component_width_and_length_results: {width: "...", length: "..."}
        But your saved state shows:
          component_width_and_length_results: { ..., dimensions: {width: "...", length: "..."} }

        This tries both (plus fallbacks).
        """
        w = None
        l = None

        if isinstance(component_width_and_length_results, dict):
            # Preferred: direct
            w = self._parse_first_float(component_width_and_length_results.get("width"))
            l = self._parse_first_float(component_width_and_length_results.get("length"))

            # Common in your state: nested "dimensions"
            if (w is None or l is None) and isinstance(component_width_and_length_results.get("dimensions"), dict):
                dims = component_width_and_length_results["dimensions"]
                w = w if w is not None else self._parse_first_float(dims.get("width"))
                l = l if l is not None else self._parse_first_float(dims.get("length"))

        # Fallback defaults
        width_mm = float(w) if w is not None else self.default_width_mm
        length_mm = float(l) if l is not None else self.default_length_mm

        # Match Viewer behavior: ensure longer dimension is height (length)
        if width_mm > length_mm:
            width_mm, length_mm = length_mm, width_mm

        return width_mm, length_mm

    @staticmethod
    def _rotate_xy(x: float, y: float, angle_deg: float) -> Tuple[float, float]:
        """Rotate (x,y) about origin by angle_deg."""
        a = math.radians(angle_deg)
        ca, sa = math.cos(a), math.sin(a)
        return x * ca - y * sa, x * sa + y * ca

    def _point_in_rotated_rect(
        self,
        px: float,
        py: float,
        cx: float,
        cy: float,
        width_mm: float,
        length_mm: float,
        rotation_deg: float,
        padding_mm: float,
    ) -> bool:
        """
        Check if point (px,py) lies within a rectangle centered at (cx,cy),
        of size (width_mm x length_mm), rotated by rotation_deg around center.
        """
        dx = px - cx
        dy = py - cy

        # transform point into rectangle local coordinates (undo rotation)
        lx, ly = self._rotate_xy(dx, dy, -rotation_deg)

        half_w = 0.5 * width_mm + padding_mm
        half_l = 0.5 * length_mm + padding_mm

        return (abs(lx) <= half_w) and (abs(ly) <= half_l)

    @staticmethod
    def _dist(ax: float, ay: float, bx: float, by: float) -> float:
        return math.hypot(ax - bx, ay - by)

    @staticmethod
    def _normalize_hole(h: Any) -> Dict[str, Any]:
        """Accept dict-like hole or object-like hole, return dict with expected keys."""
        if isinstance(h, dict):
            return {
                "x": float(h.get("x", 0.0)),
                "y": float(h.get("y", 0.0)),
                "diameter": float(h.get("diameter", 0.0)) if h.get("diameter") is not None else 0.0,
                "layer_thickness": float(h.get("layer_thickness", 0.0)) if h.get("layer_thickness") is not None else 0.0,
                "tool_id": h.get("tool_id"),
                "original_cord_value": h.get("original_cord_value"),
            }

        # object with attributes
        return {
            "x": float(getattr(h, "x", 0.0)),
            "y": float(getattr(h, "y", 0.0)),
            "diameter": float(getattr(h, "diameter", 0.0) or 0.0),
            "layer_thickness": float(getattr(h, "layer_thickness", 0.0) or 0.0),
            "tool_id": getattr(h, "tool_id", None),
            "original_cord_value": getattr(h, "original_cord_value", None),
        }

    @staticmethod
    def _normalize_component_ref_id(c: Any) -> Optional[str]:
        if isinstance(c, dict):
            return c.get("ref_id") or c.get("component_id")
        return getattr(c, "ref_id", None) or getattr(c, "component_id", None)

    def _pin_diameter_map(self, pin_diameter_results: Any) -> Dict[str, float]:
        """
        Build {ref_id: pin_diameter_mm} from state["pin_diameter_results"] if present.
        """
        out: Dict[str, float] = {}
        if not isinstance(pin_diameter_results, list):
            return out

        for row in pin_diameter_results:
            if not isinstance(row, dict):
                continue
            ref_id = row.get("ref_id")
            if not ref_id:
                continue
            pd = self._parse_first_float(row.get("pin_diameter"))
            if pd is not None:
                out[str(ref_id)] = float(pd)
        return out

    # ---------------------------
    # Main execution
    # ---------------------------
    def execute(
        self,
        tht_components: List[Any],
        holes: List[Any],
        component_center_positions: Dict[str, Dict[str, float]],
        component_width_and_length_results: Optional[Any] = None,
        pin_diameter_results: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        """
        Args:
            tht_components: list of components (dicts or objects) with at least ref_id
            holes: list of holes (dicts or objects) with x,y,diameter,layer_thickness
            component_center_positions: {ref_id: {x,y,rotation}}
            component_width_and_length_results: various shapes; used to get rectangle width/length
            pin_diameter_results: list of dicts; used to get pin diameter per component

        Returns:
            List of match dicts, one per matched hole, with keys compatible with CalculateSolderVolumeNode:
              - component_id
              - hole_x, hole_y
              - hole_diameter
              - hole_layer_thickness
              - pin_diameter
        """
        # Normalize holes
        holes_norm = [self._normalize_hole(h) for h in (holes or [])]

        # Global rectangle dims (same for all components unless you later add per-component dims)
        rect_w_mm, rect_l_mm = self._extract_global_dims_mm(component_width_and_length_results)

        # Pin diameter lookup per ref_id
        pin_diam_by_ref = self._pin_diameter_map(pin_diameter_results)

        # Prepare component rectangles
        components_rects: List[Dict[str, Any]] = []
        for c in (tht_components or []):
            ref_id = self._normalize_component_ref_id(c)
            if not ref_id:
                continue

            pos = component_center_positions.get(ref_id)
            if not isinstance(pos, dict):
                logger.warning(f"{ref_id}: missing component_center_positions entry -> skipping")
                continue

            cx = float(pos.get("x", 0.0))
            cy = float(pos.get("y", 0.0))
            rot = float(pos.get("rotation", 0.0))
            rot_viewer = rot + self.rotation_offset_deg  # viewer does: rotation - 90

            components_rects.append(
                {
                    "ref_id": ref_id,
                    "cx": cx,
                    "cy": cy,
                    "rotation_deg": rot_viewer,
                    "width_mm": rect_w_mm,
                    "length_mm": rect_l_mm,
                }
            )

        if not components_rects:
            logger.warning("No component rectangles available to match against.")
            return []

        # Match holes to rectangles
        matches: List[Dict[str, Any]] = []

        for idx, h in enumerate(holes_norm):
            hx, hy = float(h["x"]), float(h["y"])

            candidates: List[Dict[str, Any]] = []
            for comp in components_rects:
                inside = self._point_in_rotated_rect(
                    px=hx,
                    py=hy,
                    cx=comp["cx"],
                    cy=comp["cy"],
                    width_mm=comp["width_mm"],
                    length_mm=comp["length_mm"],
                    rotation_deg=comp["rotation_deg"],
                    padding_mm=self.padding_mm,
                )
                if inside:
                    candidates.append(comp)

            if not candidates:
                continue

            # If multiple rectangles contain it, choose one
            chosen = candidates[0]
            if len(candidates) > 1:
                if self.assign_strategy == "nearest_center":
                    chosen = min(
                        candidates,
                        key=lambda c: self._dist(hx, hy, float(c["cx"]), float(c["cy"]))
                    )
                else:
                    # fallback: first
                    chosen = candidates[0]

            ref_id = chosen["ref_id"]

            # Pin diameter selection
            pin_d = pin_diam_by_ref.get(ref_id)
            if pin_d is None:
                # fallback: hole_diameter * factor, else default
                try:
                    pin_d = float(h["diameter"]) * self.fallback_pin_factor
                except Exception:
                    pin_d = self.default_pin_diameter_mm

            matches.append(
                {
                    # required for your volume node
                    "component_id": ref_id,
                    "hole_x": float(hx),
                    "hole_y": float(hy),
                    "hole_diameter": float(h["diameter"]),
                    "hole_layer_thickness": float(h["layer_thickness"]),
                    "pin_diameter": float(pin_d),

                    # extra debug fields (helpful in JSON/inspection)
                    "match_method": "rect_contains",
                    "hole_index": int(idx),
                    "tool_id": h.get("tool_id"),
                    "original_cord_value": h.get("original_cord_value"),
                    "component_center_x": float(chosen["cx"]),
                    "component_center_y": float(chosen["cy"]),
                    "component_rotation_deg_viewer": float(chosen["rotation_deg"]),
                    "component_width_mm": float(chosen["width_mm"]),
                    "component_length_mm": float(chosen["length_mm"]),
                }
            )

        logger.info(
            f"Matched {len(matches)}/{len(holes_norm)} holes "
            f"to {len(components_rects)} THT component rectangle(s)."
        )
        return matches
