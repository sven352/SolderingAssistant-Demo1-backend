# Testing Guide for THT Solder Calculator Nodes

## Overview

This directory contains comprehensive tests for individual nodes in the refactored THT Solder Calculator. Each node can be tested independently with full input/output logging.

## Test Structure

```
tests/
├── conftest.py                              # Pytest fixtures and configuration
├── test_identify_relevant_files_node.py     # Unit tests for file identification
├── test_extract_tht_components_node.py      # Unit tests for BOM extraction
├── test_match_pins_to_holes_node.py         # Unit tests for pin matching
├── test_calculate_solder_volume_node.py     # Unit tests for volume calculation
├── manual_test_runner.py                     # Interactive manual testing
└── README.md                                 # This file
```

## Running Tests

### Option 1: Automated Tests with Pytest

Install pytest:
```bash
pip install pytest pytest-cov
```

Run all tests:
```bash
cd backend
python -m pytest tests/ -v
```

Run specific test file:
```bash
python -m pytest tests/test_match_pins_to_holes_node.py -v
```

Run with coverage:
```bash
python -m pytest tests/ --cov=nodes --cov-report=html
```

Run with detailed output:
```bash
python -m pytest tests/ -v -s
```

### Option 2: Manual Interactive Testing

Run the interactive test runner:
```bash
cd backend
python tests/manual_test_runner.py
```

This provides a menu to:
- Test simple nodes (no API key needed)
- Test LLM nodes (requires API key)
- Test specific individual nodes

### Option 3: Direct Node Testing

You can also test nodes directly in Python:

```python
from pathlib import Path
from langchain_openai import ChatOpenAI
from nodes import MatchPinsToHolesNode
from models import THTComponent, Hole

# Create test data
component = THTComponent(
    ref_id='J1',
    center_x=10.0,
    center_y=20.0,
    width=5.0,
    length=10.0,
    pins=[{'diameter': 0.5}]
)

hole = Hole(x=11.0, y=21.0, diameter=0.7, depth=1.6)

# Create and run node
node = MatchPinsToHolesNode()
matches = node(tht_components=[component], holes=[hole])

# Input/output automatically logged!
print(matches)
```

## Test Categories

### 1. Simple Nodes (No API Key Required)

These nodes can be tested without external dependencies:

- **MatchPinsToHolesNode**: Spatial matching algorithm
  ```bash
  python tests/manual_test_runner.py
  # Choose option 1, then option c
  ```

- **CalculateSolderVolumeNode**: Volume calculations
  ```bash
  python tests/manual_test_runner.py
  # Choose option 1, then option d
  ```

### 2. LLM Nodes (Requires OpenAI API Key)

These nodes require an OpenAI API key in your `.env` file:

- **IdentifyRelevantFilesNode**
- **ExtractTHTComponentsNode**
- **ExtractComponentPositionsNode**
- **ExtractLayerThicknessNode**
- **ExtractHoleDiametersNode**
- **ExtractHolePositionsNode**
- **ExtractComponentDataNode**

Set up your API key:
```bash
# .env file
OPENAI_API_KEY=your_key_here
```

Then run:
```bash
python tests/manual_test_runner.py
# Choose option 2
```

## Test Features

### Automatic Logging

Every node test automatically logs:
- ✅ Node initialization
- ✅ Input parameters (pretty-printed)
- ✅ Execution time
- ✅ Output results (pretty-printed)
- ✅ Completion status

Example output:
```
========================================
Initializing Node: MatchPinsToHoles
[MatchPinsToHoles] INPUT:
  tht_components: [<THTComponent...>]
  holes: [<Hole...>]
[MatchPinsToHoles] Execution time: 0.01s
[MatchPinsToHoles] OUTPUT:
[
  {
    'component_id': 'J1',
    'hole_x': 11.0,
    'hole_y': 21.0,
    'hole_diameter': 0.7,
    'hole_depth': 1.6,
    'pin_diameter': 0.5
  }
]
[MatchPinsToHoles] COMPLETED
========================================
```

### Mock Testing

The pytest tests use mocks for external dependencies:
- Mock LLM responses
- Mock file I/O
- Mock API calls

