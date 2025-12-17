"""
Manual test for CalculateSolderVolumeNode
Tests the solder volume calculation logic.

"""

import sys
import json
from pathlib import Path
from pprint import pprint
import os
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables
load_dotenv()

from models import THTComponent, Hole
from nodes.calculate_solder_volume_node import CalculateSolderVolumeNode


def main():
    print("="*70)
    print("  Manual Test 8: CalculateSolderVolumeNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_8_matches.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_7_match_pins_to_holes.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_8_matches.json):")
    print(f"   Matches: {len(input_state['matches'])}")
    if 'match_summary' in input_state:
        summary = input_state['match_summary']
        print(f"   Matched Holes: {summary.get('matched_holes', 'N/A')}")
        print(f"   Match Method: {summary.get('match_method', 'N/A')}")
    print()
    
    # The new match structure is already flat, no need to reconstruct
    matches = input_state['matches']
    
    print("🧮 Calculating solder volumes...")
    print(f"   Processing {len(matches)} pin-hole matches")
    print()
    
    # Create node and execute
    node = CalculateSolderVolumeNode()
    result = node.execute(matches=matches)
    
    print()
    print("="*70)
    print("📤 Output State (Results):")
    print("="*70)
    pprint(result, indent=2)
    print()
    
    # Summary
    print("="*70)
    print("📊 Summary")
    print("="*70)
    print(f"✅ Calculated solder volumes for {len(result)} pin-hole matches:")
    for i, res in enumerate(result[:5], 1):  # Show first 5
        print(f"   {i}. Component {res['component_id']} @ ({res['hole_x']:.3f}, {res['hole_y']:.3f}):")
        print(f"      Solder Volume: {res['solder_volume_mm3']:.3f} mm³")
        print(f"      Pin Ø: {res['pin_diameter']:.3f}mm, Hole Ø: {res['hole_diameter']:.3f}mm")
    if len(result) > 5:
        print(f"   ... and {len(result) - 5} more matches")
    print()
    
    # Calculate total
    total_volume = sum(r['solder_volume_mm3'] for r in result)
    print(f"📊 Total solder volume: {total_volume:.3f} mm³")
    print()
    
    # Save output
    output_state = {
        "project_dir": input_state.get("project_dir"),
        "files": input_state.get("files"),
        "tht_components": input_state.get("tht_components"),
        "holes": input_state.get("holes"),
        "component_center_positions": input_state.get("component_center_positions"),
        "component_width_and_length_results": input_state.get("component_width_and_length_results"),
        "pin_diameter_results": input_state.get("pin_diameter_results"),
        "matches": input_state.get("matches"),
        "match_summary": input_state.get("match_summary"),
        "solder_volumes": result,
        "total_solder_volume_mm3": total_volume
    }
    
    output_file = Path(__file__).parent / "state_9_solder_volumes.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print(f"📦 Total Solder Volume: {total_volume:.3f} mm³")
    print()
    
    # Save final output state
    output_state = {
        "project_dir": input_state['project_dir'],
        "results": result,
        "total_solder_volume": total_volume
    }
    
    output_file = Path(__file__).parent / "state_9_results.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved final results to: {output_file.name}")
    print()
    print("="*70)
    print("✅ ALL TESTS COMPLETED SUCCESSFULLY!")
    print("="*70)


if __name__ == "__main__":
    main()
