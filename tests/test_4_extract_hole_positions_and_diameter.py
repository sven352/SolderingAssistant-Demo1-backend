"""
Manual test for ExtractHolePositionsNode
Tests the hole position extraction from drill positions file.
Requires: state_2_tht_components.json (from ExtractTHTComponentsNode)
Creates: state_3_hole_diameters_and_positions.json
Notes: Originally this node used the Pick and Place file to determine hole positions,
       but it has been changed to use the drill positions file (.TXT) because it containse bot diameters and positions.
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
from nodes.extract_hole_diameters_and_positions_node import ExtractHolePositionsNode


def main():
    print("="*70)
    print("  Manual Test 3: ExtractHolePositionsNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_3_component_center_positions_and_orientations.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_3_extract_hole_diameters.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_2_tht_components.json):")
    pprint(input_state, indent=2)
    print()
    
    project_dir = Path(input_state['project_dir'])
    drill_positions_file = input_state['files']['drill_positions']
    # diameters = input_state['diameters']
    
    # if not drill_positions_file:
    #     print("❌ No drill positions file identified!")
    #     return
    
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
    node = ExtractHolePositionsNode(
        project_dir=project_dir,
        llm_json=llm_json,
    )
    result = node(drill_positions_file=drill_positions_file)
    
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
            "layer_thickness": hole.layer_thickness,
            "tool_id": hole.tool_id,
            "original_cord_value": hole.original_cord_value
        })
    pprint(holes_display, indent=2)
    print()
    
    # Summary
    print("="*70)
    print("📊 Summary")
    print("="*70)
    print(f"✅ Extracted {len(result)} holes")
    
    # Count tools used
    tools_used = set(hole.tool_id for hole in result if hole.tool_id)
    print(f"   Tools used: {', '.join(sorted(tools_used))}")
    
    print(f"   Sample (first 5):")
    for i, hole in enumerate(result[:5], 1):
        print(f"   {i}. Tool={hole.tool_id}, X={hole.x:.4f}mm, Y={hole.y:.4f}mm, Diameter={hole.diameter}mm, Layer Thickness={hole.layer_thickness}mm, Original={hole.original_cord_value}")
    print()
    
    # Save output state for next node
    output_state = {
        "project_dir": str(project_dir),
        "files": input_state['files'],
        "tht_components": input_state['tht_components'],
        "component_center_positions": input_state['component_center_positions'],
        "holes": holes_display  # Save as dict for JSON serialization
    }
    
    output_file = Path(__file__).parent / "state_4_hole_positions_and_diameter.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
