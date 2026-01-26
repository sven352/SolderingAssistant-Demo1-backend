"""
Manual test for WebSearchNode (New Implementation)
Tests web search functionality for finding datasheets.
Requires: node_generate_query_state.json (from GenerateQueryNode)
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
from nodes.pin_diameter.web_search_node_new import WebSearchNode


def main():
    print("=" * 70)
    print("  Manual Test: WebSearchNode (New Implementation)")
    print("=" * 70)
    print()
    
    # Create initial state matching the workflow
    input_state = {
        "ref_id": "J1",
        "manufacturer_name": "Omron Electronics",
        "manufacturer_part_number": "XG8T-0831",
        "retry_count": 0,
        "max_retries": 2,
        "search_query": "",
        "search_results": [],
        "candidate_pdf_urls": [],
        "candidate_page_urls": [],
        "final_pdf_url": None,
        "feedback": "",
        "pin_diameter": None,
        "hole_diameter": None,
        "pdf_text": None,
        "pdf_images": []
    }
    
    print("📥 Input State:")
    pprint(input_state, indent=2)
    print()
    
    # Initialize LLM
    print("🤖 Initializing LLM with web search capability...")
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=0
    )
    print()
    
    # Create node and execute
    print("🌐 Performing web search...")
    print("   (This may take a few seconds)")
    node = WebSearchNode(llm)
    output_state = node.execute(input_state)
    
    print("=" * 70)
    print("📤 Output State:")
    print("=" * 70)
    pprint(output_state, indent=2)
    print()
    
    # Show search results summary
    results = output_state.get('search_results', [])
    print("=" * 70)
    print(f"📊 Summary: Found {len(results)} search results")
    print("=" * 70)
    
    if results:
        print()
        for i, result in enumerate(results, 1):
            print(f"Result {i}:")
            print(f"  Title: {result.get('title', 'N/A')}")
            print(f"  URL:   {result.get('url', 'N/A')}")
            print(f"  Snippet: {result.get('snippet', 'N/A')[:100]}...")
            print()
    else:
        print("\n⚠️  No search results found")
        if output_state.get('feedback'):
            print(f"   Feedback: {output_state['feedback']}")
    
    # Show PDF URLs summary
    pdf_urls = output_state.get('candidate_pdf_urls', [])
    page_urls = output_state.get('candidate_page_urls', [])
    
    print("=" * 70)
    print(f"📋 PDF URLs Found: {len(pdf_urls)}")
    print("=" * 70)
    
    if pdf_urls:
        for i, url in enumerate(pdf_urls, 1):
            print(f"  {i}. {url}")
    else:
        print("  No PDF URLs found")
    
    print()
    print("=" * 70)
    print(f"🔗 Page URLs Found: {len(page_urls)}")
    print("=" * 70)
    
    if page_urls:
        for i, url in enumerate(page_urls, 1):
            print(f"  {i}. {url}")
    else:
        print("  No page URLs found")
    
    print()
    
    # Save output state for next node
    output_file = Path(__file__).parent / "state_1_web_search_new.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")


if __name__ == "__main__":
    main()