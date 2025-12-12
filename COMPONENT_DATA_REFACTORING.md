# Component Data Extraction Workflow Refactoring

## Overview
Refactored the component data extraction functionality into a modular, workflow-based architecture with two separate workflows for dimensions and pin diameter extraction.

## New Directory Structure

```
backend/nodes/
├── component_dimensions/
│   ├── __init__.py
│   ├── search_urls_node.py
│   ├── scrape_attributes_node.py
│   ├── infer_dimensions_node.py
│   └── dimension_workflow.py
├── pin_diameter/
│   ├── __init__.py
│   ├── start_node.py
│   ├── generate_query_node.py
│   ├── web_search_node.py
│   ├── analyze_links_node.py
│   ├── scrape_page_node.py
│   ├── scrape_pdf_node.py
│   ├── extract_data_node.py
│   └── pin_diameter_workflow.py
└── extract_component_data_node.py (orchestrator)
```

## Workflows

### 1. Component Dimensions Workflow
**Purpose**: Extract component width and length from product specification pages

**Nodes**:
- `SearchUrlsNode`: Searches for component product pages using web search
- `ScrapeAttributesNode`: Extracts product attributes from the first URL
- `InferDimensionsNode`: Infers width and length from attributes using LLM reasoning

**Flow**:
```
SearchURLs → ScrapeAttributes → InferDimensions
```

**Output**:
- `width`: Component width in mm (default: 5.0mm)
- `length`: Component length in mm (default: 5.0mm)
- `width_explanation`: How the width was determined
- `length_explanation`: How the length was determined

### 2. Pin Diameter Workflow
**Purpose**: Extract pin diameter from component datasheets

**Nodes**:
- `StartNode`: Initializes workflow state
- `GenerateQueryNode`: Creates optimized search query for datasheets
- `WebSearchNode`: Performs web search for datasheet URLs
- `AnalyzeLinksNode`: Categorizes results into PDF URLs and page URLs
- `ScrapePageNode`: Scrapes pages to find PDF download links
- `ScrapePdfNode`: Downloads and validates PDF datasheets
- `PinDiameterFromImageNode`: Extracts pin diameter from PDF text and images

**Flow**:
```
Start → GenerateQuery → WebSearch → AnalyzeLinks
                ↓
        ScrapePages (if needed)
                ↓
        ScrapePDF → ExtractData
```

**Features**:
- **Image Analysis**: Uses GPT-4o vision model to analyze technical drawings
- **Text Extraction**: Parses PDF text and tables for pin diameter specifications
- **Retry Logic**: Attempts up to 2 retries with refined queries
- **Fallback**: Returns default value (0.5mm) if extraction fails

**Output**:
- `pin_diameter`: Pin diameter in mm (default: 0.5mm)
- `pdf_url`: URL to the found datasheet (if available)
- `feedback`: Information about the extraction process

## Orchestrator Node

`ExtractComponentDataNode` integrates both workflows:

```python
node = ExtractComponentDataNode(
    project_dir=project_dir,
    llm_json=llm_json,  # Kept for compatibility (not used)
    openai_client=openai_client
)

result = node.execute(component_info={
    "ref_id": "J1",
    "manufacturer": "Omron Electronics",
    "part_number": "XG8T-0831"
})

# Returns:
{
    "pin_diameter": 0.5,  # mm
    "width": 5.0,         # mm
    "length": 5.0,        # mm
    "datasheet_url": None # or URL string
}
```

## Key Changes

### 1. Modular Architecture
- Each workflow step is a separate class in its own file
- Easier to test, maintain, and extend individual components
- Clear separation of concerns

### 2. LLM Model Selection
- **Dimension Workflow**: Uses `gpt-4o-mini` for cost-effective text processing
- **Pin Diameter Workflow**: 
  - Uses `gpt-4o-mini` for text extraction and search
  - Uses `gpt-4o` for vision-based image analysis of technical drawings
- **Important**: LLMs are created WITHOUT JSON mode to allow web search tool usage

### 3. Error Handling
- Graceful fallbacks to default values when extraction fails
- Comprehensive logging at each step
- Continues workflow execution even if individual steps fail

### 4. Testing
- Updated `manual_test_extract_component_data_node.py` to work with new structure
- Can test entire workflow or individual nodes in isolation

## Integration Points

### Updated Files
1. `backend/nodes/__init__.py` - Updated import
2. `backend/tht_solder_calc_refactored.py` - Updated initialization and method call
3. `backend/tests/manual_test_extract_component_data_node.py` - Updated test script

### API Changes
**Before**:
```python
node = ExtractComponentDataNode(temp_dir=temp_dir, ...)
result = node(component_info=info)
```

**After**:
```python
node = ExtractComponentDataNode(project_dir=project_dir, ...)
result = node.execute(component_info=info)
```

## Benefits

1. **Modularity**: Each node can be tested, modified, or replaced independently
2. **Clarity**: Workflow logic is explicit and easy to follow
3. **Reusability**: Individual nodes can be reused in other workflows
4. **Maintainability**: Smaller files with focused responsibilities
5. **Extensibility**: Easy to add new nodes or modify existing workflows
6. **Debugging**: Clear logging at each step makes troubleshooting easier

## Dependencies

### Required Packages
- `langchain-openai`: LLM integration
- `openai`: OpenAI API client
- `requests`: HTTP requests for web scraping
- `beautifulsoup4`: HTML parsing
- `pdfplumber`: PDF text extraction
- `PyMuPDF` (fitz): PDF image extraction
- `Pillow`: Image processing

### Environment Variables
- `OPENAI_API_KEY`: Required for LLM and web search functionality

## Usage Example

```python
from pathlib import Path
from langchain_openai import ChatOpenAI
from openai import OpenAI
from nodes.extract_component_data_node import ExtractComponentDataNode

# Initialize
project_dir = Path("path/to/project")
llm_json = ChatOpenAI(model="gpt-4o-mini", temperature=0)
openai_client = OpenAI()

# Create node
node = ExtractComponentDataNode(
    project_dir=project_dir,
    llm_json=llm_json,
    openai_client=openai_client
)

# Extract data
result = node.execute(component_info={
    "ref_id": "J1",
    "manufacturer": "Omron Electronics",
    "part_number": "XG8T-0831"
})

print(f"Pin Diameter: {result['pin_diameter']} mm")
print(f"Width: {result['width']} mm")
print(f"Length: {result['length']} mm")
```

## Future Improvements

1. **Caching**: Cache datasheet downloads and extraction results
2. **Parallel Execution**: Run both workflows in parallel for faster results
3. **Enhanced Vision**: Use multiple GPT-4o calls for different image types
4. **Datasheet Database**: Build a local database of previously found datasheets
5. **Confidence Scores**: Add confidence metrics to extracted values
6. **Interactive Mode**: Allow user confirmation/correction of extracted values
