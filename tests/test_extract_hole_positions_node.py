"""
Unit tests for ExtractHolePositionsNode
"""
import sys
from pathlib import Path

# Add parent directory to path so we can import nodes
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from unittest.mock import MagicMock, patch
from nodes.extract_hole_positions_node import ExtractHolePositionsNode
from models import Hole


class TestExtractHolePositionsNode:
    """Test suite for ExtractHolePositionsNode"""
    
    def test_initialization(self, sample_project_dir, mock_llm_json):
        """Test node initialization"""
        layer_thickness = 1.6
        node = ExtractHolePositionsNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json,
            layer_thickness=layer_thickness
        )
        
        assert node.node_name == "ExtractHolePositions"
        assert node.project_dir == sample_project_dir
        assert node.llm_json == mock_llm_json
        assert node.layer_thickness == layer_thickness
    
    def test_execute_with_mock_llm(self, sample_project_dir, mock_llm_json, tmp_path):
        """Test execute method with mocked LLM response"""
        # Create a mock drill positions file (Excellon format)
        drill_file = tmp_path / "drill.TXT"
        drill_content = """
M48
;Layer_Color=9474304
;FILE_FORMAT=4:4
METRIC,LZ
;TYPE=PLATED
T01F00S00C0.7000
T02F00S00C1.1000
%
X-00037515Y-00053875T01
X-00046744Y-00036132T01
X00006315Y-00039661T02
X-00005406Y-00017128T02
M30
        """
        drill_file.write_text(drill_content)
        
        diameters = {'T01': 0.7, 'T02': 1.1}
        layer_thickness = 1.588
        
        # Expected holes data from LLM
        holes_response = [
            {'tool_id': 'T01', 'x': -3.7515, 'y': -5.3875},
            {'tool_id': 'T01', 'x': -4.6744, 'y': -3.6132},
            {'tool_id': 'T02', 'x': 0.6315, 'y': -3.9661},
            {'tool_id': 'T02', 'x': -0.5406, 'y': -1.7128}
        ]
        
        # Mock the entire chain
        with patch('nodes.extract_hole_positions_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_hole_positions_node.PromptTemplate') as mock_prompt_class:
            
            # Setup parser mock
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            # Setup prompt mock with chainable | operator
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            # Create intermediate chain (prompt | llm)
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            # Create final chain (prompt | llm | parser) that returns expected result
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {'holes': holes_response}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractHolePositionsNode(
                project_dir=tmp_path,
                llm_json=mock_llm_json,
                layer_thickness=layer_thickness
            )
            
            result = node.execute(
                drill_positions_file="drill.TXT",
                diameters=diameters
            )
            
            assert isinstance(result, list)
            assert len(result) == 4
            
            # Check first hole
            assert isinstance(result[0], Hole)
            assert result[0].x == -3.7515
            assert result[0].y == -5.3875
            assert result[0].diameter == 0.7  # From T01
            assert result[0].depth == layer_thickness
            
            # Check hole with different tool
            assert result[2].x == 0.6315
            assert result[2].y == -3.9661
            assert result[2].diameter == 1.1  # From T02
            assert result[2].depth == layer_thickness
    
    def test_execute_with_real_project(self, real_project_dir, mock_llm_json):
        """Test execute method with real PCB project files"""
        diameters = {'T1': 0.7, 'T2': 1.1, 'T3': 2.4}
        layer_thickness = 1.588
        
        # Mock the entire chain
        with patch('nodes.extract_hole_positions_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_hole_positions_node.PromptTemplate') as mock_prompt_class:
            
            # Setup parser mock
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            # Setup prompt mock with chainable | operator
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            # Create intermediate chain (prompt | llm)
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            # Create final chain - returns realistic hole positions
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {
                'holes': [
                    {'tool_id': 'T01', 'x': -3.7515, 'y': -5.3875},
                    {'tool_id': 'T01', 'x': -4.6744, 'y': -3.6132},
                    {'tool_id': 'T02', 'x': 0.6315, 'y': -3.9661},
                    {'tool_id': 'T02', 'x': -0.5406, 'y': -1.7128},
                    {'tool_id': 'T03', 'x': -10.4588, 'y': -5.4946}
                ]
            }
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractHolePositionsNode(
                project_dir=real_project_dir,
                llm_json=mock_llm_json,
                layer_thickness=layer_thickness
            )
            
            result = node.execute(
                drill_positions_file="2512_008_02_Pogo_Pin.TXT",
                diameters=diameters
            )
            
            assert isinstance(result, list)
            assert len(result) > 0
            
            # Check that all are Hole objects with correct properties
            for hole in result:
                assert isinstance(hole, Hole)
                assert isinstance(hole.x, (int, float))
                assert isinstance(hole.y, (int, float))
                assert isinstance(hole.diameter, (int, float))
                assert hole.diameter > 0
                assert hole.diameter < 10  # Reasonable range
                assert hole.depth == layer_thickness
    
    def test_default_diameter_fallback(self, mock_llm_json, tmp_path):
        """Test that node uses default diameter when tool_id not found in diameters dict"""
        drill_file = tmp_path / "drill.TXT"
        drill_file.write_text("M48\nT01C0.7\nX1000Y2000T01\nM30")
        
        layer_thickness = 1.6
        diameters = {}  # Empty diameters dict
        
        holes_response = [
            {'tool_id': 'T01', 'x': 1.0, 'y': 2.0}
        ]
        
        with patch('nodes.extract_hole_positions_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_hole_positions_node.PromptTemplate') as mock_prompt_class:
            
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {'holes': holes_response}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractHolePositionsNode(
                project_dir=tmp_path,
                llm_json=mock_llm_json,
                layer_thickness=layer_thickness
            )
            
            result = node.execute(
                drill_positions_file="drill.TXT",
                diameters=diameters
            )
            
            # Should use default diameter of 0.7
            assert result[0].diameter == 0.7
    
    def test_validate_path(self, sample_project_dir, mock_llm_json):
        """Test path validation"""
        node = ExtractHolePositionsNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json,
            layer_thickness=1.6
        )
        
        # Should not raise for valid directory
        node.validate_path(sample_project_dir, is_file=False)
        
        # Should raise for non-existent path
        with pytest.raises(FileNotFoundError):
            node.validate_path(Path("/nonexistent/path"), is_file=False)
    
    def test_file_not_found(self, sample_project_dir, mock_llm_json):
        """Test behavior when drill file doesn't exist"""
        node = ExtractHolePositionsNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json,
            layer_thickness=1.6
        )
        
        with pytest.raises(FileNotFoundError):
            node.execute(
                drill_positions_file="nonexistent_file.TXT",
                diameters={'T1': 0.7}
            )
    
    def test_encoding_fallback(self, mock_llm_json, tmp_path):
        """Test that the node can handle different file encodings"""
        drill_file = tmp_path / "drill_latin1.TXT"
        content_with_special_chars = "M48\nT01C0.7\n;Comment with special char: ±\nX1000Y2000T01\nM30"
        drill_file.write_bytes(content_with_special_chars.encode('latin-1'))
        
        layer_thickness = 1.6
        diameters = {'T01': 0.7}
        
        holes_response = [
            {'tool_id': 'T01', 'x': 1.0, 'y': 2.0}
        ]
        
        with patch('nodes.extract_hole_positions_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_hole_positions_node.PromptTemplate') as mock_prompt_class:
            
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {'holes': holes_response}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractHolePositionsNode(
                project_dir=tmp_path,
                llm_json=mock_llm_json,
                layer_thickness=layer_thickness
            )
            
            result = node.execute(
                drill_positions_file="drill_latin1.TXT",
                diameters=diameters
            )
            
            assert len(result) == 1
            assert result[0].x == 1.0
            assert result[0].y == 2.0
    
    def test_empty_holes_list(self, mock_llm_json, tmp_path):
        """Test behavior when no holes are found"""
        drill_file = tmp_path / "empty_drill.TXT"
        drill_file.write_text("M48\nM30")
        
        layer_thickness = 1.6
        diameters = {'T1': 0.7}
        
        with patch('nodes.extract_hole_positions_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_hole_positions_node.PromptTemplate') as mock_prompt_class:
            
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {'holes': []}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractHolePositionsNode(
                project_dir=tmp_path,
                llm_json=mock_llm_json,
                layer_thickness=layer_thickness
            )
            
            result = node.execute(
                drill_positions_file="empty_drill.TXT",
                diameters=diameters
            )
            
            assert result == []
            assert isinstance(result, list)
