"""
Test ExtractComponentPositionsNode in isolation
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from nodes.extract_component_positions_node import ExtractComponentPositionsNode
from pprint import pprint

load_dotenv()

# Configuration
PROJECT_DIR = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
PICK_PLACE_FILE = "Pick Place for 2512_008_02_Pogo_Pin.csv"  # Change this to your pick & place file

def main():
    print("=" * 70)
    print("  Test: ExtractComponentPositionsNode")
    print("=" * 70)
    print(f"Project: {PROJECT_DIR}")
    print(f"Pick & Place File: {PICK_PLACE_FILE}")
    print()
    
    # Initialize LLM
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    
    # Create and run node
    node = ExtractComponentPositionsNode(project_dir=PROJECT_DIR, llm_json=llm_json)
    result = node(pick_place_file=PICK_PLACE_FILE)
    
    print(f"✅ Found {len(result)} component position(s):")
    pprint(result)

if __name__ == "__main__":
    main()
