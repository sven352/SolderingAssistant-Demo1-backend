"""
Manual test runner for individual nodes
Use this to test nodes manually without pytest
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import logging
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from openai import OpenAI

from models import THTComponent, Hole
from nodes import (
    IdentifyRelevantFilesNode,
    ExtractTHTComponentsNode,
    ExtractComponentPositionsNode,
    ExtractLayerThicknessNode,
    ExtractHoleDiametersNode,
    ExtractHolePositionsNode,
    MatchPinsToHolesNode,
    CalculateSolderVolumeNode,
)

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def test_identify_files_node():
    """Test IdentifyRelevantFilesNode"""
    print("\n" + "="*80)
    print("Testing IdentifyRelevantFilesNode")
    print("="*80)
    
    project_dir = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
    
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    
    node = IdentifyRelevantFilesNode(project_dir=project_dir, llm_json=llm_json)
    
    # Call with automatic logging
    files = node()
    
    print("\nResult:")
    for key, value in files.items():
        print(f"  {key}: {value}")
    
    return files


def test_extract_tht_components_node(bom_file: str):
    """Test ExtractTHTComponentsNode"""
    print("\n" + "="*80)
    print("Testing ExtractTHTComponentsNode")
    print("="*80)
    
    project_dir = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
    
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    
    node = ExtractTHTComponentsNode(project_dir=project_dir, llm_json=llm_json)
    
    # Call with automatic logging
    components = node(bom_file=bom_file)
    
    print(f"\nExtracted {len(components)} THT components")
    for comp in components[:3]:  # Show first 3
        print(f"  - {comp}")
    
    return components


def test_match_pins_node():
    """Test MatchPinsToHolesNode"""
    print("\n" + "="*80)
    print("Testing MatchPinsToHolesNode")
    print("="*80)
    
    # Create sample data
    components = [
        THTComponent(
            ref_id='J1',
            center_x=10.0,
            center_y=20.0,
            width=5.0,
            length=10.0,
            pins=[{'diameter': 0.5}]
        ),
        THTComponent(
            ref_id='J2',
            center_x=30.0,
            center_y=40.0,
            width=8.0,
            length=12.0,
            pins=[{'diameter': 0.6}]
        )
    ]
    
    holes = [
        Hole(x=11.0, y=21.0, diameter=0.7, layer_thickness=1.6),
        Hole(x=10.5, y=22.0, diameter=0.7, layer_thickness=1.6),
        Hole(x=31.0, y=41.0, diameter=0.8, layer_thickness=1.6),
        Hole(x=100.0, y=100.0, diameter=0.7, layer_thickness=1.6),  # Outside all components
    ]
    
    node = MatchPinsToHolesNode(default_pin_factor=0.7)
    
    # Call with automatic logging
    matches = node(tht_components=components, holes=holes)
    
    print(f"\nFound {len(matches)} pin-hole matches")
    for match in matches:
        print(f"  - Component {match['component_id']} at ({match['hole_x']}, {match['hole_y']})")
    
    return matches


def test_calculate_volume_node():
    """Test CalculateSolderVolumeNode"""
    print("\n" + "="*80)
    print("Testing CalculateSolderVolumeNode")
    print("="*80)
    
    # Sample match data
    matches = [
        {
            'component_id': 'J1',
            'hole_x': 10.5,
            'hole_y': 20.3,
            'hole_diameter': 1.0,
            'hole_depth': 1.6,
            'pin_diameter': 0.7
        },
        {
            'component_id': 'J1',
            'hole_x': 10.5,
            'hole_y': 22.3,
            'hole_diameter': 1.0,
            'hole_depth': 1.6,
            'pin_diameter': 0.7
        },
        {
            'component_id': 'J2',
            'hole_x': 30.1,
            'hole_y': 40.5,
            'hole_diameter': 1.2,
            'hole_depth': 1.6,
            'pin_diameter': 0.8
        }
    ]
    
    node = CalculateSolderVolumeNode()
    
    # Call with automatic logging
    results = node(matches=matches)
    
    print(f"\nCalculated volumes for {len(results)} pins")
    for result in results:
        print(f"  - {result['component_id']} at ({result['hole_x']}, {result['hole_y']}): "
              f"{result['solder_volume_mm3']:.4f} mm³")
    
    return results


def test_all_simple_nodes():
    """Test nodes that don't require API keys"""
    print("\n" + "="*80)
    print("TESTING SIMPLE NODES (No API required)")
    print("="*80)
    
    try:
        test_match_pins_node()
        test_calculate_volume_node()
        print("\n✅ All simple node tests passed!")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()


def test_all_llm_nodes():
    """Test nodes that require LLM/API"""
    print("\n" + "="*80)
    print("TESTING LLM NODES (API key required)")
    print("="*80)
    
    try:
        files = test_identify_files_node()
        test_extract_tht_components_node(files['bom'])
        print("\n✅ All LLM node tests passed!")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()


def main():
    """Main test runner"""
    print("\n" + "="*80)
    print("THT SOLDER CALCULATOR - MANUAL NODE TESTING")
    print("="*80)
    
    print("\nAvailable tests:")
    print("  1. Test simple nodes (no API key needed)")
    print("  2. Test LLM nodes (requires OpenAI API key)")
    print("  3. Test specific node")
    print("  4. Exit")
    
    choice = input("\nEnter choice (1-4): ").strip()
    
    if choice == "1":
        test_all_simple_nodes()
    elif choice == "2":
        test_all_llm_nodes()
    elif choice == "3":
        print("\nAvailable nodes:")
        print("  a. IdentifyRelevantFilesNode")
        print("  b. ExtractTHTComponentsNode")
        print("  c. MatchPinsToHolesNode")
        print("  d. CalculateSolderVolumeNode")
        
        node_choice = input("\nEnter choice (a-d): ").strip().lower()
        
        if node_choice == "a":
            test_identify_files_node()
        elif node_choice == "b":
            bom_file = input("Enter BOM filename: ").strip()
            test_extract_tht_components_node(bom_file)
        elif node_choice == "c":
            test_match_pins_node()
        elif node_choice == "d":
            test_calculate_volume_node()
    elif choice == "4":
        print("Exiting...")
        return
    else:
        print("Invalid choice!")


if __name__ == "__main__":
    main()
