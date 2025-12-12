# THT Solder Calculator - Workflow Tests

This directory contains sequential test scripts for testing the complete THT solder calculation workflow. Each node can be tested in isolation with state persisted via JSON files.

## Test Scripts

### Sequential Tests (Run in Order)
1. `test_1_identify_relevant_files.py` - Identifies BOM, PnP, layer stack, drill files
2. `test_2_extract_tht_components.py` - Extracts THT components from BOM
3. `test_3_extract_positions.py` - Extracts component positions from PnP file
4. `test_4_extract_layer_thickness.py` - Extracts PCB layer thickness
5. `test_5_extract_hole_diameters.py` - Extracts hole diameter mappings
6. `test_6_extract_hole_positions.py` - Extracts hole positions and calculates lengths
7. `test_7_match_pins_to_holes.py` - Matches component pins to holes
8. `test_8_calculate_solder_volume.py` - Calculates final solder volumes

### State Files
- `state_1_files.json` - Output from IdentifyRelevantFilesNode
- `state_2_tht_components.json` - Output from ExtractTHTComponentsNode
- `state_3_positions.json` - Output from ExtractComponentPositionsNode
- `state_4_layer_thickness.json` - Output from ExtractLayerThicknessNode
- `state_5_diameters.json` - Output from ExtractHoleDiametersNode
- `state_6_holes.json` - Output from ExtractHolePositionsNode
- `state_7_matches.json` - Output from MatchPinsToHolesNode
- `state_8_results.json` - Final solder volume calculations

### Utility Scripts
- `run_all_workflow_tests.py` - Runs all tests in sequence

## Workflow Diagram

```
IdentifyRelevantFilesNode
    ↓
ExtractTHTComponentsNode ──┐
    ↓                      │
ExtractComponentPositionsNode
    ↓                      │
ExtractLayerThicknessNode  │
    ↓                      │
ExtractHoleDiametersNode   │
    ↓                      │
ExtractHolePositionsNode   │
    ↓                      │
    ├──────────────────────┘
    ↓
MatchPinsToHolesNode
    ↓
CalculateSolderVolumeNode
```

## Running Tests

### Configuration

Before running tests, update the PROJECT_DIR in `test_1_identify_relevant_files.py`:

```python
PROJECT_DIR = Path(r"C:\path\to\your\project")
```

### Individual Tests

Run each test in sequence:

```powershell
cd backend/tests

# Test 1: Identify files
python test_1_identify_relevant_files.py

# Test 2: Extract THT components
python test_2_extract_tht_components.py

# Test 3: Extract positions
python test_3_extract_positions.py

# Test 4: Extract layer thickness
python test_4_extract_layer_thickness.py

# Test 5: Extract hole diameters
python test_5_extract_hole_diameters.py

# Test 6: Extract hole positions
python test_6_extract_hole_positions.py

# Test 7: Match pins to holes
python test_7_match_pins_to_holes.py

# Test 8: Calculate solder volumes
python test_8_calculate_solder_volume.py
```

Each test loads the state file from the previous test and saves its output state for the next test.

### All Tests

Run the complete workflow:

```powershell
cd backend/tests
python run_all_workflow_tests.py
```

## State Flow

The state files form a sequential chain:

```
test_1 → state_1_files.json
            ↓
test_2 → state_2_tht_components.json
            ↓
test_3 → state_3_positions.json
            ↓
test_4 → state_4_layer_thickness.json
            ↓
test_5 → state_5_diameters.json
            ↓
test_6 → state_6_holes.json
            ↓
test_7 → state_7_matches.json
            ↓
test_8 → state_8_results.json (FINAL)
```

Each test script:
1. Loads the previous state JSON file
2. Creates and executes the node
3. Displays input and output states with pprint
4. Saves the output state JSON file for the next test

## Requirements

- OpenAI API key configured in `.env` file
- Required packages: `langchain-openai`, `openai`, `python-dotenv`
- Valid project directory with PCB design files:
  - BOM file (CSV/XLSX)
  - Pick-and-Place file (CSV/TXT)
  - Layer stack file (TXT/LBR)
  - Drill diameters file (DRR)
  - Drill positions file (TXT - Excellon format)

## Output Format

Each test displays:
- Input state (pretty-printed JSON)
- Processing steps and progress
- Output state (pretty-printed JSON)
- Summary of results
- Path to saved JSON file

## Important Notes

### Tests 1-6: LLM-Based (OpenAI API Calls)
- These tests use GPT-4o-mini and will incur API costs
- Results may vary slightly between runs
- Requires internet connection

### Tests 7-8: Computation Only
- Pure Python calculations, no API calls
- Deterministic results
- Fast execution

### Mock Data
- Test 7 uses mock pin diameters (0.5mm) for simplicity
- In the real workflow, pin diameters come from ExtractComponentDataNode
- To test with real data, integrate ExtractComponentDataNode between tests 6 and 7

## Troubleshooting

### "Previous state file not found"
Run tests in sequence starting from test 1.

### "Project directory does not exist"
Update PROJECT_DIR in test_1_identify_relevant_files.py.

### "No files found"
Ensure your project directory contains the required PCB files.

### API errors
- Check OpenAI API key in .env
- Verify internet connection
- Check API rate limits

## Tips

- Run tests sequentially (1 → 2 → 3 → ... → 8)
- Check JSON files to debug issues between steps
- Each test overwrites its output file (idempotent)
- Use `run_all_workflow_tests.py` for complete workflow testing
- Review state_8_results.json for final solder volume data
