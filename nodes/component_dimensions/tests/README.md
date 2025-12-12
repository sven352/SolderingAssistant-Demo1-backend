# Component Dimensions Workflow Tests

This directory contains manual test scripts for testing each node in the component dimensions workflow in isolation.

## Test Files

### Test Scripts
- `test_search_urls_node.py` - Tests URL search for component information
- `test_scrape_attributes_node.py` - Tests attribute extraction from product pages
- `test_infer_dimensions_node.py` - Tests dimension inference from attributes

### State Files
- `node_search_urls_state.json` - Output from SearchUrlsNode
- `node_scrape_attributes_state.json` - Output from ScrapeAttributesNode
- `node_infer_dimensions_state.json` - Output from InferDimensionsNode (final result)

### Utility Scripts
- `run_all_tests.py` - Convenience script to run all tests in sequence

## Workflow

```
SearchUrlsNode
    ↓
ScrapeAttributesNode
    ↓
InferDimensionsNode
```

## Running Tests

### Individual Tests

Run each test in sequence:

```bash
cd backend/nodes/component_dimensions/tests

# Test 1: Search for component URLs
python test_search_urls_node.py

# Test 2: Scrape attributes from the first URL
python test_scrape_attributes_node.py

# Test 3: Infer dimensions from attributes
python test_infer_dimensions_node.py
```

Each test loads the state file from the previous test and saves its output state for the next test.

### All Tests

Run all tests in sequence:

```bash
cd backend/nodes/component_dimensions/tests
python run_all_tests.py
```

## State Flow

Each test script:
1. Loads the previous state JSON file (except the first test)
2. Creates and executes the node
3. Displays input and output states
4. Saves the output state JSON file for the next test

The state files form a chain:
```
test_search_urls_node.py → node_search_urls_state.json
                              ↓
test_scrape_attributes_node.py → node_scrape_attributes_state.json
                                    ↓
test_infer_dimensions_node.py → node_infer_dimensions_state.json
```

## Requirements

- OpenAI API key configured in `.env` file
- Required packages: `langchain-openai`, `openai`, `python-dotenv`
- Internet connection for web search and page scraping

## Example Component

The default test component is:
- Manufacturer: "Omron Electronics"
- Part Number: "XG8T-0831"

You can modify the input state in `test_search_urls_node.py` to test with different components.

## Output Format

Each test displays:
- Input state (pretty-printed)
- Output state (pretty-printed)
- Summary of results
- Path to saved JSON file

## Notes

- Tests require actual OpenAI API calls and will incur costs
- Web search results may vary between runs
- Some tests may fail if previous tests didn't find valid data
- Check the JSON files to inspect the state at each step
