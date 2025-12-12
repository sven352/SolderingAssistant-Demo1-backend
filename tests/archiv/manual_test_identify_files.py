"""
Manual test script to run IdentifyRelevantFilesNode with real LLM
Run this script to see actual results from the node
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from nodes.identify_relevant_files_node import IdentifyRelevantFilesNode
from pprint import pprint

# Load environment variables (for OPENAI_API_KEY)
load_dotenv()

def main():
    # Your PCB project directory
    project_dir = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
    
    # Verify the directory exists
    if not project_dir.exists():
        print(f"❌ Error: Directory does not exist: {project_dir}")
        return
    
    print(f"📁 Testing IdentifyRelevantFilesNode with:")
    print(f"   Project Directory: {project_dir}")
    print(f"   Directory exists: {project_dir.exists()}")
    print(f"   Is directory: {project_dir.is_dir()}")
    print()
    
    # List all files in the directory
    print("📄 Files in directory:")
    for item in sorted(project_dir.iterdir()):
        if item.is_file():
            print(f"   - {item.name}")
    print()
    
    # Initialize the LLM
    print("🤖 Initializing LLM (gpt-4o-mini)...")
    llm_json = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}}
    )
    
    # Create the node
    node = IdentifyRelevantFilesNode(
        project_dir=project_dir,
        llm_json=llm_json
    )
    
    # Execute the node
    print("🔍 Running IdentifyRelevantFilesNode...")
    print("=" * 60)
    
    try:
        # Use __call__ to get full logging
        result = node()
        
        print()
        print("=" * 60)
        print("✅ SUCCESS! Results:")
        print()
        pprint(result, width=60)
        
        # Verify the files exist
        print()
        print("📋 File Verification:")
        for key, filename in result.items():
            file_path = project_dir / filename
            exists = file_path.exists()
            status = "✅" if exists else "❌"
            print(f"   {status} {key}: {filename} {'(exists)' if exists else '(NOT FOUND)'}")
        
    except Exception as e:
        print()
        print("=" * 60)
        print(f"❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