This ensures fast, reliable tests without requiring:
- Real project files
- OpenAI API keys
- Internet connection

### Fixtures

Reusable test fixtures in `conftest.py`:
- `sample_project_dir`: Temporary project with sample files
- `mock_llm_json`: Mocked LLM for JSON responses
- `mock_openai_client`: Mocked OpenAI client
- `temp_dir`: Temporary directory for datasheets

## Writing New Tests

### Template for Node Test

```python
"""
Unit tests for YourNewNode
"""
import pytest
from nodes.your_new_node import YourNewNode


class TestYourNewNode:
    """Test suite for YourNewNode"""
    
    def test_initialization(self):
        """Test node initialization"""
        node = YourNewNode(param1="value1")
        
        assert node.node_name == "YourNewNode"
        assert node.param1 == "value1"
    
    def test_execute(self):
        """Test execute method"""
        node = YourNewNode(param1="value1")
        
        result = node.execute(input_data="test")
        
        assert result is not None
        # Add your assertions here
    
    def test_call_with_logging(self):
        """Test that __call__ properly logs"""
        node = YourNewNode(param1="value1")
        
        # Call with logging
        result = node(input_data="test")
        
        assert result is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
```

## Test Best Practices

1. **Test One Thing**: Each test should verify one specific behavior
2. **Use Descriptive Names**: `test_execute_with_matching_holes` not `test1`
3. **Arrange-Act-Assert**: Set up data, run node, verify results
4. **Use Fixtures**: Reuse common test data via pytest fixtures
5. **Mock External Calls**: Don't depend on real APIs or files
6. **Test Edge Cases**: Empty inputs, missing data, invalid formats
7. **Verify Logging**: Ensure nodes log properly when called

## Debugging Tests

### View Detailed Logs

```bash
# Show all print statements and logs
python -m pytest tests/ -v -s

# Show only failed tests with logs
python -m pytest tests/ -v -s --tb=short

# Stop on first failure
python -m pytest tests/ -x
```

### Debug Specific Test

Add `import pdb; pdb.set_trace()` in your test:

```python
def test_my_node(self):
    node = MyNode()
    import pdb; pdb.set_trace()  # Debugger will stop here
    result = node()
```

### Check Test Coverage

```bash
# Generate HTML coverage report
python -m pytest tests/ --cov=nodes --cov-report=html

# Open htmlcov/index.html in browser to see coverage
```

## Continuous Integration

To run tests in CI/CD:

```yaml
# .github/workflows/test.yml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - uses: actions/setup-python@v2
        with:
          python-version: '3.12'
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install pytest pytest-cov
      - name: Run tests
        run: python -m pytest tests/ --cov=nodes
```

## Common Issues

### Import Errors

If you get import errors, make sure you're running from the `backend` directory:
```bash
cd backend
python -m pytest tests/
```

### API Key Errors

Some tests require an OpenAI API key. Either:
1. Skip those tests: `pytest tests/ -k "not llm"`
2. Set up your `.env` file with `OPENAI_API_KEY`
3. Use the manual test runner's simple node option (option 1)

### Mock Errors

If mocks aren't working, check:
1. Import paths match actual code structure
2. Mock patches target the right module
3. Mock return values match expected structure

## Examples

### Test a Single Node with Real Data

```bash
cd backend
python tests/manual_test_runner.py
# Choose option 3 (test specific node)
# Choose option c (MatchPinsToHolesNode)
```

### Run All Simple Tests

```bash
cd backend
python tests/manual_test_runner.py
# Choose option 1
```

### Run Pytest with Verbose Output

```bash
cd backend
python -m pytest tests/test_match_pins_to_holes_node.py -v -s
```

## Summary

The testing framework provides:
- ✅ **Automated unit tests** with pytest
- ✅ **Manual interactive testing** for quick experiments
- ✅ **Mock-based testing** for speed and reliability
- ✅ **Automatic logging** to see input/output
- ✅ **Fixtures** for reusable test data
- ✅ **Coverage reports** to ensure code quality

Start with simple nodes (option 1 in manual test runner) to see the logging in action, then move to more complex nodes as you add your API key!
