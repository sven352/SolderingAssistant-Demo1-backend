"""
Node for matching THT pins to PCB holes using a robust pattern-based algorithm.

Key properties:
- Does NOT rely on width/length axis interpretation.
- Uses local gating (radius) around component center to avoid stealing holes from neighbors.
- Uses pin pattern (pin_count + pitch) and refines rotation slightly around PnP rotation.
- Uses Hungarian assignment (pure Python) to enforce 1:1 mapping pin -> hole.
"""

from __future__ import annotations

from typing import List, Dict, Tuple, Optional
import logging
import math

from .base_node import BaseNode

try:
    from models import THTComponent, Hole
except ImportError:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from models import THTComponent, Hole

logger = logging.getLogger(__name__)


class MatchPinsToHolesNode(BaseNode):
    """
    Matches component pins to PCB holes based on pin-pattern fitting + optimal assignment.
    """

    def __init__(
        self,
        default_pin_factor: float = 0.7,
        gate_margin_mm: float = 2.0,
        rotation_sweep_deg: float = 15.0,
        rotation_step_deg: float = 1.0,
        base_tol_mm: float = 0.45,
        tol_pitch_factor: float = 0.25,
        max_cost_mm: float = 3.0,
    ):
        """
        Args:
            default_pin_factor: if pin diameter missing, use hole_diameter * factor
            gate_margin_mm: extra radius margin for local gating around component center
            rotation_sweep_deg: +/- sweep around provided component.rotation
            rotation_step_deg: step size for rotation sweep
            base_tol_mm: base matching tolerance in mm
            tol_pitch_factor: additional tolerance proportional to pitch (min pitch * factor)
            max_cost_mm: distances larger than this are treated as "too far" in assignment
        """
        super().__init__("MatchPinsToHoles")
        self.default_pin_factor = default_pin_factor
        self.gate_margin_mm = gate_margin_mm
        self.rotation_sweep_deg = rotation_sweep_deg
        self.rotation_step_deg = rotation_step_deg
        self.base_tol_mm = base_tol_mm
        self.tol_pitch_factor = tol_pitch_factor
        self.max_cost_mm = max_cost_mm

    # -----------------------------
    # Geometry helpers
    # -----------------------------
    @staticmethod
    def _rotate_xy(x: float, y: float, angle_deg: float) -> Tuple[float, float]:
        """Rotate point (x,y) around origin by angle_deg."""
        a = math.radians(angle_deg)
        ca, sa = math.cos(a), math.sin(a)
        return (x * ca - y * sa, x * sa + y * ca)

    @staticmethod
    def _dist(ax: float, ay: float, bx: float, by: float) -> float:
        return math.hypot(ax - bx, ay - by)

    # -----------------------------
    # Pin template generation
    # -----------------------------
    @staticmethod
    def _factor_pairs(n: int) -> List[Tuple[int, int]]:
        """All (rows, cols) with rows*cols=n."""
        pairs = []
        for r in range(1, int(math.sqrt(n)) + 1):
            if n % r == 0:
                c = n // r
                pairs.append((r, c))
        # include swapped too
        more = []
        for r, c in pairs:
            if r != c:
                more.append((c, r))
        pairs.extend(more)
        # sort: prefer "compact" first (avoid crazy skinny by default)
        pairs.sort(key=lambda rc: (abs(rc[0] - rc[1]), -max(rc[0], rc[1])))
        return pairs

    @staticmethod
    def _make_grid_points(rows: int, cols: int, pitch_x: float, pitch_y: float) -> List[Tuple[float, float]]:
        """
        Build local pin positions centered at (0,0).
        cols go along +x, rows along +y.
        """
        pts = []
        x0 = (cols - 1) / 2.0
        y0 = (rows - 1) / 2.0
        for r in range(rows):
            for c in range(cols):
                x = (c - x0) * pitch_x
                y = (r - y0) * pitch_y
                pts.append((x, y))
        return pts

    def _generate_templates(
        self,
        pin_count: int,
        pitch_x: Optional[float],
        pitch_y: Optional[float],
    ) -> List[Dict]:
        """
        Returns list of templates:
          { "rows": r, "cols": c, "points": [(x,y), ...] }
        """
        if pin_count <= 0:
            return []

        # If pitch unknown, we can't build a meaningful template.
        # (You can extend this later by estimating pitch from holes.)
        if not pitch_x or not pitch_y:
            return []

        templates = []
        for rows, cols in self._factor_pairs(pin_count):
            # Most THT connectors are 1xN or 2x(N/2) etc.
            # We won't hard filter; scoring will reject nonsense.
            pts = self._make_grid_points(rows, cols, pitch_x, pitch_y)
            templates.append({"rows": rows, "cols": cols, "points": pts})
        return templates

    # -----------------------------
    # Hungarian assignment (pure Python)
    # -----------------------------
    @staticmethod
    def _hungarian(cost: List[List[float]]) -> List[int]:
        """
        Hungarian algorithm for square cost matrix.
        Returns assignment: row i -> col assignment[i]
        Implementation: O(n^3), good for small/medium N (pins usually <= ~100).
        """
        n = len(cost)
        u = [0.0] * (n + 1)
        v = [0.0] * (n + 1)
        p = [0] * (n + 1)
        way = [0] * (n + 1)

        for i in range(1, n + 1):
            p[0] = i
            j0 = 0
            minv = [float("inf")] * (n + 1)
            used = [False] * (n + 1)
            while True:
                used[j0] = True
                i0 = p[j0]
                delta = float("inf")
                j1 = 0
                for j in range(1, n + 1):
                    if not used[j]:
                        cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                        if cur < minv[j]:
                            minv[j] = cur
                            way[j] = j0
                        if minv[j] < delta:
                            delta = minv[j]
                            j1 = j
                for j in range(0, n + 1):
                    if used[j]:
                        u[p[j]] += delta
                        v[j] -= delta
                    else:
                        minv[j] -= delta
                j0 = j1
                if p[j0] == 0:
                    break
            while True:
                j1 = way[j0]
                p[j0] = p[j1]
                j0 = j1
                if j0 == 0:
                    break

        assignment = [-1] * n
        for j in range(1, n + 1):
            if p[j] != 0:
                assignment[p[j] - 1] = j - 1
        return assignment

    # -----------------------------
    # Core evaluation
    # -----------------------------
    def _gate_holes(self, component: THTComponent, holes: List[Hole], pitch_x: Optional[float], pitch_y: Optional[float]) -> List[Hole]:
        """
        Local gating to avoid capturing holes from neighboring components.
        We use a circle around component center based on body diagonal + margin.
        """
        cx, cy = component.center_x, component.center_y
        w = float(getattr(component, "width", 0.0) or 0.0)
        l = float(getattr(component, "length", 0.0) or 0.0)

        diag = math.hypot(w, l)
        r = 0.5 * diag + self.gate_margin_mm

        # Expand a bit if pitch exists (pins can extend beyond body bbox in some libs)
        if pitch_x and pitch_y:
            r += 2.0 * max(pitch_x, pitch_y)

        gated = []
        for h in holes:
            if self._dist(h.x, h.y, cx, cy) <= r:
                gated.append(h)

        return gated

    def _build_cost_matrix(
        self,
        pins_xy: List[Tuple[float, float]],
        holes: List[Hole],
        tol: float,
    ) -> Tuple[List[List[float]], int, int]:
        """
        Build padded square cost matrix.
        pins_xy: N pins
        holes: M holes
        tol: inlier tolerance (mm)
        Returns: (cost_matrix, N, M)
        """
        N = len(pins_xy)
        M = len(holes)
        K = max(N, M)

        BIG = 1e6
        TOO_FAR = 1e5

        cost = [[BIG] * K for _ in range(K)]

        # pin->hole costs
        for i in range(N):
            px, py = pins_xy[i]
            for j in range(M):
                hx, hy = holes[j].x, holes[j].y
                d = math.hypot(px - hx, py - hy)
                # distances bigger than max_cost are discouraged heavily
                if d > self.max_cost_mm:
                    cost[i][j] = TOO_FAR
                else:
                    cost[i][j] = d

        # dummy assignments:
        # - for unmatched pins: allow assignment to dummy columns at cost ~ TOO_FAR
        for i in range(N):
            for j in range(M, K):
                cost[i][j] = TOO_FAR

        # - extra dummy rows (if M > N): fill with zeros to allow unused holes
        for i in range(N, K):
            for j in range(K):
                cost[i][j] = 0.0

        return cost, N, M

    def _evaluate_candidate(
        self,
        component: THTComponent,
        template_points: List[Tuple[float, float]],
        holes: List[Hole],
        rotation_deg: float,
        tol: float,
    ) -> Dict:
        """
        Evaluate one (template, rotation) candidate:
        - Predict pin locations using component center + rotation
        - Hungarian assignment for 1:1 mapping
        - Score by coverage + RMS
        """
        cx, cy = component.center_x, component.center_y

        # predicted pin positions in board coords
        pins_xy = []
        for (x, y) in template_points:
            rx, ry = self._rotate_xy(x, y, rotation_deg)
            pins_xy.append((rx + cx, ry + cy))

        cost, N, M = self._build_cost_matrix(pins_xy, holes, tol)
        assignment = self._hungarian(cost)  # row i -> col j

        matches = []
        dists = []
        for pin_i in range(N):
            col = assignment[pin_i]
            if col is None or col < 0 or col >= M:
                continue
            hx, hy = holes[col].x, holes[col].y
            px, py = pins_xy[pin_i]
            d = math.hypot(px - hx, py - hy)
            if d <= tol:
                matches.append((pin_i, col, d, px, py))
                dists.append(d)

        coverage = len(matches) / float(N) if N else 0.0
        rms = math.sqrt(sum(dd * dd for dd in dists) / len(dists)) if dists else float("inf")

        # mild diameter-consistency penalty (helps distinguish mounting holes, mixed sets)
        if matches:
            dias = [holes[col].diameter for _, col, *_ in matches]
            mean_d = sum(dias) / len(dias)
            var_d = sum((d - mean_d) ** 2 for d in dias) / len(dias)
            dia_std = math.sqrt(var_d)
        else:
            dia_std = 0.0

        # Score: prioritize full coverage, then low RMS, then low diameter spread.
        # Coverage dominates to avoid "slightly better RMS but missing pins".
        score = (
            10.0 * coverage
            - 2.0 * (rms if math.isfinite(rms) else 1e3)
            - 0.25 * dia_std
        )

        return {
            "score": score,
            "coverage": coverage,
            "rms": rms,
            "rotation_deg": rotation_deg,
            "matches": matches,  # list of (pin_i, hole_j, dist, pin_x, pin_y)
        }

    # -----------------------------
    # Public execution
    # -----------------------------
    def execute(self, tht_components: List[THTComponent], holes: List[Hole]) -> List[Dict[str, float]]:
        """
        Returns list of dictionaries containing match information.
        Each returned row corresponds to a specific pin -> hole mapping (1:1).

        Output fields:
          - component_id
          - pin_index
          - pin_x, pin_y (predicted)
          - hole_x, hole_y
          - hole_diameter, hole_layer_thickness
          - pin_diameter
          - distance
          - chosen_rotation_deg
          - layout_rows, layout_cols
        """
        results: List[Dict[str, float]] = []

        for component in tht_components:
            # pin_count: prefer explicit, else len(pins)
            pin_count = int(getattr(component, "pin_count", 0) or 0)
            if pin_count <= 0:
                pin_count = len(component.pins) if getattr(component, "pins", None) else 0

            pitch_x = getattr(component, "pitch_x", None)
            pitch_y = getattr(component, "pitch_y", None)

            logger.info(
                f"Processing {component.ref_id}: center=({component.center_x:.3f},{component.center_y:.3f}), "
                f"rotation={component.rotation:.3f}°, pin_count={pin_count}, pitch=({pitch_x},{pitch_y})"
            )

            # If we don't have a usable pin pattern, refuse loudly (better than wrong matches).
            templates = self._generate_templates(pin_count, pitch_x, pitch_y)
            if not templates:
                logger.warning(
                    f"Skipping {component.ref_id}: cannot build pin template "
                    f"(pin_count={pin_count}, pitch_x={pitch_x}, pitch_y={pitch_y})."
                )
                continue

            # Gate holes locally around component center
            gated_holes = self._gate_holes(component, holes, pitch_x, pitch_y)
            if len(gated_holes) < pin_count:
                logger.warning(
                    f"{component.ref_id}: gated_holes={len(gated_holes)} < pin_count={pin_count}. "
                    f"May not be able to fully match."
                )

            # Tolerance based on pitch + base_tol
            if pitch_x and pitch_y:
                min_pitch = min(float(pitch_x), float(pitch_y))
                tol = max(self.base_tol_mm, self.tol_pitch_factor * min_pitch)
            else:
                tol = self.base_tol_mm

            # Evaluate candidates
            best = None
            best_meta = None

            rot0 = float(getattr(component, "rotation", 0.0) or 0.0)
            sweep = self.rotation_sweep_deg
            step = self.rotation_step_deg

            rot_candidates = []
            k = int(round(sweep / step))
            for i in range(-k, k + 1):
                rot_candidates.append(rot0 + i * step)

            for tpl in templates:
                rows, cols = tpl["rows"], tpl["cols"]
                pts = tpl["points"]

                for rot in rot_candidates:
                    cand = self._evaluate_candidate(component, pts, gated_holes, rot, tol)
                    # Prefer higher coverage first, then higher score
                    if best is None:
                        best = cand
                        best_meta = (rows, cols)
                        continue

                    # hard preference: higher coverage
                    if cand["coverage"] > best["coverage"] + 1e-9:
                        best = cand
                        best_meta = (rows, cols)
                    elif abs(cand["coverage"] - best["coverage"]) <= 1e-9 and cand["score"] > best["score"]:
                        best = cand
                        best_meta = (rows, cols)

            if not best or best["coverage"] <= 0.0:
                logger.warning(f"{component.ref_id}: no viable match found.")
                continue

            rows, cols = best_meta if best_meta else (None, None)
            logger.info(
                f"{component.ref_id}: chosen layout {rows}x{cols}, "
                f"coverage={best['coverage']:.3f}, rms={best['rms']:.3f}mm, rot={best['rotation_deg']:.3f}°"
            )

            # Emit pin->hole matches
            # Note: if your component.pins list has per-pin diameters, we use them.
            for (pin_i, hole_j, dist, pin_x, pin_y) in best["matches"]:
                hole = gated_holes[hole_j]

                # pin diameter selection
                if component.pins and pin_i < len(component.pins):
                    pin_d = component.pins[pin_i].get("diameter", None)
                else:
                    pin_d = None
                if pin_d is None:
                    pin_d = hole.diameter * self.default_pin_factor

                results.append({
                    "component_id": component.ref_id,
                    "pin_index": int(pin_i),
                    "pin_x": float(pin_x),
                    "pin_y": float(pin_y),
                    "hole_x": float(hole.x),
                    "hole_y": float(hole.y),
                    "hole_diameter": float(hole.diameter),
                    "hole_layer_thickness": float(hole.layer_thickness),
                    "pin_diameter": float(pin_d),
                    "distance": float(dist),
                    "chosen_rotation_deg": float(best["rotation_deg"]),
                    "layout_rows": int(rows) if rows is not None else -1,
                    "layout_cols": int(cols) if cols is not None else -1,
                })

        logger.info(f"Total pin->hole matches: {len(results)}")
        return results
