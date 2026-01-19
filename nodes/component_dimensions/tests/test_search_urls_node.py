"""
Manual test for SearchUrlsNode
Tests the URL search functionality for component information.
Creates: node_search_urls_state.json
"""

import sys
import json
from pathlib import Path
from pprint import pprint
import os
import logging
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

# Load environment variables
load_dotenv()

from nodes.component_dimensions.search_urls_node import SearchUrlsNode


def main():
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    print("=" * 70)
    print("  Manual Test: SearchUrlsNode")
    print("=" * 70)
    print()




    # Load input from tht_component.json
    input_json_path = Path(__file__).parent / "tht_component.json"
    with open(input_json_path, "r", encoding="utf-8") as f:
        component_data = json.load(f)

    input_state = {
        "manufacturer": component_data.get("manufacturer_name", ""),
        "part_number": component_data.get("part_number", ""),
        "search_query": "",
        "candidate_urls": [],
        "attributes": {},
        "dimensions": {}
    }

    print("📥 Input State:")
    pprint(input_state, indent=2)
    print()

    print("🔍 Searching for component URLs...")

    # IMPORTANT:
    # - Do NOT pass a ChatOpenAI object here. That caused your 401 earlier because it got stringified as an API key.
    # - The OpenAI SDK will also auto-read OPENAI_API_KEY from env if api_key=None.
    node = SearchUrlsNode(
        api_key=os.getenv("OPENAI_API_KEY"),
        model="gpt-4o",
        enable_domain_filtering=False,  # gpt-4o-mini rejects `filters` -> keep False
        enforce_allowed_domains=False,    # still enforce local allowlist
    )

    output_state = node.execute(input_state)

    print()
    print("=" * 70)
    print("📤 Output State:")
    print("=" * 70)
    pprint(output_state, indent=2)
    print()

    print("=" * 70)
    print("📊 Summary")
    print("=" * 70)
    if output_state.get("candidate_urls"):
        print(f"✅ Found {len(output_state['candidate_urls'])} URLs:")
        for idx, url in enumerate(output_state["candidate_urls"], 1):
            print(f"   {idx}. {url}")
    else:
        print("❌ No URLs found")
    print()

    output_file = Path(__file__).parent / "node_search_urls_state.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_state, f, indent=2, ensure_ascii=False)

    print(f"💾 Saved output state to: {output_file.name}")
    print()


if __name__ == "__main__":
    main()
