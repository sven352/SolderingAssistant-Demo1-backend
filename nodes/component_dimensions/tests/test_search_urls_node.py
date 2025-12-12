"""
Manual test for SearchUrlsNode
Tests the URL search functionality for component information.
Creates: node_search_urls_state.json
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
from nodes.component_dimensions.search_urls_node import SearchUrlsNode


def main():
    print("="*70)
    print("  Manual Test: SearchUrlsNode")
    print("="*70)
    print()
    
    # Input state
    input_state = {
        "manufacturer": "Omron Electronics",
        "part_number": "XG8T-0831",
        "search_query": "",
        "candidate_urls": [],
        "attributes": {},
        "dimensions": {}
    }
    
    print("📥 Input State:")
    pprint(input_state, indent=2)
    print()
    
    # Initialize LLM with web search capability
    print("🤖 Initializing LLM (gpt-4o-mini with web search)...")
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=0
    )
    print()
    
    # Create node and execute
    print("🔍 Searching for component URLs...")
    node = SearchUrlsNode(llm)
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
    if output_state.get("candidate_urls"):
        print(f"✅ Found {len(output_state['candidate_urls'])} URLs:")
        for idx, url in enumerate(output_state['candidate_urls'], 1):
            print(f"   {idx}. {url}")
    else:
        print("❌ No URLs found")
    print()
    
    # Save output state for next node
    output_file = Path(__file__).parent / "node_search_urls_state.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
