"""
Manual test for PinDiameterWorkflow
Tests the complete pin diameter extraction workflow for all THT components.
Requires: state_6_component_width_and_length.json (from DimensionWorkflow)
Creates: state_7_pin_diameters.json

This workflow extracts pin diameter and hole diameter for THT components.
"""

import sys
import json
from pathlib import Path
from pprint import pprint
import os
import logging
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables
load_dotenv()

# Enable debug logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

from langchain_openai import ChatOpenAI
from nodes.pin_diameter.pin_diameter_workflow import PinDiameterWorkflow


def main():
    print("="*70)
    print("  Manual Test 7: PinDiameterWorkflow")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_6_component_width_and_length.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_6_dimensions_workflow.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_6_component_width_and_length.json):")
    print(f"   Project: {input_state.get('project_dir', 'N/A')}")
    print(f"   THT Components: {len(input_state.get('tht_components', []))}")
    print(f"   Holes: {len(input_state.get('holes', []))}")
    print(f"   Dimension Results: {'Yes' if input_state.get('component_width_and_length_results') else 'No'}")
    print()
    
    # Check if we have THT components
    if not input_state.get('tht_components'):
        print("❌ No THT components found in input state!")
        return
    
    print(f"🔍 Found {len(input_state['tht_components'])} THT component(s) to process")
    print()
    
    # Initialize LLMs
    print("🤖 Initializing LLMs...")
    print("   - GPT-4o-mini for general tasks")
    print("   - GPT-4o for vision analysis")
    
    llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0
    )
    
    llm_vision = ChatOpenAI(
        model="gpt-4o",
        temperature=0
    )
    print()
    
    # Initialize workflow with PDF images directory
    pdf_images_dir = Path(__file__).parent / "pdf_images"
    pdf_images_dir.mkdir(exist_ok=True)
    
    print("🔧 Initializing PinDiameterWorkflow...")
    print(f"   PDF Images Directory: {pdf_images_dir}")
    workflow = PinDiameterWorkflow(
        llm=llm,
        llm_vision=llm_vision,
        pdf_images_dir=str(pdf_images_dir)
    )
    print()
    
    # Process each THT component
    pin_diameter_results = []
    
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
            print("🚀 Starting pin diameter extraction workflow...")
            result = workflow.execute(
                ref_id=component['ref_id'],
                manufacturer_name=component['manufacturer_name'],
                manufacturer_part_number=component['manufacturer_part_number']
            )
            
            # Store result
            pin_diameter_results.append({
                "ref_id": result['ref_id'],
                "manufacturer_name": result['manufacturer_name'],
                "manufacturer_part_number": result['manufacturer_part_number'],
                "pin_diameter": result.get('pin_diameter'),
                "hole_diameter": result.get('hole_diameter'),
                "final_pdf_url": result.get('final_pdf_url'),
                "feedback": result.get('feedback', '')
            })
            
            print()
            print("="*70)
            print("📤 Pin Diameter Extraction Result:")
            print("="*70)
            print(f"   Pin Diameter: {result.get('pin_diameter', 'N/A')}")
            print(f"   Hole Diameter: {result.get('hole_diameter', 'N/A')}")
            print(f"   PDF URL: {result.get('final_pdf_url', 'N/A')}")
            if result.get('feedback'):
                print(f"   Feedback: {result['feedback']}")
            print()
            
        except Exception as e:
            print(f"❌ Error processing component {component['ref_id']}: {e}")
            print()
            import traceback
            traceback.print_exc()
            
            # Store error result
            pin_diameter_results.append({
                "ref_id": component['ref_id'],
                "manufacturer_name": component['manufacturer_name'],
                "manufacturer_part_number": component['manufacturer_part_number'],
                "pin_diameter": None,
                "hole_diameter": None,
                "final_pdf_url": None,
                "feedback": f"Error: {str(e)}"
            })
    
    # Final summary
    print()
    print("="*70)
    print("📊 Final Summary")
    print("="*70)
    print(f"✅ Processed {len(pin_diameter_results)} component(s):")
    for result in pin_diameter_results:
        pin = result.get('pin_diameter', 'N/A')
        hole = result.get('hole_diameter', 'N/A')
        print(f"   • {result['ref_id']}: Pin={pin}, Hole={hole}")
    print()
    
    # Save output state for next node
    output_state = input_state.copy()
    output_state["pin_diameter_results"] = pin_diameter_results
    
    output_file = Path(__file__).parent / "state_7_pin_diameters.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
