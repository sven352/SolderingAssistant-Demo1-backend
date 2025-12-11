"""
Manual test for AnalyzeLinksNode
Tests categorization of search results into PDF and page URLs.
Requires: node_web_search_state.json (from WebSearchNode)
"""

import sys
import json
from pathlib import Path
from pprint import pprint

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from nodes.pin_diameter.analyze_links_node import AnalyzeLinksNode


def main():
    print("=" * 70)
    print("  Manual Test: AnalyzeLinksNode")
    print("=" * 70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "node_web_search_state.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_web_search_node.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from node_web_search_state.json):")
    pprint(input_state, indent=2)
    print()
    
    # Create node and execute
    print("🔗 Analyzing links...")
    node = AnalyzeLinksNode()
    output_state = node.execute(input_state)
    
    print("=" * 70)
    print("📤 Output State:")
    print("=" * 70)
    pprint(output_state, indent=2)
    print()
    
    pdf_urls = output_state.get('candidate_pdf_urls', [])
    page_urls = output_state.get('candidate_page_urls', [])
    
    print("=" * 70)
    print(f"📊 Summary: Categorization Complete")
    print("=" * 70)
    print(f"📄 PDF URLs: {len(pdf_urls)}")
    print(f"🌐 Page URLs: {len(page_urls)}")
    print()
    
    if pdf_urls:
        print("📄 Candidate PDF URLs:")
        for i, url in enumerate(pdf_urls, 1):
            print(f"   {i}. {url}")
        print()
    
    if page_urls:
        print("🌐 Candidate Page URLs:")
        for i, url in enumerate(page_urls, 1):
            print(f"   {i}. {url}")
        print()
    
    if not pdf_urls and not page_urls:
        print("⚠️  No PDF or page URLs found")
        if output_state.get('feedback'):
            print(f"   Feedback: {output_state['feedback']}")
        print()
    
    # Show trusted domains detected
    print("🔒 Trusted Domains Detected:")
    trusted = []
    for url in page_urls:
        if 'digikey.com' in url.lower():
            trusted.append('DigiKey')
        elif 'mouser.com' in url.lower():
            trusted.append('Mouser')
        elif 'omron.com' in url.lower():
            trusted.append('Omron')
    
    if trusted:
        print(f"   {', '.join(set(trusted))}")
    else:
        print("   None")
    print()
    
    # Save output state for next node
    output_file = Path(__file__).parent / "node_analyze_links_state.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")


if __name__ == "__main__":
    main()
