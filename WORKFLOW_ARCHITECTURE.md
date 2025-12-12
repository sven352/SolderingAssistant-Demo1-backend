# Component Data Extraction Architecture

## Directory Structure
```
backend/nodes/
│
├── component_dimensions/          # Workflow 1: Component Dimensions
│   ├── __init__.py
│   ├── search_urls_node.py       # 🔍 Search for product pages
│   ├── scrape_attributes_node.py # 📄 Extract product specs
│   ├── infer_dimensions_node.py  # 📐 Calculate width/length
│   └── dimension_workflow.py     # 🔄 Orchestrate dimension nodes
│
├── pin_diameter/                  # Workflow 2: Pin Diameter
│   ├── __init__.py
│   ├── start_node.py             # 🎬 Initialize workflow
│   ├── generate_query_node.py    # 📝 Create search query
│   ├── web_search_node.py        # 🌐 Search for datasheets
│   ├── analyze_links_node.py     # 🔗 Categorize URLs
│   ├── scrape_page_node.py       # 🕷️ Extract PDF links
│   ├── scrape_pdf_node.py        # 📥 Download & validate PDF
│   ├── extract_data_node.py      # 🔬 Extract pin diameter
│   └── pin_diameter_workflow.py  # 🔄 Orchestrate pin nodes
│
└── extract_component_data_node.py # 🎯 Main orchestrator
```

## Workflow Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│         ExtractComponentDataNode (Orchestrator)             │
│                                                             │
│  Input: {ref_id, manufacturer, part_number}                 │
│  Output: {pin_diameter, width, length, datasheet_url}       │
└─────────────────────────────────────────────────────────────┘
                            │
                            ├──────────────┬──────────────┐
                            │              │              │
                            ▼              ▼              ▼
        ┌──────────────────────────┐  ┌────────────────────────┐
        │  Dimension Workflow      │  │  Pin Diameter Workflow │
        │  (Parallel Execution)    │  │  (Parallel Execution)  │
        └──────────────────────────┘  └────────────────────────┘


═══════════════════════════════════════════════════════════════
WORKFLOW 1: Component Dimensions (Width & Length)
═══════════════════════════════════════════════════════════════

Input: manufacturer, part_number

    ┌──────────────────┐
    │ SearchUrlsNode   │
    │                  │
    │ • Web search     │
    │ • Find product   │
    │   pages          │
    └────────┬─────────┘
             │
             │ candidate_urls[]
             │
             ▼
    ┌──────────────────┐
    │ScrapeAttributes  │
    │      Node        │
    │                  │
    │ • Visit 1st URL  │
    │ • Extract specs  │
    │ • Parse tables   │
    └────────┬─────────┘
             │
             │ attributes{}
             │
             ▼
    ┌──────────────────┐
    │InferDimensions   │
    │      Node        │
    │                  │
    │ • Analyze specs  │
    │ • Calculate dims │
    │ • Add defaults   │
    └────────┬─────────┘
             │
             ▼
    Output: {width, length, explanations}


═══════════════════════════════════════════════════════════════
WORKFLOW 2: Pin Diameter (from Datasheet)
═══════════════════════════════════════════════════════════════

Input: ref_id, manufacturer, part_number

    ┌──────────────────┐
    │   StartNode      │
    │                  │
    │ • Init state     │
    │ • Set defaults   │
    └────────┬─────────┘
             │
             ▼
    ┌──────────────────┐
    │GenerateQueryNode │ ◄─────┐
    │                  │       │ Retry Loop
    │ • Create query   │       │ (max 2 times)
    │ • Refine if fail │       │
    └────────┬─────────┘       │
             │                 │
             ▼                 │
    ┌──────────────────┐       │
    │ WebSearchNode    │       │
    │                  │       │
    │ • Search web     │       │
    │ • Get results    │       │
    └────────┬─────────┘       │
             │                 │
             ▼                 │
    ┌──────────────────┐       │
    │AnalyzeLinksNode  │       │
    │                  │       │
    │ • Filter PDFs    │       │
    │ • Find pages     │       │
    └────────┬─────────┘       │
             │                 │
             ├─────────┐       │
             │         │       │
             ▼         ▼       │
    ┌─────────────┐ ┌──────────────┐
    │ScrapePageNod│ │Has PDF URLs? │
    │             │ │              │
    │• Visit pages│ │Skip if PDFs  │
    │• Find PDFs  │ │found         │
    └──────┬──────┘ └──────┬───────┘
           │               │
           └───────┬───────┘
                   │
                   ▼
          ┌──────────────────┐
          │  ScrapePdfNode   │
          │                  │
          │ • Download PDF   │
          │ • Extract text   │
          │ • Extract images │
          │ • Validate       │
          └────────┬─────────────┘
                   │
                   ▼
          ┌──────────────────────────┐
          │ PinDiameterFromImageNode │
          │                          │
          │ • Analyze images         │ (GPT-4o Vision)
          │ • Parse text             │ (GPT-4o)
          │ • Regex search           │
          └────────┬─────────────────┘
                   │
                   ├────────────> Success? ─No─> Retry ┘
                   │                  │
                   │                 Yes
                   ▼                  │
                 Output: {pin_diameter, pdf_url, feedback}


═══════════════════════════════════════════════════════════════
Data Flow Summary
═══════════════════════════════════════════════════════════════

Component Info
    │
    ├─> Dimension Workflow ──> width, length
    │
    └─> Pin Diameter Workflow ──> pin_diameter, pdf_url
             │
             └─> Combined Results
                     │
                     ▼
                 Final Output:
                 {
                   pin_diameter: float,
                   width: float,
                   length: float,
                   datasheet_url: string | null
                 }


═══════════════════════════════════════════════════════════════
Model Usage
═══════════════════════════════════════════════════════════════

gpt-4o-mini (Standard Text Processing)
├── SearchUrlsNode
├── ScrapeAttributesNode
├── InferDimensionsNode
├── GenerateQueryNode
├── WebSearchNode
└── PinDiameterFromImageNode (text only)

gpt-4o (Vision-Enabled)
└── PinDiameterFromImageNode (image analysis)


═══════════════════════════════════════════════════════════════
Error Handling & Defaults
═══════════════════════════════════════════════════════════════

Default Values (used when extraction fails):
├── pin_diameter: 0.5 mm
├── width: 5.0 mm
└── length: 5.0 mm

Retry Logic:
├── Max retries: 2
├── Retry on: No results, invalid PDF, extraction failure
└── Feedback: Stored for query refinement


═══════════════════════════════════════════════════════════════
Testing
═══════════════════════════════════════════════════════════════

manual_test_extract_component_data_node.py
└── Tests full workflow with real component:
    Omron Electronics XG8T-0831
