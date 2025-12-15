"""
Manual test for PinDiameterWorkflow
Tests the complete pin diameter extraction workflow for all THT components.
Requires: state_4_layer_thickness.json (from ExtractLayerThicknessNode)
Creates: state_5_pin_diameters.json

WARNING: This workflow uses web search and GPT-4o vision, which can be expensive!
"""

import sys
import json
from pathlib import Path
from pprint import pprint
import os
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables
load_dotenv()

from langchain_openai import ChatOpenAI
from nodes.pin_diameter.pin_diameter_workflow import PinDiameterWorkflow


def main():
    print("="*70)
    print("  Manual Test 5: PinDiameterWorkflow")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_6_component_width_and_length.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_4_extract_layer_thickness.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_4_layer_thickness.json):")
    pprint(input_state, indent=2)
    print()
    
    # Check if we have THT components
    if not input_state.get('tht_components'):
        print("❌ No THT components found in input state!")
        return
    
    print(f"🔍 Found {len(input_state['tht_components'])} THT component(s) to process")
    print()
    
    # Initialize LLMs
    print("🤖 Initializing LLMs...")
    print("   - GPT-4o-mini for general tasks (NO JSON mode)")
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
    pdf_images_dir = Path(__file__).parent / "pdf_images"
    pdf_images_dir.mkdir(exist_ok=True)
    
    # Initialize workflow
    print("🔧 Initializing PinDiameterWorkflow...")
    workflow = PinDiameterWorkflow(
        llm=llm,
        llm_vision=llm_vision,
        pdf_images_dir=str(pdf_images_dir)
    )
    print()
    
    # Process each THT component
    component_results = []
    
    for i, component in enumerate(input_state['tht_components'], 1):
        print("="*70)
        print(f"Processing Component {i}/{len(input_state['tht_components'])}")
        print("="*70)
        print(f"📦 Ref ID: {component['ref_id']}")
        print(f"   Manufacturer: {component['manufacturer_name']}")
        print(f"   Part Number: {component['manufacturer_part_number']}")
        print()
        
        try:
            # Execute workflow for this component
            print("🚀 Starting workflow...")
            result = workflow.execute(
                ref_id=component['ref_id'],
                manufacturer_name=component['manufacturer_name'],
                manufacturer_part_number=component['manufacturer_part_number']
            )
            
            print()
            print("="*70)
            print("📤 Complete Workflow State:")
            print("="*70)
            pprint(result, indent=2)
            print()
            
            # Store result with component info and full state
            component_result = {
                "ref_id": component['ref_id'],
                "manufacturer_name": component['manufacturer_name'],
                "manufacturer_part_number": component['manufacturer_part_number'],
                "search_query": result.get('search_query'),
                "search_results": result.get('search_results', []),
                "candidate_pdf_urls": result.get('candidate_pdf_urls', []),
                "candidate_page_urls": result.get('candidate_page_urls', []),
                "final_pdf_url": result.get('final_pdf_url'),
                "pin_diameter": result.get('pin_diameter'),
                "hole_diameter": result.get('hole_diameter'),
                "feedback": result.get('feedback'),
                "pdf_text_length": len(result.get('pdf_text', '')) if result.get('pdf_text') else 0,
                "pdf_images_count": len(result.get('pdf_images', []))
            }
            component_results.append(component_result)
            
            print("="*70)
            print("📊 Summary for this component:")
            print("="*70)
            print(f"   Search Query: {result.get('search_query', 'Not generated')}")
            print(f"   Search Results: {len(result.get('search_results', []))} results")
            print(f"   Candidate PDFs: {len(result.get('candidate_pdf_urls', []))}")
            print(f"   Candidate Pages: {len(result.get('candidate_page_urls', []))}")
            print(f"   Final PDF URL: {result.get('final_pdf_url', 'Not found')}")
            pdf_text = result.get('pdf_text')
            print(f"   PDF Text Length: {len(pdf_text) if pdf_text else 0} chars")
            print(f"   PDF Images: {len(result.get('pdf_images', []))} images")
            print(f"   Pin Diameter: {result.get('pin_diameter', 'Not found')}")
            print(f"   Hole Diameter: {result.get('hole_diameter', 'Not found')}")
            print(f"   Feedback: {result.get('feedback', 'None')}")
            print()
            
        except Exception as e:
            print(f"❌ Error processing component {component['ref_id']}: {e}")
            print()
            import traceback
            traceback.print_exc()
            
            # Store error result
            component_result = {
                "ref_id": component['ref_id'],
                "manufacturer_name": component['manufacturer_name'],
                "manufacturer_part_number": component['manufacturer_part_number'],
                "search_query": None,
                "search_results": [],
                "candidate_pdf_urls": [],
                "candidate_page_urls": [],
                "final_pdf_url": None,
                "pin_diameter": None,
                "hole_diameter": None,
                "feedback": f"Error: {str(e)}",
                "pdf_text_length": 0,
                "pdf_images_count": 0
            }
            component_results.append(component_result)
    
    # Final summary
    print()
    print("="*70)
    print("📊 Final Summary")
    print("="*70)
    print(f"✅ Processed {len(component_results)} component(s):")
    for result in component_results:
        print(f"   • {result['ref_id']}: Pin={result.get('pin_diameter', 'N/A')}, Hole={result.get('hole_diameter', 'N/A')}")
    print()
    
    # Save output state for next node
    output_state = {
        "project_dir": input_state['project_dir'],
        "files": input_state['files'],
        "tht_components": input_state['tht_components'],
        "holes": input_state.get('holes', []),  # Inherit holes information
        "component_center_positions": input_state['component_center_positions'],
        "component_wdith_and_length_results": input_state.get('component_wdith_and_length_results', []),
        "pin_diameter_results": component_results
    }
    
    output_file = Path(__file__).parent / "state_7_pin_diameters.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
