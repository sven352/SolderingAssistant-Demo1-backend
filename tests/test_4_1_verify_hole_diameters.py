"""
Manual test for ExtractHoleDiametersNode
Tests the hole diameter extraction from drill diameters file.
Requires: state_4_layer_thickness.json (from ExtractLayerThicknessNode)
Creates: state_5_diameters.json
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
from backend.nodes.verify_hole_diameters_node import ExtractHoleDiametersNode


def main():
    print("="*70)
    print("  Manual Test 5: ExtractHoleDiametersNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_3_component_positions_and_orientations.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_4_extract_layer_thickness.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_4_layer_thickness.json):")
    pprint(input_state, indent=2)
    print()
    
    project_dir = Path(input_state['project_dir'])
    drill_diameters_file = input_state['files']['drill_diameters']
    
    if not drill_diameters_file:
        print("❌ No drill diameters file identified!")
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
    print(f"⭕ Extracting hole diameters from: {drill_diameters_file}")
    node = ExtractHoleDiametersNode(project_dir=project_dir, llm_json=llm_json)
    result = node(drill_diameters_file=drill_diameters_file)
    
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
    print(f"✅ Extracted {len(result)} hole diameter mappings:")
    for tool_code, diameter in result.items():
        print(f"   • Tool {tool_code}: {diameter} mm")
    print()
    
    # Save output state for next node
    output_state = {
        "project_dir": str(project_dir),
        "files": input_state['files'],
        "tht_components": input_state['tht_components'],
        "positions": input_state['positions'],
        "layer_thickness": input_state['layer_thickness'],
        "diameters": result
    }
    
    output_file = Path(__file__).parent / "state_5_diameters.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
