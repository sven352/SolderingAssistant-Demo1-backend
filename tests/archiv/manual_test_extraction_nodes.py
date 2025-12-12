"""
Manual test script to run extraction nodes with real LLM
This script tests all extraction nodes in sequence with real data
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from nodes.identify_relevant_files_node import IdentifyRelevantFilesNode
from nodes.extract_tht_components_node import ExtractTHTComponentsNode
from nodes.extract_component_positions_node import ExtractComponentPositionsNode
from nodes.extract_layer_thickness_node import ExtractLayerThicknessNode
from nodes.extract_hole_diameters_node import ExtractHoleDiametersNode
from nodes.extract_hole_positions_node import ExtractHolePositionsNode
from pprint import pprint

# Load environment variables (for OPENAI_API_KEY)
load_dotenv()

def print_section(title):
    """Print a formatted section header"""
    print()
    print("=" * 70)
    print(f"  {title}")
    print("=" * 70)

def main():
    # Your PCB project directory
    project_dir = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
    
    # Verify the directory exists
    if not project_dir.exists():
        print(f"❌ Error: Directory does not exist: {project_dir}")
        return
    
    print_section("PCB Project Analysis - Manual Test")
    print(f"📁 Project Directory: {project_dir}")
    print(f"   Files in directory: {len(list(project_dir.iterdir()))}")
    
    # Initialize the LLM
    print()
    print("🤖 Initializing LLM (gpt-4o-mini)...")
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    
    try:
        # Step 1: Identify relevant files
        print_section("Step 1: Identify Relevant Files")
        identify_node = IdentifyRelevantFilesNode(
            project_dir=project_dir,
            llm_json=llm_json
        )
        files = identify_node()
        print("✅ Identified files:")
        pprint(files, width=70)
        
        # Step 2: Extract THT Components
        print_section("Step 2: Extract THT Components")
        print(f"📄 Input: BOM file = {files['bom']}")
        extract_tht_node = ExtractTHTComponentsNode(
            project_dir=project_dir,
            llm_json=llm_json
        )
        tht_components = extract_tht_node(bom_file=files['bom'])
        print(f"✅ Found {len(tht_components)} THT component(s):")
        pprint(tht_components, width=70)
        
        # Step 3: Extract Component Positions
        print_section("Step 3: Extract Component Positions")
        print(f"📄 Input: Pick & Place file = {files['pick_and_place']}")
        extract_positions_node = ExtractComponentPositionsNode(
            project_dir=project_dir,
            llm_json=llm_json
        )
        positions = extract_positions_node(pick_place_file=files['pick_and_place'])
        print(f"✅ Found {len(positions)} component position(s):")
        pprint(positions, width=70)
        
        # Step 4: Extract Layer Thickness
        print_section("Step 4: Extract Layer Thickness")
        print(f"📄 Input: Layer Stack file = {files['layer_stack']}")
        extract_layer_node = ExtractLayerThicknessNode(
            project_dir=project_dir,
            llm_json=llm_json
        )
        layer_thickness = extract_layer_node(layer_stack_file=files['layer_stack'])
        print(f"✅ Layer thickness: {layer_thickness} mm")
        
        # Step 5: Extract Hole Diameters
        print_section("Step 5: Extract Hole Diameters")
        print(f"📄 Input: Drill Diameters file = {files['drill_diameters']}")
        extract_diameters_node = ExtractHoleDiametersNode(
            project_dir=project_dir,
            llm_json=llm_json
        )
        diameters = extract_diameters_node(drill_diameters_file=files['drill_diameters'])
        print(f"✅ Found {len(diameters)} tool diameter(s):")
        pprint(diameters, width=70)
        
        # Step 6: Extract Hole Positions
        print_section("Step 6: Extract Hole Positions")
        print(f"📄 Input: Drill Positions file = {files['drill_positions']}")
        print(f"📐 Input: Layer thickness = {layer_thickness} mm")
        print(f"🔧 Input: Diameters = {diameters}")
        extract_holes_node = ExtractHolePositionsNode(
            project_dir=project_dir,
            llm_json=llm_json,
            layer_thickness=layer_thickness
        )
        holes = extract_holes_node(
            drill_positions_file=files['drill_positions'],
            diameters=diameters
        )
        print(f"✅ Found {len(holes)} hole(s):")
        # Print first 5 holes as samples
        for i, hole in enumerate(holes[:5], 1):
            print(f"   {i}. Hole(x={hole.x}, y={hole.y}, diameter={hole.diameter}, depth={hole.depth})")
        if len(holes) > 5:
            print(f"   ... and {len(holes) - 5} more holes")
        
        # Summary
        print_section("Summary of All Results")
        print(f"✅ Files identified: {len(files)}")
        print(f"✅ THT components: {len(tht_components)}")
        print(f"✅ Component positions: {len(positions)}")
        print(f"✅ Layer thickness: {layer_thickness} mm")
        print(f"✅ Tool diameters: {len(diameters)}")
        print(f"✅ Holes extracted: {len(holes)}")
        print()
        print("🎉 All nodes executed successfully!")
        
    except Exception as e:
        print()
        print("=" * 70)
        print(f"❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
