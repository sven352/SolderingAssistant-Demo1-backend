"""
Manual test for ScrapePageNode
Tests extraction of PDF links from product pages.
Requires: node_analyze_links_state.json (from AnalyzeLinksNode)
"""

import sys
import json
import os
from pathlib import Path
from pprint import pprint

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from nodes.pin_diameter.scrape_page_node import ScrapePageNode
from langchain_openai import ChatOpenAI


def main():
    print("=" * 70)
    print("  Manual Test: ScrapePageNode (with LLM)")
    print("=" * 70)
    print()
    
    # Initialize LLM
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("⚠️  Warning: OPENAI_API_KEY not found, running without LLM analysis")
        llm = None
    else:
        llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
        print("✓ LLM initialized for intelligent page analysis")
        print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "node_analyze_links_state.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_analyze_links_node.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    page_urls = input_state.get('candidate_page_urls', [])
    initial_pdf_count = len(input_state.get('candidate_pdf_urls', []))
    
    print("📥 Input State (from node_analyze_links_state.json):")
    pprint(input_state, indent=2)
    print()
    
    if page_urls:
        print("🌐 Pages to Scrape:")
        for i, url in enumerate(page_urls, 1):
            print(f"   {i}. {url}")
        print()
    else:
        print("ℹ️  No pages to scrape (skipping to PDF processing)")
        print()
    
    # Create node and execute
    if page_urls:
        print("🕷️  Scraping pages for PDF links...")
        if llm:
            print("   Using LLM-powered intelligent analysis...")
        print("   (This may take a few seconds per page)")
        print()
        node = ScrapePageNode(llm=llm)
        output_state = node.execute(input_state)
    else:
        output_state = input_state
    
    print("=" * 70)
    print("📤 Output State:")
    print("=" * 70)
    pprint(output_state, indent=2)
    print()
    
    final_pdf_urls = output_state.get('candidate_pdf_urls', [])
    new_pdfs = len(final_pdf_urls) - initial_pdf_count
    
    print("=" * 70)
    print(f"📊 Summary: Scraping Complete")
    print("=" * 70)
    print(f"📄 Total PDF URLs: {len(final_pdf_urls)}")
    print(f"➕ New PDFs found: {new_pdfs}")
    print()
    
    if new_pdfs > 0:
        print("🆕 Newly Found PDFs:")
        for i, url in enumerate(final_pdf_urls[initial_pdf_count:], 1):
            print(f"   {i}. {url}")
        print()
    
    if output_state.get('feedback'):
        print(f"ℹ️  Feedback: {output_state['feedback']}")
        print()
    
    # Save output state for next node
    output_file = Path(__file__).parent / "node_scrape_page_state.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")


if __name__ == "__main__":
    main()
