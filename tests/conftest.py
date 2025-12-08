"""
Test suite for individual nodes in the THT Solder Calculator
"""
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
import logging
from unittest.mock import Mock, MagicMock, patch
from langchain_openai import ChatOpenAI
from openai import OpenAI

# Configure logging for tests
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Test fixtures - reusable components
@pytest.fixture
def sample_project_dir(tmp_path):
    """Create a temporary project directory with sample files"""
    project_dir = tmp_path / "test_project"
    project_dir.mkdir()
    
    # Create sample BOM file
    bom_file = project_dir / "BOM.csv"
    bom_file.write_text("""Reference,Manufacturer,Part Number,Type
J1,Molex,53261-0271,THT
R1,Yageo,CFR-25JB-52-100R,SMD
J2,TE Connectivity,1-84953-0,THT
""")
    
    # Create sample pick and place file
    pnp_file = project_dir / "pick_place.csv"
    pnp_file.write_text("""Designator,Center-X(mm),Center-Y(mm),Layer
J1,10.5,20.3,Top
R1,15.2,25.8,Top
J2,30.1,40.5,Top
""")
    
    # Create sample layer stack file
    layer_file = project_dir / "stackup.txt"
    layer_file.write_text("""Layer Stack:
Solder Mask: 0.8 mil
Copper Layer 1: 1.4 mil
Core: 59.0 mil
Copper Layer 2: 1.4 mil
Solder Mask: 0.8 mil
Total: 63.4 mil
""")
    
    # Create sample drill diameters file
    drill_dia = project_dir / "drill.drr"
    drill_dia.write_text("""Drill Report
T1 0.7mm (28mil)
T2 1.0mm (39mil)
T3 1.2mm (47mil)
""")
    
    # Create sample drill positions file
    drill_pos = project_dir / "drill.txt"
    drill_pos.write_text("""M48
METRIC
T01C0.7
T02C1.0
%
X-00037515Y-00053875T01
X00105000Y00203000T01
X00301000Y00405000T02
%
""")
    
    return project_dir


@pytest.fixture
def mock_llm_json():
    """Mock LLM for JSON responses"""
    return MagicMock(spec=ChatOpenAI)


@pytest.fixture
def mock_openai_client():
    """Mock OpenAI client"""
    return MagicMock(spec=OpenAI)


@pytest.fixture
def temp_dir(tmp_path):
    """Temporary directory for datasheets"""
    temp = tmp_path / "temp"
    temp.mkdir()
    return temp


@pytest.fixture
def real_project_dir():
    """Real PCB project directory for integration testing"""
    project_path = Path(r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01")
    if project_path.exists():
        return project_path
    else:
        pytest.skip(f"Real project directory not found: {project_path}")
        return None
