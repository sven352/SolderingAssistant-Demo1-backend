"""
Unit tests for ExtractHoleDiametersNode
"""
import sys
from pathlib import Path

# Add parent directory to path so we can import nodes
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from unittest.mock import MagicMock, patch
from nodes.extract_hole_diameters_node import ExtractHoleDiametersNode


class TestExtractHoleDiametersNode:
    """Test suite for ExtractHoleDiametersNode"""
    
    def test_initialization(self, sample_project_dir, mock_llm_json):
        """Test node initialization"""
        node = ExtractHoleDiametersNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json
        )
        
        assert node.node_name == "ExtractHoleDiameters"
        assert node.project_dir == sample_project_dir
        assert node.llm_json == mock_llm_json
    
    def test_execute_with_mock_llm(self, sample_project_dir, mock_llm_json, tmp_path):
        """Test execute method with mocked LLM response"""
        # Create a mock drill diameters file (.DRR)
        drill_file = tmp_path / "drill.DRR"
        drill_content = """
        Drill Report
        Tool  Diameter (mm)  Diameter (inch)  Count
        T1    0.7            0.0276           4
        T2    1.1            0.0433           8
        T3    2.4            0.0945           1
        """
        drill_file.write_text(drill_content)
        
        expected_diameters = {
            'T1': 0.7,
            'T2': 1.1,
            'T3': 2.4
        }
        
        # Mock the entire chain
        with patch('nodes.extract_hole_diameters_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_hole_diameters_node.PromptTemplate') as mock_prompt_class:
            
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
            mock_final_chain.invoke.return_value = {'diameters': expected_diameters}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractHoleDiametersNode(
                project_dir=tmp_path,
                llm_json=mock_llm_json
            )
            
            result = node.execute(drill_diameters_file="drill.DRR")
            
            assert result == expected_diameters
            assert 'T1' in result
            assert result['T1'] == 0.7
            assert 'T2' in result
            assert result['T2'] == 1.1
            assert 'T3' in result
            assert result['T3'] == 2.4
    
    def test_execute_with_real_project(self, real_project_dir, mock_llm_json):
        """Test execute method with real PCB project files"""
        # Mock the entire chain
        with patch('nodes.extract_hole_diameters_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_hole_diameters_node.PromptTemplate') as mock_prompt_class:
            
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
            
            # Create final chain - returns realistic diameters
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {
                'diameters': {'T1': 0.7, 'T2': 1.1, 'T3': 2.4}
            }
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractHoleDiametersNode(
                project_dir=real_project_dir,
                llm_json=mock_llm_json
            )
            
            result = node.execute(drill_diameters_file="2512_008_02_Pogo_Pin.DRR")
            
            assert isinstance(result, dict)
            assert len(result) > 0
            # Check that all values are positive floats
            for tool_id, diameter in result.items():
                assert isinstance(tool_id, str)
                assert tool_id.startswith('T')
                assert isinstance(diameter, (int, float))
                assert diameter > 0
                assert diameter < 10  # Reasonable drill diameter range in mm
    
    def test_validate_path(self, sample_project_dir, mock_llm_json):
        """Test path validation"""
        node = ExtractHoleDiametersNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json
        )
        
        # Should not raise for valid directory
        node.validate_path(sample_project_dir, is_file=False)
        
        # Should raise for non-existent path
        with pytest.raises(FileNotFoundError):
            node.validate_path(Path("/nonexistent/path"), is_file=False)
    
    def test_file_not_found(self, sample_project_dir, mock_llm_json):
        """Test behavior when drill file doesn't exist"""
        node = ExtractHoleDiametersNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json
        )
        
        with pytest.raises(FileNotFoundError):
            node.execute(drill_diameters_file="nonexistent_file.DRR")
    
    def test_encoding_fallback(self, mock_llm_json, tmp_path):
        """Test that the node can handle different file encodings"""
        # Create a file with latin-1 encoding
        drill_file = tmp_path / "drill_latin1.DRR"
        content_with_special_chars = "Tool T1: 0.7mm ± 0.01"
        drill_file.write_bytes(content_with_special_chars.encode('latin-1'))
        
        with patch('nodes.extract_hole_diameters_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_hole_diameters_node.PromptTemplate') as mock_prompt_class:
            
            # Setup mocks
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {'diameters': {'T1': 0.7}}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractHoleDiametersNode(
                project_dir=tmp_path,
                llm_json=mock_llm_json
            )
            
            # Should succeed despite latin-1 encoding
            result = node.execute(drill_diameters_file="drill_latin1.DRR")
            assert result == {'T1': 0.7}
    
    def test_empty_result(self, mock_llm_json, tmp_path):
        """Test behavior when no diameters are found"""
        # Create a drill file with no tool definitions
        drill_file = tmp_path / "empty_drill.DRR"
        drill_file.write_text("No tool definitions here")
        
        with patch('nodes.extract_hole_diameters_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_hole_diameters_node.PromptTemplate') as mock_prompt_class:
            
            # Setup mocks
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {'diameters': {}}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractHoleDiametersNode(
                project_dir=tmp_path,
                llm_json=mock_llm_json
            )
            
            result = node.execute(drill_diameters_file="empty_drill.DRR")
            assert result == {}
            assert isinstance(result, dict)
