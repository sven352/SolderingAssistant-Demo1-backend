"""
Test ExtractHoleDiametersNode in isolation
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from nodes.extract_hole_diameters_node import ExtractHoleDiametersNode
from pprint import pprint

load_dotenv()

# Configuration
PROJECT_DIR = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
DRILL_DIAMETERS_FILE = "2512_008_02_Pogo_Pin.DRR"  # Change this to your drill diameters file

def main():
    print("=" * 70)
    print("  Test: ExtractHoleDiametersNode")
    print("=" * 70)
    print(f"Project: {PROJECT_DIR}")
    print(f"Drill Diameters File: {DRILL_DIAMETERS_FILE}")
    print()
    
    # Initialize LLM
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    
    # Create and run node
    node = ExtractHoleDiametersNode(project_dir=PROJECT_DIR, llm_json=llm_json)
    result = node(drill_diameters_file=DRILL_DIAMETERS_FILE)
    
    print(f"✅ Found {len(result)} tool diameter(s):")
    pprint(result)

if __name__ == "__main__":
    main()
