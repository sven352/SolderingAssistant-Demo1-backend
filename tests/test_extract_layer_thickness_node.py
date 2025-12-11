"""
Unit tests for ExtractLayerThicknessNode
"""
import sys
from pathlib import Path

# Add parent directory to path so we can import nodes
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from unittest.mock import MagicMock, patch
from nodes.extract_layer_thickness_node import ExtractLayerThicknessNode


class TestExtractLayerThicknessNode:
    """Test suite for ExtractLayerThicknessNode"""
    
    def test_initialization(self, sample_project_dir, mock_llm_json):
        """Test node initialization"""
        node = ExtractLayerThicknessNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json
        )
        
        assert node.node_name == "ExtractLayerThickness"
        assert node.project_dir == sample_project_dir
        assert node.llm_json == mock_llm_json
    
    def test_execute_with_mock_llm(self, sample_project_dir, mock_llm_json, tmp_path):
        """Test execute method with mocked LLM response"""
        # Create a mock layer stack file
        layer_stack_file = tmp_path / "layer_stack.txt"
        layer_stack_content = """
        Layer Stack Configuration
        Top Solder Mask: 0.5 mil
        Top Copper: 1.4 mil
        Dielectric: 62 mil
        Bottom Copper: 1.4 mil
        Bottom Solder Mask: 0.5 mil
        Total: 65.8 mil (1.67 mm)
        """
        layer_stack_file.write_text(layer_stack_content)
        
        expected_thickness = 1.67
        
        # Mock the entire chain
        with patch('nodes.extract_layer_thickness_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_layer_thickness_node.PromptTemplate') as mock_prompt_class:
            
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
            mock_final_chain.invoke.return_value = {'thickness_mm': expected_thickness}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractLayerThicknessNode(
                project_dir=tmp_path,
                llm_json=mock_llm_json
            )
            
            result = node.execute(layer_stack_file="layer_stack.txt")
            
            assert result == expected_thickness
            assert isinstance(result, float)
    
    def test_execute_with_real_project(self, real_project_dir, mock_llm_json):
        """Test execute method with real PCB project files"""
        # Mock the entire chain
        with patch('nodes.extract_layer_thickness_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_layer_thickness_node.PromptTemplate') as mock_prompt_class:
            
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
            
            # Create final chain - returns realistic thickness
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {'thickness_mm': 1.588}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractLayerThicknessNode(
                project_dir=real_project_dir,
                llm_json=mock_llm_json
            )
            
            result = node.execute(layer_stack_file="Layer Stack for 2512_008_02_Pogo_Pin.xls")
            
            assert isinstance(result, float)
            assert result > 0
            assert result < 10  # Reasonable PCB thickness range
    
    def test_validate_path(self, sample_project_dir, mock_llm_json):
        """Test path validation"""
        node = ExtractLayerThicknessNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json
        )
        
        # Should not raise for valid directory
        node.validate_path(sample_project_dir, is_file=False)
        
        # Should raise for non-existent path
        with pytest.raises(FileNotFoundError):
            node.validate_path(Path("/nonexistent/path"), is_file=False)
    
    def test_file_not_found(self, sample_project_dir, mock_llm_json):
        """Test behavior when layer stack file doesn't exist"""
        node = ExtractLayerThicknessNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json
        )
        
        with pytest.raises(FileNotFoundError):
            node.execute(layer_stack_file="nonexistent_file.txt")
    
    def test_encoding_fallback(self, mock_llm_json, tmp_path):
        """Test that the node can handle different file encodings"""
        # Create a file with latin-1 encoding
        layer_stack_file = tmp_path / "layer_stack_latin1.txt"
        content_with_special_chars = "Layer thickness: 1.5 mm ± 0.1"
        layer_stack_file.write_bytes(content_with_special_chars.encode('latin-1'))
        
        with patch('nodes.extract_layer_thickness_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.extract_layer_thickness_node.PromptTemplate') as mock_prompt_class:
            
            # Setup mocks
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = {'thickness_mm': 1.5}
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = ExtractLayerThicknessNode(
                project_dir=tmp_path,
                llm_json=mock_llm_json
            )
            
            # Should succeed despite latin-1 encoding
            result = node.execute(layer_stack_file="layer_stack_latin1.txt")
            assert result == 1.5
