"""
Manual test for ExtractDataNode
Tests extraction of pin diameter from PDF text and images using LLM + Vision.
Requires: node_scrape_pdf_state.json (from ScrapePdfNode)
WARNING: This uses GPT-4o for vision analysis, which costs more!
"""

import sys
import json
from pathlib import Path
from pprint import pprint
import os
from dotenv import load_dotenv

# Add Demo1 directory to path so we can import backend module
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

# Load environment variables
load_dotenv()

from langchain_openai import ChatOpenAI
from backend.nodes.pin_diameter.pin_diameter_from_image_node import PinDiameterFromImageNode


def main():
    print("=" * 70)
    print("  Manual Test: PinDiameterFromImageNode")
    print("=" * 70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_2_scrape_pdf.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_scrape_pdf_node.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    final_pdf_url = input_state.get('final_pdf_url')
    pdf_text = input_state.get('pdf_text')
    
    print("📥 Input State (from state_2_scrape_pdf.json):")
    
    # Display input state but truncate long text fields
    input_display = input_state.copy()
    if input_display.get('pdf_text') and len(input_display['pdf_text']) > 500:
        input_display['pdf_text'] = input_display['pdf_text'][:500] + '... (truncated)'
    if input_display.get('pdf_images'):
        input_display['pdf_images'] = [f"<binary_image_{i}>" for i in range(len(input_display['pdf_images']))]
    
    pprint(input_display, indent=2)
    print()
    
    if not final_pdf_url or not pdf_text:
        print("❌ No valid PDF data to process!")
        print("   Make sure the previous node successfully downloaded a PDF.")
        return
    
    # Load actual image data from disk
    test_images_dir = Path(__file__).parent / "test_pdf_images"
    image_files = sorted(test_images_dir.glob("*.png")) if test_images_dir.exists() else []
    
    pdf_images = []
    if image_files:
        print(f"🖼️  Loading {len(image_files)} images from {test_images_dir.name}/...")
        for img_file in image_files:
            with open(img_file, 'rb') as f:
                pdf_images.append(f.read())
        input_state['pdf_images'] = pdf_images
        print(f"   ✅ Loaded {len(pdf_images)} images")
    else:
        print("⚠️  No images found in test_pdf_images/ directory")
        input_state['pdf_images'] = []
    print()
    
    # Initialize LLMs
    print("🤖 Initializing LLMs...")
    print("   • gpt-4o-mini for text processing")
    print("   • gpt-4o for vision analysis")
    
    llm_json = ChatOpenAI(
        model="gpt-4o-mini",
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=0
    )
    
    llm_vision = ChatOpenAI(
        model="gpt-4o",
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=0
    )
    print()
    
    # Create node and execute
    print("🔬 Extracting pin diameter...")
    print("   Step 1: Analyzing images with GPT-4o vision...")
    
    node = PinDiameterFromImageNode(llm_json, llm_vision)
    output_state = node.execute(input_state)
    
    print()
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
    
    pin_diameter = output_state.get('pin_diameter')
    hole_diameter = output_state.get('hole_diameter')
    feedback = output_state.get('feedback')
    
    print("=" * 70)
    print("📊 Summary")
    print("=" * 70)
    
    if pin_diameter:
        print(f"✅ Pin Diameter Extracted: {pin_diameter}")
    else:
        print("❌ Pin diameter not found")
    
    if hole_diameter:
        print(f"✅ Hole Diameter Extracted: {hole_diameter}")
    else:
        print("❌ Hole diameter not found")
    
    if pin_diameter or hole_diameter:
        print(f"   Method: {feedback}")
        print()
        
        # Check if it was found in images or text
        if "image" in feedback.lower():
            print("   📸 Extracted from technical drawing image")
        elif "text" in feedback.lower():
            print("   📝 Extracted from PDF text")
        elif "regex" in feedback.lower():
            print("   🔍 Found via regex pattern matching")
    else:
        if feedback:
            print(f"   Feedback: {feedback}")
        print()
    
    # Show text preview
    if pdf_text:
        print("📄 PDF Text Search Preview:")
        lines = pdf_text.split('\n')
        relevant_lines = [line for line in lines if 'diameter' in line.lower() or 'pin' in line.lower()]
        if relevant_lines:
            print("   Lines containing 'diameter' or 'pin':")
            for line in relevant_lines[:5]:  # Show first 5 matches
                print(f"   • {line.strip()}")
            if len(relevant_lines) > 5:
                print(f"   ... and {len(relevant_lines) - 5} more")
        else:
            print("   No lines containing 'diameter' or 'pin' found")
        print()
    
    # Save output state
    output_state_json = output_state.copy()
    if 'pdf_images' in output_state_json and output_state_json['pdf_images']:
        output_state_json['pdf_images'] = [f"<binary_image_{i}>" for i in range(len(output_state_json['pdf_images']))]
    
    output_file = Path(__file__).parent / "state_3_pin_diameter_final.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state_json, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")


if __name__ == "__main__":
    main()
