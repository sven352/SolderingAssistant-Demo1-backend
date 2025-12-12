"""
Test ExtractComponentDataNode in isolation
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_openai import ChatOpenAI
from openai import OpenAI
from dotenv import load_dotenv
from nodes.extract_component_data_node import ExtractComponentDataNode
from pprint import pprint

load_dotenv()

# Configuration
PROJECT_DIR = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
TEMP_DIR = PROJECT_DIR / "temp"  # Directory for temporary datasheet downloads
TEMP_DIR.mkdir(exist_ok=True)

# Component to extract data for
COMPONENT_INFO = {
    'ref_id': 'J1',
    'manufacturer_name': 'Omron Electronics',
    'manufacturer_part_number': 'XG8T-0831'
}

def main():
    print("=" * 70)
    print("  Test: ExtractComponentDataNode")
    print("=" * 70)
    print(f"Temp Directory: {TEMP_DIR}")
    print(f"Component Info:")
    pprint(COMPONENT_INFO, indent=2)
    print()
    
    # Initialize LLM
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    
    # Initialize OpenAI client
    openai_client = OpenAI()
    
    # Create and run node
    print("🔍 Searching for datasheet and extracting component data...")
    print("   (This may take a while as it needs to download and parse the datasheet)")
    print()
    
    node = ExtractComponentDataNode(
        project_dir=PROJECT_DIR,
        llm_json=llm_json,
        openai_client=openai_client
    )
    result = node.execute(component_info=COMPONENT_INFO)
    
    print("=" * 70)
    print("✅ Extracted Component Data:")
    print(f"   Pin Diameter: {result['pin_diameter']} mm")
    print(f"   Width: {result['width']} mm")
    print(f"   Length: {result['length']} mm")
    print()
    print("Full result:")
    pprint(result)

if __name__ == "__main__":
    main()
