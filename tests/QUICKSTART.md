# Quick Start: Testing Individual Nodes

## 🚀 Fastest Way to Test Nodes

### 1. Run the Interactive Test Runner

```bash
cd backend
python tests/manual_test_runner.py
```

Choose **option 1** to test simple nodes (no API key needed).

## ✨ What You'll See

### Complete Input/Output Logging

```
========================================
Initializing Node: MatchPinsToHoles
[MatchPinsToHoles] INPUT:
  tht_components:
    [THTComponent(ref_id='J1', center_x=10.0, ...)]
  holes:
    [Hole(x=11.0, y=21.0, diameter=0.7, depth=1.6)]
[MatchPinsToHoles] Execution time: 0.00s
[MatchPinsToHoles] OUTPUT:
  [
    {
      'component_id': 'J1',
      'hole_x': 11.0,
      'hole_y': 21.0,
      'pin_diameter': 0.5
    }
  ]
[MatchPinsToHoles] COMPLETED
========================================
```

## 📋 Testing Options

### Option 1: Simple Nodes (No API Key)
✅ MatchPinsToHolesNode  
✅ CalculateSolderVolumeNode

These work immediately without any setup!

### Option 2: LLM Nodes (Requires API Key)
Needs `OPENAI_API_KEY` in `.env` file:
- IdentifyRelevantFilesNode
- ExtractTHTComponentsNode
- ExtractComponentPositionsNode
- And more...

### Option 3: Test Specific Node
Choose individual nodes to test

## 🧪 Using Pytest

Install pytest:
```bash
pip install pytest
```

Run all tests:
```bash
cd backend
python -m pytest tests/ -v
```

Run specific test:
```bash
python -m pytest tests/test_match_pins_to_holes_node.py -v
```

## 💡 Quick Examples

### Test MatchPinsToHolesNode Directly

```python
from nodes import MatchPinsToHolesNode
from models import THTComponent, Hole

# Create node
node = MatchPinsToHolesNode()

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

# Run with automatic logging
matches = node(tht_components=[component], holes=[hole])
print(matches)
```

### Test CalculateSolderVolumeNode

```python
from nodes import CalculateSolderVolumeNode

node = CalculateSolderVolumeNode()

matches = [{
    'component_id': 'J1',
    'hole_x': 10.5,
    'hole_y': 20.3,
    'hole_diameter': 1.0,
    'hole_depth': 1.6,
    'pin_diameter': 0.7
}]

# Run with automatic logging
results = node(matches=matches)
print(f"Solder volume: {results[0]['solder_volume_mm3']:.4f} mm³")
```

## 📁 Test Files Available

```
tests/
├── manual_test_runner.py          ← Start here!
├── conftest.py                    ← Pytest fixtures
├── test_match_pins_to_holes_node.py
├── test_calculate_solder_volume_node.py
├── test_identify_relevant_files_node.py
├── test_extract_tht_components_node.py
└── README.md                      ← Full documentation
```

## 🎯 Benefits

✅ **See exactly what each node does**  
✅ **Input and output fully logged**  
✅ **Execution time tracked**  
✅ **Test without full pipeline**  
✅ **Debug individual steps**  
✅ **No API key needed for simple nodes**

## 🔍 Next Steps

1. **Try it now**: `python tests/manual_test_runner.py`
2. **Read full docs**: See `tests/README.md`
3. **Write your own tests**: Use templates in test files
4. **Add API key**: Test LLM nodes with real data

---

**Start testing individual nodes in under 30 seconds!** 🎉
