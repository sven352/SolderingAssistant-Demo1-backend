#!/usr/bin/env python3
"""Test script for real web search functionality."""

import sys
import os

# Add the project root to Python path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, project_root)

from web_search_node import WebSearchNode
from langchain_openai import ChatOpenAI
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

def test_real_search():
    """Test real web search with DuckDuckGo."""
    
    # Initialize LLM (for ranking only)
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    
    # Initialize web search node
    search_node = WebSearchNode(llm)
    
    # Test with a real component
    test_state = {
        'manufacturer_name': 'Omron',
        'manufacturer_part_number': 'XG8T-0831',
        'retry_count': 0
    }
    
    print("Testing real web search...")
    print(f"Searching for: {test_state['manufacturer_name']} {test_state['manufacturer_part_number']}")
    
    # Execute search
    result_state = search_node.execute(test_state)
    
    # Display results
    print(f"\n=== SEARCH RESULTS ===")
    print(f"PDF URLs found: {len(result_state.get('candidate_pdf_urls', []))}")
    print(f"Page URLs found: {len(result_state.get('candidate_page_urls', []))}")
    print(f"Total search results: {len(result_state.get('search_results', []))}")
    
    if result_state.get('candidate_pdf_urls'):
        print(f"\nDirect PDF URLs:")
        for i, url in enumerate(result_state['candidate_pdf_urls'], 1):
            print(f"  {i}. {url}")
    
    if result_state.get('candidate_page_urls'):
        print(f"\nDatasheet pages:")
        for i, url in enumerate(result_state['candidate_page_urls'][:3], 1):
            print(f"  {i}. {url}")
    
    print(f"\nFirst few search results with titles:")
    for i, result in enumerate(result_state.get('search_results', [])[:3], 1):
        print(f"  {i}. {result.get('title', 'No title')}")
        print(f"     URL: {result.get('url', 'No URL')}")
        print(f"     Snippet: {result.get('snippet', 'No snippet')[:100]}...")
        print()
    
    print(f"Feedback: {result_state.get('feedback', 'No feedback')}")

if __name__ == "__main__":
    test_real_search()