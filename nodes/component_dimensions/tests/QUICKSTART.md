# Component Dimensions Workflow - Quick Start Guide

Quick reference for running tests and understanding outputs.

## Quick Run

```bash
cd backend/nodes/component_dimensions/tests
python run_all_tests.py
```

## Individual Tests

```bash
# Test 1: Search URLs
python test_search_urls_node.py

# Test 2: Scrape Attributes
python test_scrape_attributes_node.py

# Test 3: Infer Dimensions
python test_infer_dimensions_node.py
```

## Expected Output Examples

### Test 1: SearchUrlsNode
```
✅ Found 3 URLs:
   1. https://www.digikey.com/en/products/detail/...
   2. https://www.mouser.com/...
   3. https://www.omron.com/...
```

### Test 2: ScrapeAttributesNode
```
✅ Extracted 8 attributes:
   • Manufacturer: Omron Electronics
   • Series: XG
   • Number of Positions: 8
   • Pitch - Mating: 2.54mm
   • Overall Contact Length: 8.75mm
   • Contact Material: Copper Alloy
   • Contact Finish: Gold
   • Mounting Type: Through Hole
```

### Test 3: InferDimensionsNode
```
📏 Width:  20.32mm
   └─ Calculated from Number of Positions (8) × Pitch (2.54mm)

📏 Length: 8.75mm
   └─ Based on Overall Contact Length

✅ Successfully inferred dimensions
```

## State Files

- `node_search_urls_state.json` - Contains search query and found URLs
- `node_scrape_attributes_state.json` - Contains extracted product attributes
- `node_infer_dimensions_state.json` - Contains final width/length calculations

## Common Issues

### "API key not found"
```bash
# Create .env file in backend directory with:
OPENAI_API_KEY=your-key-here
```

### "Previous state file not found"
```bash
# Run tests in sequence starting from test 1
python test_search_urls_node.py
```

### "No URLs found"
- Web search may have failed or returned no results
- Try running the test again
- Check your internet connection

### "No attributes extracted"
- The URL may not contain product specifications
- The page structure may have changed
- Try with a different component

## Tips

- Run tests sequentially (1 → 2 → 3)
- Check JSON files to debug issues
- Each test overwrites its output file (idempotent)
- Modify input in test_search_urls_node.py to test different components
