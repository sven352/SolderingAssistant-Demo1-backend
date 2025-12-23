"""
Manual test for DimensionWorkflow
Tests the complete component dimension extraction workflow for all THT components.
Requires: state_5_pin_diameters.json (from PinDiameterWorkflow)
Creates: state_6_dimensions.json

This workflow extracts width and length dimensions for THT components.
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
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

from langchain_openai import ChatOpenAI
from nodes.component_dimensions.dimension_workflow import DimensionWorkflow


def main():
    print("="*70)
    print("  Manual Test 6: DimensionWorkflow")
    print("="*70)
    print()
    
    # Load input state from previous node
    input_file = Path(__file__).parent / "state_5_layer_thickness.json"
    if not input_file.exists():
        print(f"❌ Error: {input_file.name} not found!")
        print("   Run test_5_pin_diameter_workflow.py first to generate the state file.")
        return
    
    with open(input_file, 'r', encoding='utf-8') as f:
        input_state = json.load(f)
    
    print("📥 Input State (from state_5_pin_diameters.json):")
    print(f"   Project: {input_state.get('project_dir', 'N/A')}")
    print(f"   THT Components: {len(input_state.get('tht_components', []))}")
    print(f"   Holes: {len(input_state.get('holes', []))}")
    print(f"   Pin Diameter Results: {len(input_state.get('pin_diameter_results', []))}")
    print()
    
    # Check if we have THT components
    if not input_state.get('tht_components'):
        print("❌ No THT components found in input state!")
        return
    
    print(f"🔍 Found {len(input_state['tht_components'])} THT component(s) to process")
    print()
    
    # Initialize LLM
    print("🤖 Initializing LLM...")
    print("   - GPT-4o for dimension extraction")
    llm = ChatOpenAI(
        model_name="gpt-4o",
        temperature=0
    )
    print()
    
    # Initialize workflow
    print("🔧 Initializing DimensionWorkflow...")
    workflow = DimensionWorkflow(llm=llm)
    print()
    
    # Process each THT component
    dimension_results = []
    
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
            print("🚀 Starting dimension extraction workflow...")
            result = workflow.execute(
                manufacturer=component['manufacturer_name'],
                part_number=component['manufacturer_part_number']
            )
            
            print()
            print("="*70)
            print("📤 Dimension Extraction Result:")
            print("="*70)
            pprint(result, indent=2)
            print()
            
        except Exception as e:
            print(f"❌ Error processing component {component['ref_id']}: {e}")
            print()
            import traceback
            traceback.print_exc()

    
    # Final summary
    print()
    print("="*70)
    print("📊 Final Summary")
    print("="*70)
    print(f"✅ Processed {len(dimension_results)} component(s):")
    for result in dimension_results:
        print(f"   • {result['ref_id']}: {result.get('width', 'N/A')} × {result.get('length', 'N/A')}")
    print()
    
    # Save output state for next node
    output_state = {
        "project_dir": input_state['project_dir'],
        "files": input_state['files'],
        "tht_components": input_state['tht_components'],
        "component_center_positions": input_state['component_center_positions'],
        "holes": input_state.get('holes', []),  # Inherit holes information
        "component_width_and_length_results": result,
        # "pin_diameter_results": input_state.get('pin_diameter_results', []),  # Inherit pin diameter results
    }
    
    output_file = Path(__file__).parent / "state_6_component_width_and_length.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()