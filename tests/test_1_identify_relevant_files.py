"""
Manual test for IdentifyRelevantFilesNode
Tests the file identification functionality for the project.
Creates: state_1_files.json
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
from nodes.identify_relevant_files_node import IdentifyRelevantFilesNode


# Configuration - Update this path to your project
# PROJECT_DIR = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
PROJECT_DIR = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_01_Charging_Case_v2.04")

def main():
    print("="*70)
    print("  Manual Test 1: IdentifyRelevantFilesNode")
    print("="*70)
    print(f"📁 Project Directory: {PROJECT_DIR}")
    print()
    
    if not PROJECT_DIR.exists():
        print(f"❌ Error: Project directory does not exist: {PROJECT_DIR}")
        print("   Update the PROJECT_DIR variable in this script.")
        return
    
    # Initialize LLM
    print("🤖 Initializing LLM (gpt-4o-mini with JSON mode)...")
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    print()
    
    # Create node and execute
    print("🔍 Identifying relevant files in project...")
    node = IdentifyRelevantFilesNode(project_dir=PROJECT_DIR, llm_json=llm_json)
    result = node.execute()
    
    print()
    print("="*70)
    print("📤 Output State:")
    print("="*70)
    pprint(result, indent=2)
    print()
    
    # Summary
    print("="*70)
    print("📊 Summary")
    print("="*70)
    print(f"✅ Identified {len(result)} file types:")
    for file_type, filename in result.items():
        print(f"   • {file_type}: {filename}")
    print()
    
    # Save output state for next node
    output_state = {
        "project_dir": str(PROJECT_DIR),
        "files": result
    }
    
    output_file = Path(__file__).parent / "state_1_files.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
