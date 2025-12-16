"""
Manual test for MatchPinsToHolesNode (pattern-based matching).
Requires: state_7_pin_diameters.json
Creates: state_8_matches.json
"""

import sys
import json
from pathlib import Path
from pprint import pprint
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables
load_dotenv()

from models import THTComponent, Hole
from nodes.match_pins_to_holes_node import MatchPinsToHolesNode


def _parse_float_mm(s, default=None):
    if s is None:
        return default
    try:
        return float(str(s).replace("mm", "").strip())
    except Exception:
        return default


def _parse_pitch(pitch_str: str):
    """
    Parses pitch strings like:
      "0.635 × 0.635"
      "0.635 x 0.635"
      "0.635"
    Returns (pitch_x, pitch_y) or (None, None)
    """
    if not pitch_str:
        return None, None

    s = str(pitch_str).strip()
    s = s.replace("×", "x").replace("X", "x")
    # remove any non-number separators except dot and x and spaces
    parts = [p.strip() for p in s.split("x")]

    if len(parts) == 1:
        px = _parse_float_mm(parts[0], None)
        return px, px
    if len(parts) >= 2:
        px = _parse_float_mm(parts[0], None)
        py = _parse_float_mm(parts[1], None)
        return px, py

    return None, None


def main():
    print("=" * 70)
    print("  Manual Test 8: MatchPinsToHolesNode (Pattern-Based)")
    print("=" * 70)
    print()

    input_file = Path(__file__).parent / "state_7_pin_diameters.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_7_pin_diameter_workflow.py first to generate the state file.")
        return

    with open(input_file, "r", encoding="utf-8") as f:
        input_state = json.load(f)

    print("📥 Input State:")
    print(f"   THT Components: {len(input_state['tht_components'])}")
    print(f"   Holes: {len(input_state['holes'])}")
    print(f"   Component Positions: {len(input_state.get('component_center_positions', {}))}")
    print(f"   Pin Diameter Results: {len(input_state.get('pin_diameter_results', []))}")
    print()

    positions = input_state.get("component_center_positions", {})

    # Dimensions (still useful for gating radius)
    dim_results = input_state.get("component_width_and_length_results", {})
    width = _parse_float_mm(dim_results.get("width"), 5.0) or 5.0
    length = _parse_float_mm(dim_results.get("length"), 5.0) or 5.0

    # Attributes for pin_count and pitch
    attrs = dim_results.get("attributes", {}) or {}
    try:
        pin_count = int(str(attrs.get("Number of Contacts", "0")).strip())
    except Exception:
        pin_count = 0

    pitch_x, pitch_y = _parse_pitch(attrs.get("Pitch", None))

    print("📐 Component Attributes (from extracted datasheet info):")
    print(f"   pin_count: {pin_count}")
    print(f"   pitch_x, pitch_y: {pitch_x}, {pitch_y}")
    print()

    # Pin diameter map (ref_id -> float)
    pin_diameter_map = {}
    for pin_result in input_state.get("pin_diameter_results", []):
        pin_dia = pin_result.get("pin_diameter")
        if pin_dia:
            try:
                pin_dia_value = float(str(pin_dia).replace("mm", "").strip())
            except Exception:
                pin_dia_value = 0.5
        else:
            pin_dia_value = 0.5
        pin_diameter_map[pin_result["ref_id"]] = pin_dia_value

    # Build components
    tht_components = []
    for comp_data in input_state["tht_components"]:
        ref_id = comp_data["ref_id"]

        pos_data = positions.get(ref_id, {"x": 0.0, "y": 0.0, "rotation": 0.0})
        center_x = pos_data.get("x", 0.0)
        center_y = pos_data.get("y", 0.0)
        rotation = pos_data.get("rotation", 0.0)

        pin_diameter = pin_diameter_map.get(ref_id, 0.5)

        # If no pin_count, fall back to 1 (but matching will be weak)
        effective_pin_count = pin_count if pin_count > 0 else 1

        # Build one pin entry per expected pin (enables 1:1 assignment)
        pins = [{"diameter": pin_diameter, "index": i} for i in range(effective_pin_count)]

        component = THTComponent(
            ref_id=ref_id,
            center_x=center_x,
            center_y=center_y,
            width=width,
            length=length,
            pins=pins,
            rotation=rotation,
        )

        # Attach extra metadata for the node (safe even if model doesn't define fields)
        setattr(component, "pin_count", effective_pin_count)
        setattr(component, "pitch_x", pitch_x)
        setattr(component, "pitch_y", pitch_y)

        tht_components.append(component)

        print(f"📦 Component {ref_id}:")
        print(f"   Position: ({center_x:.3f}, {center_y:.3f})")
        print(f"   Dimensions: {width:.3f}mm × {length:.3f}mm")
        print(f"   Rotation: {rotation:.3f}°")
        print(f"   Pin Diameter: {pin_diameter:.3f}mm")
        print(f"   Pin Count: {effective_pin_count}")
        print(f"   Pitch: ({pitch_x}, {pitch_y})")
        print()

    # Build holes
    holes = []
    for hole_data in input_state["holes"]:
        hole = Hole(
            x=hole_data["x"],
            y=hole_data["y"],
            diameter=hole_data["diameter"],
            layer_thickness=hole_data["layer_thickness"],
        )
        # keep tool_id if your Hole model supports it (optional)
        if "tool_id" in hole_data:
            try:
                setattr(hole, "tool_id", hole_data["tool_id"])
            except Exception:
                pass
        holes.append(hole)

    print("🔍 Matching pins to holes (pattern-based)...")
    print(f"   Components: {len(tht_components)}")
    print(f"   Holes: {len(holes)}")
    print()

    node = MatchPinsToHolesNode(
        gate_margin_mm=2.0,
        rotation_sweep_deg=15.0,
        rotation_step_deg=1.0,
        base_tol_mm=0.45,
        tol_pitch_factor=0.25,
        max_cost_mm=3.0,
    )
    result = node(tht_components=tht_components, holes=holes)

    print()
    print("=" * 70)
    print("📤 Output Matches:")
    print("=" * 70)
    pprint(result, indent=2)
    print()

    print("=" * 70)
    print("📊 Summary")
    print("=" * 70)
    print(f"✅ Created {len(result)} pin->hole matches:")
    for m in result[:10]:
        print(
            f"   {m['component_id']} pin#{m['pin_index']} → hole ({m['hole_x']:.4f}, {m['hole_y']:.4f}) "
            f"dist={m['distance']:.3f}mm rot={m['chosen_rotation_deg']:.3f}° layout={m['layout_rows']}x{m['layout_cols']}"
        )
    if len(result) > 10:
        print(f"   ... and {len(result) - 10} more")
    print()

    output_state = {
        "project_dir": input_state["project_dir"],
        "files": input_state["files"],
        "tht_components": input_state["tht_components"],
        "holes": input_state.get("holes", []),
        "component_center_positions": input_state["component_center_positions"],
        "component_width_and_length_results": input_state.get("component_width_and_length_results", {}),
        "pin_diameter_results": input_state.get("pin_diameter_results", []),
        "matches": result,
    }

    output_file = Path(__file__).parent / "state_8_matches.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)

    print(f"💾 Saved output state to: {output_file.name}")


if __name__ == "__main__":
    main()
