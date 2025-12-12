"""
Manual test for CalculateSolderVolumeNode
Tests the solder volume calculation logic.
Requires: state_7_matches.json (from MatchPinsToHolesNode)
Creates: state_8_results.json (final output)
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
    input_file = Path(__file__).parent / "state_7_matches.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_7_match_pins_to_holes.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_7_matches.json):")
    print(f"   Matches: {len(input_state['matches'])}")
    print()
    
    # Reconstruct match objects
    matches = []
    for match_data in input_state['matches']:
        comp_data = match_data['component']
        hole_data = match_data['hole']
        
        component = THTComponent(
            ref_id=comp_data['ref_id'],
            center_x=comp_data['center_x'],
            center_y=comp_data['center_y'],
            width=comp_data['width'],
            length=comp_data['length'],
            pins=[{'diameter': match_data['pin_diameter']}]
        )
        
        hole = Hole(
            x=hole_data['x'],
            y=hole_data['y'],
            diameter=hole_data['diameter'],
            depth=hole_data['depth']
        )
        
        matches.append({
            'component': component,
            'hole': hole,
            'pin_diameter': match_data['pin_diameter']
        })
    
    print("🧮 Calculating solder volumes...")
    print()
    
    # Create node and execute
    node = CalculateSolderVolumeNode()
    result = node(matches=matches)
    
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
    print(f"✅ Calculated solder volumes for {len(result)} components:")
    for i, res in enumerate(result[:5], 1):  # Show first 5
        print(f"   {i}. Component {res['ref_id']}:")
        print(f"      Solder Volume: {res['solder_volume']:.3f} mm³")
        print(f"      Pin Diameter: {res['pin_diameter']}, Hole Diameter: {res['hole_diameter']}")
    if len(result) > 5:
        print(f"   ... and {len(result) - 5} more components")
    print()
    
    # Calculate total
    total_volume = sum(r['solder_volume'] for r in result)
    print(f"📦 Total Solder Volume: {total_volume:.3f} mm³")
    print()
    
    # Save final output state
    output_state = {
        "project_dir": input_state['project_dir'],
        "results": result,
        "total_solder_volume": total_volume
    }
    
    output_file = Path(__file__).parent / "state_8_results.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved final results to: {output_file.name}")
    print()
    print("="*70)
    print("✅ ALL TESTS COMPLETED SUCCESSFULLY!")
    print("="*70)


if __name__ == "__main__":
    main()
