"""
Manual test for ExtractComponentPositionsNode
Tests the component position extraction from Pick-and-Place file.
Requires: state_2_tht_components.json (from ExtractTHTComponentsNode)
Creates: state_3_positions.json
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
from nodes.extract_component_positions_node import ExtractComponentPositionsNode


def main():
    print("="*70)
    print("  Manual Test 3: ExtractComponentPositionsNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_2_tht_components.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_2_extract_tht_components.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_2_tht_components.json):")
    pprint(input_state, indent=2)
    print()
    
    project_dir = Path(input_state['project_dir'])
    pick_place_file = input_state['files']['pick_and_place']
    
    if not pick_place_file:
        print("❌ No pick-and-place file identified!")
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
    print(f"📍 Extracting component positions from: {pick_place_file}")
    node = ExtractComponentPositionsNode(project_dir=project_dir, llm_json=llm_json)
    result = node(pick_place_file=pick_place_file)
    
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
    print(f"✅ Extracted positions for {len(result)} components:")
    for ref_id, pos in result.items():
        print(f"   • {ref_id}: X={pos.get('x', 0)}, Y={pos.get('y', 0)}")
    print()
    
    # Save output state for next node
    output_state = {
        "project_dir": str(project_dir),
        "files": input_state['files'],
        "tht_components": input_state['tht_components'],
        "component_center_positions": result
    }
    
    output_file = Path(__file__).parent / "state_3_component_center_positions_and_orientations.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
