"""
Manual test for MatchPinsToHolesNode (rectangle containment matching)

Input:  state_7_pin_diameters.json
Output: state_8_matches.json
"""

import sys
import json
from pathlib import Path
from pprint import pprint

# Add parent directory to path (same pattern as your other tests)
sys.path.insert(0, str(Path(__file__).parent.parent))

from nodes.match_pins_to_holes_node import MatchPinsToHolesNode


def main():
    print("=" * 70)
    print("  Manual Test 8: MatchPinsToHolesNode (Rectangle Containment)")
    print("=" * 70)
    print()

    tests_dir = Path(__file__).parent
    input_file = tests_dir / "state_7_pin_diameters.json"
    output_file = tests_dir / "state_8_matches.json"

    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Make sure state_7_pin_diameters.json exists in backend/tests/")
        return

    with open(input_file, "r", encoding="utf-8") as f:
        state = json.load(f)

    print("📥 Input State:")
    print(f"   Project: {state.get('project_dir', 'N/A')}")
    print(f"   THT Components: {len(state.get('tht_components', []))}")
    print(f"   Holes: {len(state.get('holes', []))}")
    print(f"   Center Positions: {len(state.get('component_center_positions', {}))}")
    print()

    tht_components = state.get("tht_components", [])
    holes = state.get("holes", [])
    component_center_positions = state.get("component_center_positions", {})

    # These are optional, but we pass them so the node can extract dims/pin diameters if available
    component_width_and_length_results = state.get("component_width_and_length_results")
    pin_diameter_results = state.get("pin_diameter_results")

    # Initialize node
    node = MatchPinsToHolesNode(
        rotation_offset_deg=-90.0,  # IMPORTANT: match your Viewer logic
        padding_mm=0.0,             # set >0 if you want slightly "fatter" rectangles
        assign_strategy="nearest_center",
    )

    print("🔍 Matching holes to THT component rectangles...")
    matches = node(
        tht_components=tht_components,
        holes=holes,
        component_center_positions=component_center_positions,
        component_width_and_length_results=component_width_and_length_results,
        pin_diameter_results=pin_diameter_results,
    )

    print()
    print("=" * 70)
    print("📤 Matches (first 10 shown):")
    print("=" * 70)
    pprint(matches[:10], indent=2)
    print()

    # Summary per component
    counts = {}
    for m in matches:
        cid = m.get("component_id", "UNKNOWN")
        counts[cid] = counts.get(cid, 0) + 1

    print("=" * 70)
    print("📊 Summary")
    print("=" * 70)
    print(f"✅ Total Matches: {len(matches)}")
    print(f"❌ Unmatched Holes: {len(holes) - len(matches)}")
    print("Matches by component:")
    for cid, cnt in sorted(counts.items(), key=lambda x: x[0]):
        print(f"   • {cid}: {cnt} hole(s)")
    print()

    # Write updated state
    output_state = dict(state)
    output_state["matches"] = matches
    output_state["match_summary"] = {
        "total_tht_components": len(tht_components),
        "total_holes": len(holes),
        "matched_holes": len(matches),
        "unmatched_holes": len(holes) - len(matches),
        "matches_by_component": counts,
        "match_method": "rect_contains",
        "rotation_offset_deg": -90.0,
        "padding_mm": 0.0,
    }

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)

    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
