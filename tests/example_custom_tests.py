"""
Example: How to create your own node test

This file demonstrates how to write custom tests for your nodes.
Copy this template and modify for your needs.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import logging
from nodes import MatchPinsToHolesNode, CalculateSolderVolumeNode
from models import THTComponent, Hole

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def example_1_simple_node_test():
    """
    Example 1: Testing a simple node with custom data
    """
    print("\n" + "="*80)
    print("EXAMPLE 1: Simple Node Test")
    print("="*80)
    
    # Step 1: Create the node
    node = MatchPinsToHolesNode(default_pin_factor=0.7)
    
    # Step 2: Prepare your test data
    components = [
        THTComponent(
            ref_id='J1',
            center_x=10.0,
            center_y=20.0,
            width=5.0,
            length=10.0,
            pins=[{'diameter': 0.5}]
        )
    ]
    
    holes = [
        Hole(x=11.0, y=21.0, diameter=0.7, depth=1.6),  # Inside J1
        Hole(x=50.0, y=50.0, diameter=0.7, depth=1.6),  # Outside J1
    ]
    
    # Step 3: Call the node (automatic logging)
    matches = node(tht_components=components, holes=holes)
    
    # Step 4: Verify results
    print(f"\n✅ Test passed! Found {len(matches)} matches")
    assert len(matches) == 1, "Expected 1 match"
    assert matches[0]['component_id'] == 'J1'
    print(f"   Component: {matches[0]['component_id']}")
    print(f"   Position: ({matches[0]['hole_x']}, {matches[0]['hole_y']})")


def example_2_chained_nodes():
    """
    Example 2: Testing multiple nodes in sequence
    """
    print("\n" + "="*80)
    print("EXAMPLE 2: Chained Node Test")
    print("="*80)
    
    # Step 1: Set up test data
    components = [
        THTComponent(
            ref_id='J1',
            center_x=10.0,
            center_y=20.0,
            width=5.0,
            length=10.0,
            pins=[{'diameter': 0.5}]
        )
    ]
    
    holes = [
        Hole(x=11.0, y=21.0, diameter=0.7, depth=1.6),
    ]
    
    # Step 2: Run first node - match pins to holes
    match_node = MatchPinsToHolesNode()
    matches = match_node(tht_components=components, holes=holes)
    
    print(f"\n➡️  Step 1 complete: {len(matches)} matches found")
    
    # Step 3: Run second node - calculate volumes
    volume_node = CalculateSolderVolumeNode()
    results = volume_node(matches=matches)
    
    print(f"➡️  Step 2 complete: {len(results)} volumes calculated")
    
    # Step 4: Verify results
    assert len(results) == 1
    assert 'solder_volume_mm3' in results[0]
    print(f"\n✅ Test passed! Solder volume: {results[0]['solder_volume_mm3']:.4f} mm³")


def example_3_edge_cases():
    """
    Example 3: Testing edge cases
    """
    print("\n" + "="*80)
    print("EXAMPLE 3: Edge Case Testing")
    print("="*80)
    
    node = MatchPinsToHolesNode()
    
    # Test 1: Empty components
    print("\n🧪 Test 1: Empty components")
    matches = node(tht_components=[], holes=[])
    assert len(matches) == 0
    print("   ✅ Passed: Returns empty list")
    
    # Test 2: Component with no nearby holes
    print("\n🧪 Test 2: Component with no nearby holes")
    component = THTComponent(
        ref_id='J1',
        center_x=10.0,
        center_y=20.0,
        width=5.0,
        length=10.0,
        pins=[{'diameter': 0.5}]
    )
    hole = Hole(x=1000.0, y=1000.0, diameter=0.7, depth=1.6)
    matches = node(tht_components=[component], holes=[hole])
    assert len(matches) == 0
    print("   ✅ Passed: No matches found (as expected)")
    
    # Test 3: Multiple holes in one component
    print("\n🧪 Test 3: Multiple holes in one component")
    holes = [
        Hole(x=11.0, y=21.0, diameter=0.7, depth=1.6),
        Hole(x=10.5, y=20.5, diameter=0.7, depth=1.6),
        Hole(x=9.5, y=19.5, diameter=0.7, depth=1.6),
    ]
    matches = node(tht_components=[component], holes=holes)
    assert len(matches) == 3
    print(f"   ✅ Passed: Found {len(matches)} holes in component")


def example_4_performance_test():
    """
    Example 4: Performance/stress testing
    """
    print("\n" + "="*80)
    print("EXAMPLE 4: Performance Testing")
    print("="*80)
    
    import time
    
    # Create lots of components and holes
    components = [
        THTComponent(
            ref_id=f'J{i}',
            center_x=i * 10.0,
            center_y=i * 10.0,
            width=5.0,
            length=10.0,
            pins=[{'diameter': 0.5}]
        )
        for i in range(100)  # 100 components
    ]
    
    holes = [
        Hole(
            x=i * 10.0 + 1.0,
            y=i * 10.0 + 1.0,
            diameter=0.7,
            depth=1.6
        )
        for i in range(100)  # 100 holes
    ]
    
    node = MatchPinsToHolesNode()
    
    # Time the execution
    start = time.time()
    matches = node(tht_components=components, holes=holes)
    elapsed = time.time() - start
    
    print(f"\n📊 Performance Results:")
    print(f"   Components: {len(components)}")
    print(f"   Holes: {len(holes)}")
    print(f"   Matches: {len(matches)}")
    print(f"   Time: {elapsed:.4f} seconds")
    print(f"   Speed: {len(matches)/elapsed:.0f} matches/second")
    
    assert elapsed < 1.0, "Performance degraded!"
    print(f"\n✅ Test passed! Execution under 1 second")


def example_5_custom_assertions():
    """
    Example 5: Custom validation and assertions
    """
    print("\n" + "="*80)
    print("EXAMPLE 5: Custom Assertions")
    print("="*80)
    
    node = CalculateSolderVolumeNode()
    
    matches = [{
        'component_id': 'J1',
        'hole_x': 10.5,
        'hole_y': 20.3,
        'hole_diameter': 1.0,
        'hole_depth': 1.6,
        'pin_diameter': 0.7
    }]
    
    results = node(matches=matches)
    
    # Custom assertions
    print("\n🔍 Validating results...")
    
    # Check 1: Result structure
    assert isinstance(results, list), "Results should be a list"
    assert len(results) > 0, "Results should not be empty"
    print("   ✅ Structure valid")
    
    # Check 2: Required fields
    required_fields = ['component_id', 'hole_x', 'hole_y', 'solder_volume_mm3']
    for field in required_fields:
        assert field in results[0], f"Missing field: {field}"
    print("   ✅ All required fields present")
    
    # Check 3: Reasonable values
    volume = results[0]['solder_volume_mm3']
    assert volume > 0, "Volume should be positive"
    assert volume < 100, "Volume seems too large"
    print(f"   ✅ Volume is reasonable: {volume:.4f} mm³")
    
    # Check 4: Mathematical correctness
    hole_area = 3.14159 * (1.0 / 2) ** 2  # π * (d/2)²
    pin_area = 3.14159 * (0.7 / 2) ** 2
    expected_volume = (hole_area - pin_area) * 1.6
    
    assert abs(volume - expected_volume) < 0.01, "Volume calculation error"
    print(f"   ✅ Calculation matches expected: {expected_volume:.4f} mm³")


def main():
    """Run all examples"""
    print("\n" + "="*80)
    print("CUSTOM NODE TESTING EXAMPLES")
    print("="*80)
    
    try:
        example_1_simple_node_test()
        example_2_chained_nodes()
        example_3_edge_cases()
        example_4_performance_test()
        example_5_custom_assertions()
        
        print("\n" + "="*80)
        print("🎉 ALL EXAMPLES PASSED!")
        print("="*80)
        print("\nYou can now create your own tests by:")
        print("1. Copying one of these examples")
        print("2. Modifying the test data")
        print("3. Adding your own assertions")
        print("4. Running: python tests/example_custom_tests.py")
        
    except AssertionError as e:
        print(f"\n❌ Test failed: {e}")
    except Exception as e:
        print(f"\n💥 Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
