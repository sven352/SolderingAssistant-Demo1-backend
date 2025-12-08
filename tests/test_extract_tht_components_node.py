"""
Unit tests for ExtractTHTComponentsNode
"""
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch
from nodes.extract_tht_components_node import ExtractTHTComponentsNode


class TestExtractTHTComponentsNode:
    """Test suite for ExtractTHTComponentsNode"""
    
    def test_initialization(self, sample_project_dir, mock_llm_json):
        """Test node initialization"""
        node = ExtractTHTComponentsNode(
            project_dir=sample_project_dir,
            llm_json=mock_llm_json
        )
        
        assert node.node_name == "ExtractTHTComponents"
        assert node.project_dir == sample_project_dir
    
    def test_execute_with_csv(self, sample_project_dir, mock_llm_json):
        """Test execute with CSV BOM file"""
        # Mock LLM response
        mock_chain = MagicMock()
        mock_chain.invoke.return_value = {
            'tht_components': [
                {
                    'ref_id': 'J1',
                    'manufacturer_name': 'Molex',
                    'manufacturer_part_number': '53261-0271'
                },
                {
                    'ref_id': 'J2',
                    'manufacturer_name': 'TE Connectivity',
                    'manufacturer_part_number': '1-84953-0'
                }
            ]
        }
        
        with patch('nodes.extract_tht_components_node.PromptTemplate') as mock_prompt:
            mock_prompt.return_value.__or__ = lambda self, other: mock_chain
            
            node = ExtractTHTComponentsNode(
                project_dir=sample_project_dir,
                llm_json=mock_llm_json
            )
            
            result = node.execute(bom_file='BOM.csv')
            
            assert isinstance(result, list)
            assert len(result) == 2
            assert result[0]['ref_id'] == 'J1'
            assert result[0]['manufacturer_name'] == 'Molex'
    
    def test_call_with_logging(self, sample_project_dir, mock_llm_json):
        """Test that __call__ properly logs"""
        mock_chain = MagicMock()
        mock_chain.invoke.return_value = {
            'tht_components': [
                {'ref_id': 'J1', 'manufacturer_name': 'Molex', 'manufacturer_part_number': '53261-0271'}
            ]
        }
        
        with patch('nodes.extract_tht_components_node.PromptTemplate') as mock_prompt:
            mock_prompt.return_value.__or__ = lambda self, other: mock_chain
            
            node = ExtractTHTComponentsNode(
                project_dir=sample_project_dir,
                llm_json=mock_llm_json
            )
            
            # Call with logging
            result = node(bom_file='BOM.csv')
            
            assert result is not None
            assert isinstance(result, list)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
