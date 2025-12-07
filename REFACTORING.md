# THT Solder Calculator - Refactored Architecture

## Overview

The THT Solder Calculator has been professionally refactored with a node-based architecture that provides:
- **Separation of Concerns**: Each processing step is isolated in its own node
- **Input/Output Logging**: Automatic logging of inputs and outputs for each node
- **Testability**: Individual nodes can be tested independently
- **Maintainability**: Clean, modular code that's easy to understand and modify
- **Backward Compatibility**: Existing code continues to work without changes

## Architecture

### Directory Structure

```
backend/
├── api.py                          # FastAPI endpoints
├── models.py                       # Data models (THTComponent, Hole)
├── tht_solder_calc.py             # Backward compatibility wrapper
├── tht_solder_calc_refactored.py  # Main orchestrator class
├── tht_solder_calc_old.py         # Original implementation (backup)
└── nodes/                          # Processing nodes
    ├── __init__.py
    ├── base_node.py                        # Abstract base class with logging
    ├── identify_relevant_files_node.py     # Step 1: File identification
    ├── extract_tht_components_node.py      # Step 2: BOM parsing
    ├── extract_component_positions_node.py # Step 3: Pick-and-place parsing
    ├── extract_layer_thickness_node.py     # Step 4: Layer stack parsing
    ├── extract_hole_diameters_node.py      # Step 5: Drill diameters parsing
    ├── extract_hole_positions_node.py      # Step 6: Drill positions parsing
    ├── extract_component_data_node.py      # Step 7: Datasheet extraction
    ├── match_pins_to_holes_node.py         # Step 8: Pin-to-hole matching
    └── calculate_solder_volume_node.py     # Step 9: Volume calculation
```

### Core Components

#### 1. **models.py**
Defines the data structures used throughout the application:
- `THTComponent`: Stores component information (ref_id, position, dimensions, pins)
- `Hole`: Stores hole information (position, diameter, depth)

#### 2. **base_node.py**
Abstract base class that all processing nodes inherit from:
- Provides automatic input/output logging
- Measures execution time for each node
- Defines the `execute()` method that each node must implement
- Implements `__call__()` for easy invocation with logging

#### 3. **Processing Nodes**
Each node is responsible for a single processing step:

**IdentifyRelevantFilesNode**: Scans the project directory and uses LLM to identify:
- BOM file
- Pick-and-place file
- Layer stack file
- Drill diameters file
- Drill positions file

**ExtractTHTComponentsNode**: Parses the BOM file to extract:
- Component reference IDs
- Manufacturer names
- Part numbers

**ExtractComponentPositionsNode**: Parses pick-and-place file to extract:
- Component center positions (x, y coordinates)

**ExtractLayerThicknessNode**: Parses layer stack file to extract:
- Total PCB thickness in millimeters

**ExtractHoleDiametersNode**: Parses drill diameters file to extract:
- Mapping of tool IDs to hole diameters

**ExtractHolePositionsNode**: Parses drill positions file to extract:
- Hole positions (x, y coordinates)
- Associates positions with diameters using tool IDs

**ExtractComponentDataNode**: For each component:
- Searches for datasheet online (ChatGPT Search API + DuckDuckGo fallback)
- Downloads and parses PDF datasheet
- Extracts pin diameter, component width, and length

**MatchPinsToHolesNode**: Spatial matching algorithm:
- Calculates component bounding boxes
- Finds holes within each component's area
- Creates pin-hole match records

**CalculateSolderVolumeNode**: For each pin-hole match:
- Calculates annular space (hole area - pin area)
- Multiplies by PCB thickness to get volume

#### 4. **tht_solder_calc_refactored.py**
Main orchestrator class that:
- Initializes all nodes
- Manages the processing pipeline
- Coordinates data flow between nodes
- Maintains state (components, holes, layer thickness)

#### 5. **tht_solder_calc.py**
Backward compatibility wrapper that:
- Re-exports `THTSolderCalculator` from the refactored version
- Maintains the same API as the original implementation
- Ensures existing code (like `api.py`) continues to work

## Logging Features

Every node automatically logs:

### Input Logging
- Node name and timestamp
- All input parameters
- Pretty-printed complex data structures (lists, dicts)
- Type information for objects

### Output Logging
- Execution time
- Output data (pretty-printed)
- Completion status

### Example Log Output

