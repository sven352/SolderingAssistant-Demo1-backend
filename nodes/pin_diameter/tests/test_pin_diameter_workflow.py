"""
Manual test for PinDiameterWorkflow
Tests the complete pin diameter extraction workflow.
Creates: workflow_result_state.json

WARNING: This workflow uses web search and GPT-4o vision, which can be expensive!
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
from nodes.pin_diameter.pin_diameter_workflow import PinDiameterWorkflow


def main():
    print("="*70)
    print("  Manual Test: PinDiameterWorkflow")
    print("="*70)
    print()
    
    # Input component data
    component_data = {
        "ref_id": "J1",
        "manufacturer_name": "Omron Electronics",
        "manufacturer_part_number": "XG8T-0831"
    }
    
    print("📥 Input Component:")
    pprint(component_data, indent=2)
    print()
    
    # Initialize LLMs
    print("🤖 Initializing LLMs...")
    print("   - GPT-4o-mini for general tasks")
    print("   - GPT-4o for vision analysis")
    llm = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0
    )
    llm_vision = ChatOpenAI(
        model_name="gpt-4o",
        temperature=0
    )
    print()
    
    # Create PDF images directory
    pdf_images_dir = Path(__file__).parent / "test_pdf_images"
    pdf_images_dir.mkdir(exist_ok=True)
    
    # Initialize workflow
    print("🔧 Initializing PinDiameterWorkflow...")
    workflow = PinDiameterWorkflow(
        llm=llm,
        llm_vision=llm_vision,
        pdf_images_dir=str(pdf_images_dir)
    )
    print()
    
    try:
        # Execute workflow
        print("🚀 Starting simplified workflow...")
        print("   This will execute 3 nodes in sequence:")
        print("   1. WebSearchNode - Find PDF datasheets")
        print("   2. ScrapePdfNode - Download and extract PDF content")
        print("   3. PinDiameterFromImageNode - Extract pin diameter from images")
        print("   (Automatic retry if needed)")
        print()
        print()
        
        result = workflow.execute(
            ref_id=component_data['ref_id'],
            manufacturer_name=component_data['manufacturer_name'],
            manufacturer_part_number=component_data['manufacturer_part_number']
        )
        
        print()
        print("="*70)
        print("📤 Complete Workflow Result:")
        print("="*70)
        
        # Display result with PDF text truncated
        result_display = result.copy()
        if result_display.get('pdf_text') and len(result_display['pdf_text']) > 500:
            result_display['pdf_text'] = result_display['pdf_text'][:500] + "... (truncated)"
        if result_display.get('pdf_images'):
            result_display['pdf_images'] = [f"<binary_image_{i}>" for i in range(len(result_display['pdf_images']))]
        
        pprint(result_display, indent=2)
        print()
        
        # Summary
        print("="*70)
        print("📊 Workflow Summary:")
        print("="*70)
        print(f"   Component: {component_data['ref_id']}")
        print(f"   Manufacturer: {component_data['manufacturer_name']}")
        print(f"   Part Number: {component_data['manufacturer_part_number']}")
        print()
        print(f"   Search Query: {result.get('search_query', 'Not generated')}")
        print(f"   Search Results: {len(result.get('search_results', []))} results")
        print(f"   Candidate PDFs: {len(result.get('candidate_pdf_urls', []))} URLs")
        print(f"   Candidate Pages: {len(result.get('candidate_page_urls', []))} URLs")
        print(f"   Final PDF URL: {result.get('final_pdf_url', 'Not found')}")
        print()
        pdf_text = result.get('pdf_text')
        print(f"   PDF Text Length: {len(pdf_text) if pdf_text else 0} chars")
        print(f"   PDF Images: {len(result.get('pdf_images', []))} images")
        print()
        print(f"   ✨ Pin Diameter: {result.get('pin_diameter', 'Not found')}")
        print(f"   ✨ Hole Diameter: {result.get('hole_diameter', 'Not found')}")
        print(f"   Feedback: {result.get('feedback', 'None')}")
        print()
        
        # Save output state
        output_state = {
            "component": component_data,
            "workflow_result": {
                "ref_id": result.get('ref_id'),
                "manufacturer_name": result.get('manufacturer_name'),
                "manufacturer_part_number": result.get('manufacturer_part_number'),
                "search_query": result.get('search_query'),
                "search_results": result.get('search_results', []),
                "candidate_pdf_urls": result.get('candidate_pdf_urls', []),
                "candidate_page_urls": result.get('candidate_page_urls', []),
                "final_pdf_url": result.get('final_pdf_url'),
                "pin_diameter": result.get('pin_diameter'),
                "hole_diameter": result.get('hole_diameter'),
                "feedback": result.get('feedback'),
                "pdf_text_length": len(result.get('pdf_text', '')),
                "pdf_images_count": len(result.get('pdf_images', []))
            }
        }
        
        output_file = Path(__file__).parent / "workflow_result_state.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output_state, f, indent=2, ensure_ascii=False)
        
        print(f"💾 Saved workflow result to: {output_file.name}")
        print()
        
        # Success or failure indicator
        if result.get('pin_diameter') or result.get('hole_diameter'):
            print("✅ SUCCESS: Found pin/hole diameter information!")
        else:
            print("⚠️  WARNING: No pin/hole diameter found. Check feedback for details.")
        print()
        
    except Exception as e:
        print(f"❌ Error executing workflow: {e}")
        print()
        import traceback
        traceback.print_exc()
        
        # Save error state
        output_state = {
            "component": component_data,
            "error": str(e),
            "workflow_result": None
        }
        
        output_file = Path(__file__).parent / "workflow_result_state.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output_state, f, indent=2, ensure_ascii=False)
        
        print(f"💾 Saved error state to: {output_file.name}")
        print()


if __name__ == "__main__":
    main()
