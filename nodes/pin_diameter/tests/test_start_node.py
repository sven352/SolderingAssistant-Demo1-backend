"""
Manual test for StartNode
Tests the initialization of the pin diameter workflow state.
"""

import sys
import json
from pathlib import Path
from pprint import pprint

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from nodes.pin_diameter.start_node import StartNode


def main():
    print("=" * 70)
    print("  Manual Test: StartNode")
    print("=" * 70)
    print()
    
    # Input state (minimal)
    input_state = {
        "ref_id": "J1",
        "manufacturer_name": "Omron Electronics",
        "manufacturer_part_number": "XG8T-0831"
    }
    
    print("📥 Input State:")
    pprint(input_state, indent=2)
    print()
    
    # Create node and execute
    node = StartNode()
    output_state = node.execute(input_state)
    
    print("=" * 70)
    print("📤 Output State:")
    print("=" * 70)
    pprint(output_state, indent=2)
    print()
    
    # Save output state for next node
    output_file = Path(__file__).parent / "node_start_state.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Saved output state to: {output_file.name}")
    print()
    
    # Verify expected fields
    expected_fields = [
        "ref_id", "manufacturer_name", "manufacturer_part_number",
        "search_query", "retry_count", "max_retries", "feedback",
        "candidate_page_urls", "pin_diameter", "pdf_text", "pdf_images"
    ]
    
    print("✅ Verification:")
    for field in expected_fields:
        status = "✓" if field in output_state else "✗"
        print(f"   {status} {field}")
    
    print()
    print(f"🎯 Search Query Generated: {output_state.get('search_query')}")


if __name__ == "__main__":
    main()
