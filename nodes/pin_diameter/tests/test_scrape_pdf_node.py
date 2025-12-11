"""
Manual test for ScrapePdfNode
Tests downloading, validation, and extraction from PDF datasheets.
Requires: node_scrape_page_state.json (from ScrapePageNode)
WARNING: This will download actual PDF files!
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
from nodes.pin_diameter.scrape_pdf_node import ScrapePdfNode


def main():
    print("=" * 70)
    print("  Manual Test: ScrapePdfNode")
    print("=" * 70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "node_scrape_page_state.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_scrape_page_node.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    pdf_urls = input_state.get('candidate_pdf_urls', [])
    
    print("📥 Input State (from node_scrape_page_state.json):")
    pprint(input_state, indent=2)
    print()
    
    if not pdf_urls:
        print("❌ No PDF URLs to process!")
        print("   Make sure the previous nodes found some PDFs.")
        return
    
    print("📄 PDFs to Process:")
    for i, url in enumerate(pdf_urls, 1):
        print(f"   {i}. {url}")
    print()
    
    # Initialize LLM
    print("🤖 Initializing LLM for PDF validation...")
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=0
    )
    
    # Create temporary directory for images
    test_images_dir = Path(__file__).parent / "test_pdf_images"
    test_images_dir.mkdir(exist_ok=True)
    print(f"📁 Image extraction directory: {test_images_dir}")
    print()
    
    # Create node and execute
    print("📥 Downloading and processing PDFs...")
    print("   ⚠️  This may take a while depending on PDF size")
    print()
    
    node = ScrapePdfNode(llm, str(test_images_dir))
    output_state = node.execute(input_state)
    
    print("=" * 70)
    print("📤 Output State:")
    print("=" * 70)
    
    # Display output state but truncate long text fields
    output_display = output_state.copy()
    if output_display.get('pdf_text') and len(output_display['pdf_text']) > 500:
        output_display['pdf_text'] = output_display['pdf_text'][:500] + '... (truncated)'
    if output_display.get('pdf_images'):
        output_display['pdf_images'] = [f"<binary_image_{i}>" for i in range(len(output_display['pdf_images']))]
    
    pprint(output_display, indent=2)
    print()
    
    final_pdf_url = output_state.get('final_pdf_url')
    pdf_text = output_state.get('pdf_text')
    pdf_images = output_state.get('pdf_images', [])
    
    print("=" * 70)
    print("📊 Summary")
    print("=" * 70)
    
    if final_pdf_url:
        print("✅ Valid datasheet found!")
        print(f"   URL: {final_pdf_url}")
        print(f"   Text length: {len(pdf_text) if pdf_text else 0} characters")
        print(f"   Images extracted: {len(pdf_images)}")
        print()
        
        if pdf_text:
            print("📝 PDF Text Preview (first 500 chars):")
            preview = pdf_text[:500].replace('\n', ' ')
            print(f"   {preview}...")
            print()
        
        if pdf_images:
            print(f"🖼️  Extracted Images: {len(pdf_images)} images saved to {test_images_dir.name}/")
            print()
    else:
        print("❌ No valid datasheet found")
        if output_state.get('feedback'):
            print(f"   Feedback: {output_state['feedback']}")
        print()
    
    # Save output state for next node
    # Note: We don't save pdf_images (binary data) to JSON, just the count
    output_state_json = output_state.copy()
    if 'pdf_images' in output_state_json and output_state_json['pdf_images']:
        # Replace binary data with count
        output_state_json['pdf_images'] = [f"<binary_image_{i}>" for i in range(len(output_state_json['pdf_images']))]
    
    output_file = Path(__file__).parent / "node_scrape_pdf_state.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state_json, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print(f"   Note: Binary image data not saved to JSON (use test_pdf_images/ instead)")


if __name__ == "__main__":
    main()
