"""
Unit tests for CalculateSolderVolumeNode
"""
import pytest
from nodes.calculate_solder_volume_node import CalculateSolderVolumeNode


class TestCalculateSolderVolumeNode:
    """Test suite for CalculateSolderVolumeNode"""
    
    def test_initialization(self):
        """Test node initialization"""
        node = CalculateSolderVolumeNode()
        
        assert node.node_name == "CalculateSolderVolume"
    
    def test_execute_volume_calculation(self):
        """Test volume calculation logic"""
        node = CalculateSolderVolumeNode()
        
        # Test match data
        matches = [
            {
                'component_id': 'J1',
                'hole_x': 10.5,
                'hole_y': 20.3,
                'hole_diameter': 1.0,  # 1mm diameter
                'hole_depth': 1.6,      # 1.6mm depth
                'pin_diameter': 0.7     # 0.7mm diameter
            }
        ]
        
        result = node.execute(matches=matches)
        
        assert len(result) == 1
        assert result[0]['component_id'] == 'J1'
        assert result[0]['hole_x'] == 10.5
        assert result[0]['hole_y'] == 20.3
        
        # Calculate expected volume
        # hole_area = π * (0.5)^2 = 0.7854
        # pin_area = π * (0.35)^2 = 0.3848
        # volume = (0.7854 - 0.3848) * 1.6 ≈ 0.641
        assert result[0]['solder_volume_mm3'] > 0
        assert 0.6 < result[0]['solder_volume_mm3'] < 0.7
    
    def test_execute_multiple_matches(self):
        """Test with multiple pin-hole matches"""
        node = CalculateSolderVolumeNode()
        
        matches = [
            {
                'component_id': 'J1',
                'hole_x': 10.5,
                'hole_y': 20.3,
                'hole_diameter': 1.0,
                'hole_depth': 1.6,
                'pin_diameter': 0.7
            },
            {
                'component_id': 'J2',
                'hole_x': 30.1,
                'hole_y': 40.5,
                'hole_diameter': 1.2,
                'hole_depth': 1.6,
                'pin_diameter': 0.8
            }
        ]
        
        result = node.execute(matches=matches)
        
        assert len(result) == 2
        assert all(r['solder_volume_mm3'] > 0 for r in result)
    
    def test_call_with_logging(self):
        """Test that __call__ properly logs"""
        node = CalculateSolderVolumeNode()
        
        matches = [
            {
                'component_id': 'J1',
                'hole_x': 10.5,
                'hole_y': 20.3,
                'hole_diameter': 1.0,
                'hole_depth': 1.6,
                'pin_diameter': 0.7
            }
        ]
        
        # Call with logging
        result = node(matches=matches)
        
        assert result is not None
        assert isinstance(result, list)
        assert len(result) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
