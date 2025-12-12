"""
Manual test for ExtractHolePositionsNode
Tests the hole position extraction from drill positions file.
Requires: state_5_diameters.json (from ExtractHoleDiametersNode)
Creates: state_6_holes.json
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

from langchain_openai import ChatOpenAI
from nodes.extract_hole_positions_node import ExtractHolePositionsNode


def main():
    print("="*70)
    print("  Manual Test 6: ExtractHolePositionsNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_5_diameters.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_5_extract_hole_diameters.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_5_diameters.json):")
    pprint(input_state, indent=2)
    print()
    
    project_dir = Path(input_state['project_dir'])
    drill_positions_file = input_state['files']['drill_positions']
    diameters = input_state['diameters']
    layer_thickness = input_state['layer_thickness']
    
    if not drill_positions_file:
        print("❌ No drill positions file identified!")
        return
    
    # Initialize LLM
    print("🤖 Initializing LLM (gpt-4o-mini with JSON mode)...")
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    print()
    
    # Create node and execute
    print(f"📍 Extracting hole positions from: {drill_positions_file}")
    print(f"   Using layer thickness: {layer_thickness} mm")
    node = ExtractHolePositionsNode(
        project_dir=project_dir,
        llm_json=llm_json,
        layer_thickness=layer_thickness
    )
    result = node(drill_positions_file=drill_positions_file, diameters=diameters)
    
    print()
    print("="*70)
    print("📤 Output State:")
    print("="*70)
    
    # Convert Hole objects to dict for display
    holes_display = []
    for hole in result:
        holes_display.append({
            "x": hole.x,
            "y": hole.y,
            "diameter": hole.diameter,
            "depth": hole.depth
        })
    pprint(holes_display, indent=2)
    print()
    
    # Summary
    print("="*70)
    print("📊 Summary")
    print("="*70)
    print(f"✅ Extracted {len(result)} holes")
    print(f"   Sample (first 3):")
    for i, hole in enumerate(result[:3], 1):
        print(f"   {i}. X={hole.x}, Y={hole.y}, Diameter={hole.diameter}mm, Depth={hole.depth}mm")
    print()
    
    # Save output state for next node
    output_state = {
        "project_dir": str(project_dir),
        "files": input_state['files'],
        "tht_components": input_state['tht_components'],
        "positions": input_state['positions'],
        "layer_thickness": input_state['layer_thickness'],
        "diameters": input_state['diameters'],
        "holes": holes_display  # Save as dict for JSON serialization
    }
    
    output_file = Path(__file__).parent / "state_6_holes.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
