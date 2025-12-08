"""
Unit tests for IdentifyRelevantFilesNode
"""
import pytest
from pathlib import Path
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
        # Mock the LLM chain response
        mock_chain = MagicMock()
        mock_chain.invoke.return_value = {
            'bom': 'BOM.csv',
            'pick_and_place': 'pick_place.csv',
            'layer_stack': 'stackup.txt',
            'drill_diameters': 'drill.drr',
            'drill_positions': 'drill.txt'
        }
        
        # Mock the chain creation
        with patch('nodes.identify_relevant_files_node.PromptTemplate') as mock_prompt:
            mock_prompt.return_value.__or__ = lambda self, other: mock_chain
            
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
        mock_chain = MagicMock()
        mock_chain.invoke.return_value = {
            'bom': 'BOM.csv',
            'pick_and_place': 'pick_place.csv',
            'layer_stack': 'stackup.txt',
            'drill_diameters': 'drill.drr',
            'drill_positions': 'drill.txt'
        }
        
        with patch('nodes.identify_relevant_files_node.PromptTemplate') as mock_prompt:
            mock_prompt.return_value.__or__ = lambda self, other: mock_chain
            
            node = IdentifyRelevantFilesNode(
                project_dir=sample_project_dir,
                llm_json=mock_llm_json
            )
            
            # Use __call__ which triggers logging
            result = node()
            
            assert result is not None
            assert isinstance(result, dict)


if __name__ == "__main__":
    # Run tests with pytest
    pytest.main([__file__, "-v", "-s"])
