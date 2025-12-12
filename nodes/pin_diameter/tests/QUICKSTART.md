# Quick Start Guide - Pin Diameter Workflow Tests

## Running Individual Tests

From the `backend` directory:

```powershell
# Test 1: Initialize state
.\env_flexi_backend\Scripts\python.exe .\nodes\pin_diameter\tests\test_start_node.py

# Test 2: Generate query (requires Test 1)
.\env_flexi_backend\Scripts\python.exe .\nodes\pin_diameter\tests\test_generate_query_node.py

# Test 3: Web search (requires Test 2)
.\env_flexi_backend\Scripts\python.exe .\nodes\pin_diameter\tests\test_web_search_node.py

# Test 4: Analyze links (requires Test 3)
.\env_flexi_backend\Scripts\python.exe .\nodes\pin_diameter\tests\test_analyze_links_node.py

# Test 5: Scrape pages (requires Test 4)
.\env_flexi_backend\Scripts\python.exe .\nodes\pin_diameter\tests\test_scrape_page_node.py

# Test 6: Download PDF (requires Test 5) ⚠️ Downloads files!
.\env_flexi_backend\Scripts\python.exe .\nodes\pin_diameter\tests\test_scrape_pdf_node.py

# Test 7: Extract data (requires Test 6) ⚠️ Uses GPT-4o vision!
.\env_flexi_backend\Scripts\python.exe .\nodes\pin_diameter\tests\test_extract_data_node.py
```

## Running All Tests at Once

```powershell
.\env_flexi_backend\Scripts\python.exe .\nodes\pin_diameter\tests\run_all_tests.py
```

## Output Files

All state files are saved in `backend/nodes/pin_diameter/tests/`:
- `node_start_state.json`
- `node_generate_query_state.json`
- `node_web_search_state.json`
- `node_analyze_links_state.json`
- `node_scrape_page_state.json`
- `node_scrape_pdf_state.json`
- `node_extract_data_state.json`

PDF images are saved in:
- `backend/nodes/pin_diameter/tests/test_pdf_images/`

## Example Output

### Test 1: StartNode
```
✅ Verification:
   ✓ ref_id
   ✓ manufacturer_name
   ✓ manufacturer_part_number
   ✓ search_query
   ...
🎯 Search Query Generated: Omron Electronics XG8T-0831 datasheet
```

### Test 3: WebSearchNode
```
✅ Found 3 search results

📋 Search Results:
   Result 1:
   Title: XG8T-0831 Omron Electronics Inc-EMC Div | Connectors...
   URL:   https://www.digikey.com/en/products/detail/...
```

### Test 7: PinDiameterFromImageNode
```
✅ Pin Diameter Extracted: 0.64 mm
   Method: Found in image
   📸 Extracted from technical drawing image
```

## Tips

- Each test takes 5-30 seconds to run
- Tests must be run in sequence (each depends on previous output)
- Web search and vision tests cost OpenAI API credits
- You can re-run individual tests if they fail
- Check the JSON state files to debug issues
