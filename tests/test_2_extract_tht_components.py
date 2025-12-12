"""
Manual test for ExtractTHTComponentsNode
Tests the THT component extraction from BOM file.
Requires: state_1_files.json (from IdentifyRelevantFilesNode)
Creates: state_2_tht_components.json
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
from nodes.extract_tht_components_node import ExtractTHTComponentsNode


def main():
    print("="*70)
    print("  Manual Test 2: ExtractTHTComponentsNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_1_files.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_1_identify_relevant_files.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_1_files.json):")
    pprint(input_state, indent=2)
    print()
    
    project_dir = Path(input_state['project_dir'])
    bom_file = input_state['files']['bom']
    
    if not bom_file:
        print("❌ No BOM file identified!")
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
    print(f"📦 Extracting THT components from BOM: {bom_file}")
    node = ExtractTHTComponentsNode(project_dir=project_dir, llm_json=llm_json)
    result = node(bom_file=bom_file)
    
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
    print(f"✅ Extracted {len(result)} THT components:")
    for comp in result:
        print(f"   • {comp['ref_id']}: {comp['manufacturer_name']} {comp['manufacturer_part_number']}")
    print()
    
    # Save output state for next node
    output_state = {
        "project_dir": str(project_dir),
        "files": input_state['files'],
        "tht_components": result
    }
    
    output_file = Path(__file__).parent / "state_2_tht_components.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
