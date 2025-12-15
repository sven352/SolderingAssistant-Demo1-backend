"""
Manual test for ExtractLayerThicknessNode
Tests the PCB layer thickness extraction.
OLD: Requires: state_3_positions.json (from ExtractComponentPositionsNode) 
NEW: Requires: state_3_hole_diameters_and_positions.json (from ExtractHolePositionsNode)
Creates: state_4_layer_thickness.json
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
from nodes.extract_layer_thickness_node import ExtractLayerThicknessNode


def main():
    print("="*70)
    print("  Manual Test 4: ExtractLayerThicknessNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_4_hole_positions_and_diameter.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_4_extract_hole_positions_and_diameter.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_3_hole_diameters_and_positions.json):")
    pprint(input_state, indent=2)
    print()
    
    project_dir = Path(input_state['project_dir'])
    layer_stack_file = input_state['files']['layer_stack']
    
    if not layer_stack_file:
        print("❌ No layer stack file identified!")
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
    print(f"📏 Extracting layer thickness from: {layer_stack_file}")
    node = ExtractLayerThicknessNode(project_dir=project_dir, llm_json=llm_json)
    result = node(layer_stack_file=layer_stack_file)
    
    print()
    print("="*70)
    print("📤 Output:")
    print("="*70)
    print(f"Layer Thickness: {result} mm")
    print()
    
    # Summary
    print("="*70)
    print("📊 Summary")
    print("="*70)
    print(f"✅ Layer thickness: {result} mm")
    print(f"   Updating {len(input_state.get('holes', []))} holes with layer_thickness value")
    print()
    
    # Update each hole with the layer_thickness value
    updated_holes = []
    for hole in input_state.get('holes', []):
        hole_copy = hole.copy()
        hole_copy['layer_thickness'] = result
        # Remove the old 'depth' field if it exists
        if 'depth' in hole_copy:
            del hole_copy['depth']
        updated_holes.append(hole_copy)
    
    # Save output state for next node
    output_state = {
        "project_dir": str(project_dir),
        "files": input_state['files'],
        "tht_components": input_state['tht_components'],
        "component_center_positions": input_state['component_center_positions'],
        "holes": updated_holes
    }
    
    output_file = Path(__file__).parent / "state_5_layer_thickness.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
