"""
Test ExtractLayerThicknessNode in isolation
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from nodes.extract_layer_thickness_node import ExtractLayerThicknessNode

load_dotenv()

# Configuration
PROJECT_DIR = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
LAYER_STACK_FILE = "Layer Stack for 2512_008_02_Pogo_Pin.xls"  # Change this to your layer stack file

def main():
    print("=" * 70)
    print("  Test: ExtractLayerThicknessNode")
    print("=" * 70)
    print(f"Project: {PROJECT_DIR}")
    print(f"Layer Stack File: {LAYER_STACK_FILE}")
    print()
    
    # Initialize LLM
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    
    # Create and run node
    node = ExtractLayerThicknessNode(project_dir=PROJECT_DIR, llm_json=llm_json)
    result = node(layer_stack_file=LAYER_STACK_FILE)
    
    print(f"✅ Layer Thickness: {result} mm")

if __name__ == "__main__":
    main()
