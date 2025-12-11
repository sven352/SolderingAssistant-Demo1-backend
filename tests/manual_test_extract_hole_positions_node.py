"""
Test ExtractHolePositionsNode in isolation
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from nodes.extract_hole_positions_node import ExtractHolePositionsNode

load_dotenv()

# Configuration
PROJECT_DIR = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
DRILL_POSITIONS_FILE = "2512_008_02_Pogo_Pin.TXT"  # Change this to your drill positions file
LAYER_THICKNESS = 1.588  # mm - Change this if needed
DIAMETERS = {'T1': 0.7, 'T2': 1.1, 'T3': 2.4}  # Change this to match your project

def main():
    print("=" * 70)
    print("  Test: ExtractHolePositionsNode")
    print("=" * 70)
    print(f"Project: {PROJECT_DIR}")
    print(f"Drill Positions File: {DRILL_POSITIONS_FILE}")
    print(f"Layer Thickness: {LAYER_THICKNESS} mm")
    print(f"Diameters: {DIAMETERS}")
    print()
    
    # Initialize LLM
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    
    # Create and run node
    node = ExtractHolePositionsNode(
        project_dir=PROJECT_DIR, 
        llm_json=llm_json,
        layer_thickness=LAYER_THICKNESS
    )
    result = node(
        drill_positions_file=DRILL_POSITIONS_FILE,
        diameters=DIAMETERS
    )
    
    print(f"✅ Found {len(result)} hole(s):")
    # Show first 5 holes
    for i, hole in enumerate(result[:5], 1):
        print(f"  {i}. Hole(x={hole.x}, y={hole.y}, diameter={hole.diameter}, depth={hole.depth})")
    if len(result) > 5:
        print(f"  ... and {len(result) - 5} more holes")

if __name__ == "__main__":
    main()