```
========================================
Initializing Node: IdentifyRelevantFiles
[IdentifyRelevantFiles] INPUT:
[IdentifyRelevantFiles] Execution time: 2.34s
[IdentifyRelevantFiles] OUTPUT:
{
  'bom': 'BOM.csv',
  'pick_and_place': 'pick_place.csv',
  'layer_stack': 'stackup.txt',
  'drill_diameters': 'drill.drr',
  'drill_positions': 'drill.txt'
}
[IdentifyRelevantFiles] COMPLETED
========================================
```

## Usage

### Using the Refactored Version

```python
from tht_solder_calc import THTSolderCalculator

# Initialize calculator
calculator = THTSolderCalculator(project_dir="path/to/project")

# Process and get results
results = calculator.process()

# Results is a list of dictionaries:
# [
#   {
#     'component_id': 'J1',
#     'hole_x': 10.5,
#     'hole_y': 20.3,
#     'solder_volume_mm3': 0.125
#   },
#   ...
# ]
```

### Using Individual Nodes

You can also use nodes independently for testing or custom workflows:

```python
from pathlib import Path
from langchain_openai import ChatOpenAI
from nodes import IdentifyRelevantFilesNode

# Initialize LLM
llm_json = ChatOpenAI(
    model_name="gpt-4o-mini",
    temperature=0,
    model_kwargs={"response_format": {"type": "json_object"}}
)

# Create and use node
node = IdentifyRelevantFilesNode(
    project_dir=Path("path/to/project"),
    llm_json=llm_json
)

# Call node (automatically logs input/output)
files = node()

# Or call execute directly (no logging)
files = node.execute()
```

## Benefits of the Refactored Architecture

### 1. **Improved Debugging**
- Each node logs its inputs and outputs
- Easy to identify where issues occur in the pipeline
- Execution time tracking helps identify bottlenecks

### 2. **Better Testability**
- Each node can be tested in isolation
- Mock dependencies easily
- Unit tests can focus on single responsibilities

### 3. **Enhanced Maintainability**
- Code is organized by functionality
- Each file has a single, clear purpose
- Easier to onboard new developers

### 4. **Flexibility**
- Nodes can be reordered or replaced
- Easy to add new processing steps
- Custom pipelines can be created using existing nodes

### 5. **Backward Compatibility**
- Existing API endpoints work without changes
- No breaking changes for clients
- Gradual migration path

## Migration Guide

### For API Users (No Changes Required)
The API continues to work exactly as before:
```python
# api.py - no changes needed
from tht_solder_calc import THTSolderCalculator

calculator = THTSolderCalculator(str(project_dir))
results = calculator.process()
```

### For Direct Users
If you were importing from `tht_solder_calc.py`, your code continues to work:
```python
# Old code - still works
from tht_solder_calc import THTSolderCalculator

# New code - use refactored version directly
from tht_solder_calc_refactored import THTSolderCalculator
```

## Development

### Adding a New Node

1. Create a new file in the `nodes/` directory
2. Inherit from `BaseNode`
3. Implement the `execute()` method
4. Add to `nodes/__init__.py`

Example:
```python
from .base_node import BaseNode

class MyNewNode(BaseNode):
    def __init__(self, param1, param2):
        super().__init__("MyNewNode")
        self.param1 = param1
        self.param2 = param2
    
    def execute(self, input_data):
        # Your processing logic here
        result = process(input_data, self.param1, self.param2)
        return result
```

### Running Tests

```bash
# Test individual node import
python -c "from nodes import IdentifyRelevantFilesNode; print('Success')"

# Test full calculator import
python -c "from tht_solder_calc import THTSolderCalculator; print('Success')"

# Test API import
python -c "from api import app; print('Success')"
```

## Configuration

Logging level can be configured in any module:
```python
import logging

# Set to DEBUG for verbose output
logging.basicConfig(level=logging.DEBUG)

# Set to INFO for normal output
logging.basicConfig(level=logging.INFO)

# Set to WARNING to reduce noise
logging.basicConfig(level=logging.WARNING)
```

## Future Enhancements

Potential improvements for the refactored architecture:

1. **Async Processing**: Convert nodes to async for parallel execution
2. **Caching**: Add caching layer for expensive operations (datasheet downloads)
3. **Progress Tracking**: Emit progress events for UI feedback
4. **Error Recovery**: Implement retry logic and graceful degradation
5. **Configuration**: Externalize configuration to YAML/JSON files
6. **Metrics**: Add detailed metrics collection and reporting
7. **Visualization**: Create flowchart visualization of the pipeline

## Summary

The refactored architecture provides a solid foundation for future development while maintaining full backward compatibility. Each processing step is now isolated, logged, and testable, making the codebase more maintainable and professional.
