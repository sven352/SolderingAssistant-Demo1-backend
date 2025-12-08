"""
Unit tests for IdentifyRelevantFilesNode
"""
import sys
from pathlib import Path

# Add parent directory to path so we can import nodes
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from unittest.mock import MagicMock, patch
from nodes.identify_relevant_files_node import IdentifyRelevantFilesNode


class TestIdentifyRelevantFilesNode:
    """Test suite for IdentifyRelevantFilesNode"""
    
    def test_initialization(self, sample_project_dir, mock_llm_json):
        """Test node initialization"""
        node = IdentifyRelevantFilesNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json
        )
        
        assert node.node_name == "IdentifyRelevantFiles"
        assert node.project_dir == sample_project_dir
        assert node.llm_json == mock_llm_json
    
    def test_execute_with_mock_llm(self, sample_project_dir, mock_llm_json):
        """Test execute method with mocked LLM response"""
        # Mock the parser to return the expected result
        expected_result = {
            'bom': 'BOM.csv',
            'pick_and_place': 'pick_place.csv',
            'layer_stack': 'stackup.txt',
            'drill_diameters': 'drill.drr',
            'drill_positions': 'drill.txt'
        }
        
        # Mock the entire chain by patching at the point where it's invoked
        with patch('nodes.identify_relevant_files_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.identify_relevant_files_node.PromptTemplate') as mock_prompt_class:
            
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
            
            # Create final chain (prompt | llm | parser) that returns expected_result
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = expected_result
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = IdentifyRelevantFilesNode(
                project_dir=sample_project_dir,
                llm_json=mock_llm_json
            )
            
            result = node.execute()
            
            assert 'bom' in result
            assert 'pick_and_place' in result
            assert result['bom'] == 'BOM.csv'
    
    def test_validate_path(self, sample_project_dir, mock_llm_json):
        """Test path validation"""
        node = IdentifyRelevantFilesNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json
        )
        
        # Should not raise for valid directory
        node.validate_path(sample_project_dir)
        
        # Should not raise for valid file
        node.validate_path(sample_project_dir / 'BOM.csv', is_file=True)
        
        # Should raise for non-existent path
        with pytest.raises(FileNotFoundError):
            node.validate_path(sample_project_dir / 'nonexistent')
    
    def test_call_with_logging(self, sample_project_dir, mock_llm_json):
        """Test that __call__ logs input and output"""
        expected_result = {
            'bom': 'BOM.csv',
            'pick_and_place': 'pick_place.csv',
            'layer_stack': 'stackup.txt',
            'drill_diameters': 'drill.drr',
            'drill_positions': 'drill.txt'
        }
        
        with patch('nodes.identify_relevant_files_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.identify_relevant_files_node.PromptTemplate') as mock_prompt_class:
            
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = expected_result
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = IdentifyRelevantFilesNode(
                project_dir=sample_project_dir,
                llm_json=mock_llm_json
            )
            
            # Use __call__ which triggers logging
            result = node()
            
            assert result is not None
            assert isinstance(result, dict)
            assert 'bom' in result


class TestIdentifyRelevantFilesNodeWithRealProject:
    """Integration tests with real PCB project"""
    
    @pytest.mark.integration
    def test_with_real_project_mocked(self, real_project_dir, mock_llm_json):
        """Test with actual PCB project directory (mocked LLM)"""
        if real_project_dir is None:
            pytest.skip("Real project directory not available")
        
        # Mock response based on actual files in the project
        # Note: These files must exist or validation will fail
        expected_result = {
            'bom': '2512_008_02_Pogo_Pin.xlsx',
            'pick_and_place': 'Pick Place for 2512_008_02_Pogo_Pin.csv',
            'layer_stack': 'Layer Stack for 2512_008_02_Pogo_Pin.xls',
            'drill_diameters': '2512_008_02_Pogo_Pin.DRR',
            'drill_positions': '2512_008_02_Pogo_Pin.TXT'
        }
        
        with patch('nodes.identify_relevant_files_node.StructuredOutputParser') as mock_parser_class, \
             patch('nodes.identify_relevant_files_node.PromptTemplate') as mock_prompt_class:
            
            mock_parser = MagicMock()
            mock_parser_class.from_response_schemas.return_value = mock_parser
            mock_parser.get_format_instructions.return_value = "format instructions"
            
            mock_prompt = MagicMock()
            mock_prompt_class.return_value = mock_prompt
            
            mock_intermediate_chain = MagicMock()
            mock_prompt.__or__.return_value = mock_intermediate_chain
            
            mock_final_chain = MagicMock()
            mock_final_chain.invoke.return_value = expected_result
            mock_intermediate_chain.__or__.return_value = mock_final_chain
            
            node = IdentifyRelevantFilesNode(
                project_dir=real_project_dir,
                llm_json=mock_llm_json
            )
            
            result = node.execute()
            
            print(f"\nIdentified files in {real_project_dir.name}:")
            for key, value in result.items():
                print(f"  {key}: {value}")
            
            assert isinstance(result, dict)
            assert len(result) > 0


if __name__ == "__main__":
    # Run tests with pytest
    pytest.main([__file__, "-v", "-s"])
