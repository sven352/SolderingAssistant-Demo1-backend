"""
Manual test for MatchPinsToHolesNode
Tests the pin-to-hole matching logic.
Requires: state_6_holes.json (from ExtractHolePositionsNode)
Creates: state_7_matches.json

NOTE: This test requires ExtractComponentDataNode to run first for each component.
For simplicity, we'll use mock pin diameter data here.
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
from nodes.match_pins_to_holes_node import MatchPinsToHolesNode


def main():
    print("="*70)
    print("  Manual Test 7: MatchPinsToHolesNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_6_holes.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_6_extract_hole_positions.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_6_holes.json):")
    print(f"   THT Components: {len(input_state['tht_components'])}")
    print(f"   Holes: {len(input_state['holes'])}")
    print()
    
    # Reconstruct THTComponent objects with mock pin diameters
    # In real workflow, this data comes from ExtractComponentDataNode
    tht_components = []
    for comp_data in input_state['tht_components']:
        ref_id = comp_data['ref_id']
        position = input_state['positions'].get(ref_id, {'x': 0, 'y': 0})
        
        # Mock component data (use default dimensions and pin diameter)
        component = THTComponent(
            ref_id=ref_id,
            center_x=position.get('x', 0),
            center_y=position.get('y', 0),
            width="5.0mm",  # Default
            length="5.0mm",  # Default
            pins=[{'diameter': '0.5mm'}]  # Mock pin diameter
        )
        tht_components.append(component)
    
    # Reconstruct Hole objects
    holes = []
    for hole_data in input_state['holes']:
        hole = Hole(
            x=hole_data['x'],
            y=hole_data['y'],
            diameter=hole_data['diameter'],
            depth=hole_data['depth']
        )
        holes.append(hole)
    
    print("🔍 Matching pins to holes...")
    print(f"   Using default pin factor: 0.7")
    print()
    
    # Create node and execute
    node = MatchPinsToHolesNode(default_pin_factor=0.7)
    result = node(tht_components=tht_components, holes=holes)
    
    print()
    print("="*70)
    print("📤 Output State:")
    print("="*70)
    pprint(result, indent=2)
    print()
    
    # Summary
    print("="*70)
    print("📊 Summary")
    print("="*70)
    print(f"✅ Created {len(result)} matches:")
    for i, match in enumerate(result[:5], 1):  # Show first 5
        comp = match['component']
        hole = match['hole']
        print(f"   {i}. Component {comp.ref_id} → Hole at ({hole.x}, {hole.y})")
        print(f"      Pin: {match['pin_diameter']}mm, Hole: {hole.diameter}mm")
    if len(result) > 5:
        print(f"   ... and {len(result) - 5} more matches")
    print()
    
    # Save output state for next node (convert objects to dicts)
    matches_serializable = []
    for match in result:
        comp = match['component']
        hole = match['hole']
        matches_serializable.append({
            'component': {
                'ref_id': comp.ref_id,
                'center_x': comp.center_x,
                'center_y': comp.center_y,
                'width': comp.width,
                'length': comp.length
            },
            'hole': {
                'x': hole.x,
                'y': hole.y,
                'diameter': hole.diameter,
                'depth': hole.depth
            },
            'pin_diameter': match['pin_diameter']
        })
    
    output_state = {
        "project_dir": input_state['project_dir'],
        "matches": matches_serializable
    }
    
    output_file = Path(__file__).parent / "state_7_matches.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
