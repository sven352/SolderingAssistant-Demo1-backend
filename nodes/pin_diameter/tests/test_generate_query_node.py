"""
Manual test for GenerateQueryNode
Tests the generation of optimized search queries for datasheets.
Requires: node_start_state.json (from StartNode)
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
from nodes.pin_diameter.generate_query_node import GenerateQueryNode


def main():
    print("=" * 70)
    print("  Manual Test: GenerateQueryNode")
    print("=" * 70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "node_start_state.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_start_node.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from node_start_state.json):")
    pprint(input_state, indent=2)
    print()
    
    # Initialize LLM
    print("🤖 Initializing LLM (gpt-4o-mini)...")
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=0
    )
    print()
    
    # Create node and execute
    print("🔄 Generating optimized search query...")
    node = GenerateQueryNode(llm)
    output_state = node.execute(input_state)
    
    print("=" * 70)
    print("📤 Output State:")
    print("=" * 70)
    pprint(output_state, indent=2)
    print()
    
    # Save output state for next node
    output_file = Path(__file__).parent / "node_generate_query_state.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()
    
    # Show comparison
    print("📊 Query Comparison:")
    print(f"   Before: {input_state.get('search_query')}")
    print(f"   After:  {output_state.get('search_query')}")
    print()
    
    if output_state.get('feedback'):
        print(f"⚠️  Feedback: {output_state['feedback']}")


if __name__ == "__main__":
    main()
