"""
Manual test for InferDimensionsNode
Tests the dimension inference from component attributes.
Requires: node_scrape_attributes_state.json (from ScrapeAttributesNode)
Creates: node_infer_dimensions_state.json
"""

import sys
import json
from pathlib import Path
from pprint import pprint
import os
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

# Load environment variables
load_dotenv()

from langchain_openai import ChatOpenAI
from nodes.component_dimensions.infer_dimensions_node import InferDimensionsNode


def main():
    print("="*70)
    print("  Manual Test: InferDimensionsNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "node_scrape_attributes_state.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_scrape_attributes_node.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from node_scrape_attributes_state.json):")
    pprint(input_state, indent=2)
    print()
    
    if not input_state.get("attributes"):
        print("❌ No attributes available to infer dimensions!")
        print("   Make sure the previous node extracted valid attributes.")
        return
    
    # Initialize LLM
    print("🤖 Initializing LLM (gpt-4o-mini)...")
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=0
    )
    print()
    
    # Create node and execute
    print("📐 Inferring component dimensions...")
    node = InferDimensionsNode(llm)
    output_state = node.execute(input_state)
    
    print()
    print("="*70)
    print("📤 Output State:")
    print("="*70)
    pprint(output_state, indent=2)
    print()
    
    # Summary
    print("="*70)
    print("📊 Summary")
    print("="*70)
    dimensions = output_state.get("dimensions", {})
    if dimensions:
        width = dimensions.get("width", "N/A")
        length = dimensions.get("length", "N/A")
        width_explanation = dimensions.get("width_explanation", "")
        length_explanation = dimensions.get("length_explanation", "")
        
        print(f"📏 Width:  {width}")
        if width_explanation:
            print(f"   └─ {width_explanation}")
        print()
        print(f"📏 Length: {length}")
        if length_explanation:
            print(f"   └─ {length_explanation}")
        print()
        
        if width != "N/A" and length != "N/A":
            print("✅ Successfully inferred dimensions")
        else:
            print("⚠️  Could not infer complete dimensions")
    else:
        print("❌ No dimensions data")
    print()
    
    # Save output state
    output_file = Path(__file__).parent / "node_infer_dimensions_state.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
