# Pin Diameter Workflow - Manual Node Tests

This directory contains manual test scripts for testing each node in the pin diameter extraction workflow in isolation.

## Test Files

### State Files (JSON)
- `node_start_state.json` - Output from StartNode
- `node_generate_query_state.json` - Output from GenerateQueryNode
- `node_web_search_state.json` - Output from WebSearchNode
- `node_analyze_links_state.json` - Output from AnalyzeLinksNode
- `node_scrape_page_state.json` - Output from ScrapePageNode
- `node_scrape_pdf_state.json` - Output from ScrapePdfNode
- `node_extract_data_state.json` - Output from PinDiameterFromImageNode

### Test Scripts
- `test_start_node.py` - Tests workflow initialization
- `test_generate_query_node.py` - Tests query generation
- `test_web_search_node.py` - Tests web search
- `test_analyze_links_node.py` - Tests link categorization
- `test_scrape_page_node.py` - Tests page scraping
- `test_scrape_pdf_node.py` - Tests PDF download and extraction
- `test_extract_data_node.py` - Tests pin diameter extraction

## Running Tests

Tests must be run in sequence as each depends on the output of the previous one:

```powershell
cd backend/nodes/pin_diameter/tests

# Test 1: Initialize state
python test_start_node.py

# Test 2: Generate optimized search query
python test_generate_query_node.py

# Test 3: Perform web search
python test_web_search_node.py

# Test 4: Categorize URLs
python test_analyze_links_node.py

# Test 5: Scrape pages for PDF links
python test_scrape_page_node.py

# Test 6: Download and validate PDFs (downloads actual files!)
python test_scrape_pdf_node.py

# Test 7: Extract pin diameter from PDF (uses GPT-4o vision!)
python test_extract_data_node.py
```

## Test Flow

```
Input: Component Info
    │
    ▼
┌─────────────────────┐
│ test_start_node     │ → node_start_state.json
└─────────────────────┘
    │
    ▼
┌─────────────────────┐
│test_generate_query  │ → node_generate_query_state.json
└─────────────────────┘
    │
    ▼
┌─────────────────────┐
│ test_web_search     │ → node_web_search_state.json
└─────────────────────┘
    │
    ▼
┌─────────────────────┐
│ test_analyze_links  │ → node_analyze_links_state.json
└─────────────────────┘
    │
    ▼
┌─────────────────────┐
│ test_scrape_page    │ → node_scrape_page_state.json
└─────────────────────┘
    │
    ▼
┌─────────────────────┐
│ test_scrape_pdf     │ → node_scrape_pdf_state.json
└─────────────────────┘   + test_pdf_images/
    │
    ▼
┌─────────────────────┐
│ test_extract_data   │ → node_extract_data_state.json
└─────────────────────┘
    │
    ▼
Output: Pin Diameter
```

## Requirements

- Python environment: `..\..\..\..\env_flexi_backend`
- OpenAI API key in `.env` file
- Internet connection for web search and PDF download

## Cost Warning

⚠️ **Note**: Some tests use OpenAI APIs:
- `test_generate_query_node.py` - Uses gpt-4o-mini (low cost)
- `test_web_search_node.py` - Uses web search tool (low cost)
- `test_scrape_pdf_node.py` - Uses gpt-4o-mini for validation (low cost)
- `test_extract_data_node.py` - Uses **gpt-4o with vision** (higher cost)

## Output Directories

- `test_pdf_images/` - Extracted images from PDFs (created by test_scrape_pdf_node.py)

## Example: Testing Just One Node

If you want to test a specific node without running all previous ones:

1. Use an existing state JSON file from a previous run
2. Or manually create a state JSON file with the required fields
3. Run the test script

Example:
```powershell
# Manually create or edit node_scrape_page_state.json
# Then run:
python test_scrape_pdf_node.py
```

## State Structure

Each state JSON file contains:
```json
{
  "ref_id": "J1",
  "manufacturer_name": "Omron Electronics",
  "manufacturer_part_number": "XG8T-0831",
  "search_query": "...",
  "search_results": [...],
  "candidate_pdf_urls": [...],
  "candidate_page_urls": [...],
  "final_pdf_url": "...",
  "retry_count": 0,
  "max_retries": 2,
  "feedback": "...",
  "pin_diameter": "...",
  "pdf_text": "...",
  "pdf_images": [...]
}
```

## Troubleshooting

### "File not found" error
- Make sure you ran the previous test in the sequence
- Check that the JSON state file was created

### "Web search failed"
- Check your OpenAI API key
- Ensure you have internet connection
- Don't use JSON mode with web search

### "No PDF URLs found"
- The component might not have online datasheets
- Try a different component
- Check the search query generated

### "Pin diameter not found"
- PDF might not contain pin specifications
- Try running test_extract_data_node.py again (LLM results can vary)
- Check test_pdf_images/ to see what images were extracted
