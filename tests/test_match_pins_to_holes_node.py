"""
Unit tests for MatchPinsToHolesNode
"""
import pytest
from nodes.match_pins_to_holes_node import MatchPinsToHolesNode
from models import THTComponent, Hole


class TestMatchPinsToHolesNode:
    """Test suite for MatchPinsToHolesNode"""
    
    def test_initialization(self):
        """Test node initialization"""
        node = MatchPinsToHolesNode(default_pin_factor=0.7)
        
        assert node.node_name == "MatchPinsToHoles"
        assert node.default_pin_factor == 0.7
    
    def test_execute_with_matching_holes(self):
        """Test matching pins to holes within component bounds"""
        node = MatchPinsToHolesNode()
        
        # Create test component
        component = THTComponent(
            ref_id='J1',
            center_x=10.0,
            center_y=20.0,
            width=5.0,
            length=10.0,
            pins=[{'diameter': 0.5}]
        )
        
        # Create holes - one inside, one outside component bounds
        hole_inside = Hole(x=11.0, y=21.0, diameter=0.7, depth=1.6)
        hole_outside = Hole(x=50.0, y=50.0, diameter=0.7, depth=1.6)
        
        holes = [hole_inside, hole_outside]
        
        result = node.execute(tht_components=[component], holes=holes)
        
        # Should only match the hole inside component bounds
        assert len(result) == 1
        assert result[0]['component_id'] == 'J1'
        assert result[0]['hole_x'] == 11.0
        assert result[0]['hole_y'] == 21.0
    
    def test_execute_with_no_matches(self):
        """Test when no holes are within component bounds"""
        node = MatchPinsToHolesNode()
        
        component = THTComponent(
            ref_id='J1',
            center_x=10.0,
            center_y=20.0,
            width=5.0,
            length=10.0,
            pins=[{'diameter': 0.5}]
        )
        
        # Hole far outside component
        hole = Hole(x=100.0, y=100.0, diameter=0.7, depth=1.6)
        
        result = node.execute(tht_components=[component], holes=[hole])
        
        assert len(result) == 0
    
    def test_call_with_logging(self):
        """Test that __call__ properly logs"""
        node = MatchPinsToHolesNode()
        
        component = THTComponent(
            ref_id='J1',
            center_x=10.0,
            center_y=20.0,
            width=5.0,
            length=10.0,
            pins=[{'diameter': 0.5}]
        )
        
        hole = Hole(x=11.0, y=21.0, diameter=0.7, depth=1.6)
        
        # Call with logging
        result = node(tht_components=[component], holes=[hole])
        
        assert result is not None
        assert isinstance(result, list)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
