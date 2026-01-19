"""
Manual test for ScrapeAttributesNode
Tests the attribute extraction from product pages.
Requires: node_search_urls_state.json (from SearchUrlsNode)
Creates: node_scrape_attributes_state.json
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
from nodes.component_dimensions.scrape_attributes_node import ScrapeAttributesNode
import logging

def main():
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    print("="*70)
    print("  Manual Test: ScrapeAttributesNode")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "node_search_urls_state.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_search_urls_node.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from node_search_urls_state.json):")
    pprint(input_state, indent=2)
    print()
    
    if not input_state.get("candidate_urls"):
        print("❌ No URLs available to scrape!")
        print("   Make sure the previous node found valid URLs.")
        return
    
    # Initialize LLM
    
    print("🤖 Initializing LLM (gpt-4o with web search)...")
    llm = ChatOpenAI(
        model="gpt-4o",
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=0
    )
    print()
    
    # Create node and execute
    print(f"📄 Scraping attributes from: {input_state['candidate_urls'][0]}")
    node = ScrapeAttributesNode(llm)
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
    if output_state.get("attributes"):
        print(f"✅ Extracted {len(output_state['attributes'])} attributes:")
        for key, value in output_state['attributes'].items():
            print(f"   • {key}: {value}")
    else:
        print("❌ No attributes extracted")
    print()
    
    # Save output state for next node
    output_file = Path(__file__).parent / "node_scrape_attributes_state.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
