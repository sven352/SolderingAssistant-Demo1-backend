# THT Solder Calculator Workflow - Quick Start

Quick reference for running the sequential workflow tests.

## Quick Setup

1. **Update project path** in `test_1_identify_relevant_files.py`:
   ```python
   PROJECT_DIR = Path(r"C:\path\to\your\project")
   ```

2. **Ensure `.env` file exists** in backend directory:
   ```
   OPENAI_API_KEY=your-key-here
   ```

## Quick Run

```powershell
cd backend/tests
python run_all_workflow_tests.py
```

## Individual Tests

```powershell
# Run in sequence:
python test_1_identify_relevant_files.py
python test_2_extract_tht_components.py
python test_3_extract_positions.py
python test_4_extract_layer_thickness.py
python test_5_extract_hole_diameters.py
python test_6_extract_hole_positions.py
python test_7_match_pins_to_holes.py
python test_8_calculate_solder_volume.py
```

## Expected Output Examples

### Test 1: Identify Files
```
✅ Identified 5 file types:
   • bom: BOM_2512_008_02_Pogo_Pin.csv
   • pick_and_place: 2512_008_02_Pogo_Pin-all-pos.csv
   • layer_stack: Layer_Stack_Overview_2512_008_02_Pogo_Pin.txt
   • drill_diameters: 2512_008_02_pogo_pin.DRR
   • drill_positions: 2512_008_02_pogo_pin.TXT
```

### Test 2: Extract THT Components
```
✅ Extracted 2 THT components:
   • J1: Omron Electronics XG8T-0831
   • J2: Samtec TSW-108-07-L-D
```

### Test 3: Extract Positions
```
✅ Extracted positions for 2 components:
   • J1: X=100.5, Y=50.3
   • J2: X=120.8, Y=55.1
```

### Test 4: Layer Thickness
```
✅ Layer thickness: 1.6 mm
```

### Test 5: Hole Diameters
```
✅ Extracted 2 hole diameter mappings:
   • Tool T01: 0.8 mm
   • Tool T02: 1.0 mm
```

### Test 6: Hole Positions
```
✅ Extracted 16 holes
   Sample (first 3):
   1. X=98.5, Y=48.8, Diameter=0.8mm, Length=1.6mm
   2. X=100.5, Y=48.8, Diameter=0.8mm, Length=1.6mm
   3. X=102.5, Y=48.8, Diameter=0.8mm, Length=1.6mm
```

### Test 7: Match Pins
```
✅ Created 16 matches:
   1. Component J1 → Hole at (98.5, 48.8)
      Pin: 0.5mm, Hole: 0.8mm
   2. Component J1 → Hole at (100.5, 48.8)
      Pin: 0.5mm, Hole: 0.8mm
   ...
```

### Test 8: Calculate Volumes
```
✅ Calculated solder volumes for 16 components:
   1. Component J1:
      Solder Volume: 0.785 mm³
      Pin Diameter: 0.5mm, Hole Diameter: 0.8mm
   ...

📦 Total Solder Volume: 12.566 mm³
```

## State Files

After running all tests, you'll have:
- `state_1_files.json` through `state_8_results.json`
- Final results in `state_8_results.json`

## Common Issues

### "API key not found"
Create `.env` file in backend directory:
```
OPENAI_API_KEY=your-key-here
```

### "Previous state file not found"
Run tests in order starting from test 1.

### "Project directory does not exist"
Update PROJECT_DIR in test_1_identify_relevant_files.py.

## Workflow Summary

```
Files → THT Components → Positions → Layer Thickness
                                          ↓
      Diameters → Hole Positions → Matches → Solder Volumes
```

## Performance

- **Tests 1-6**: LLM calls (~2-5 seconds each)
- **Tests 7-8**: Pure computation (~instant)
- **Total runtime**: ~20-30 seconds

## Tips

- Each test is idempotent (safe to re-run)
- Check JSON files to debug issues
- Test 7 uses mock pin diameters (0.5mm)
- For production, integrate ExtractComponentDataNode
- Final results saved in state_8_results.json
