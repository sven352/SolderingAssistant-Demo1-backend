"""
Convenience script to run all main workflow tests in sequence.
This will run all test scripts and generate all state JSON files.
"""

import subprocess
import sys
from pathlib import Path


def run_test(test_file: str) -> bool:
    """Run a single test file and return success status."""
    print("\n" + "="*80)
    print(f"Running: {test_file}")
    print("="*80 + "\n")
    
    result = subprocess.run(
        [sys.executable, test_file],
        cwd=Path(__file__).parent,
        capture_output=False
    )
    
    if result.returncode == 0:
        print(f"\n✅ {test_file} completed successfully\n")
        return True
    else:
        print(f"\n❌ {test_file} failed with exit code {result.returncode}\n")
        return False


def main():
    print("="*80)
    print("  THT Solder Calculator - Run All Workflow Tests")
    print("="*80)
    print()
    print("This will run all test scripts in sequence:")
    print("  1. test_1_identify_relevant_files.py")
    print("  2. test_2_extract_tht_components.py")
    print("  3. test_3_extract_positions.py")
    print("  4. test_4_extract_layer_thickness.py")
    print("  5. test_5_extract_hole_diameters.py")
    print("  6. test_6_extract_hole_positions.py")
    print("  7. test_7_match_pins_to_holes.py")
    print("  8. test_8_calculate_solder_volume.py")
    print()
    print("⚠️  WARNING: Tests 1-6 will make OpenAI API calls and incur costs.")
    print()
    
    input("Press Enter to continue...")
    
    tests = [
        "test_1_identify_relevant_files.py",
        "test_2_extract_tht_components.py",
        "test_3_extract_positions.py",
        "test_4_extract_layer_thickness.py",
        "test_5_extract_hole_diameters.py",
        "test_6_extract_hole_positions.py",
        "test_7_match_pins_to_holes.py",
        "test_8_calculate_solder_volume.py"
    ]
    
    results = {}
    for test in tests:
        results[test] = run_test(test)
        
        # Stop on first failure
        if not results[test]:
            print("\n❌ Stopping due to test failure.\n")
            break
    
    # Summary
    print("\n" + "="*80)
    print("  Test Summary")
    print("="*80)
    
    for test, success in results.items():
        status = "✅ PASSED" if success else "❌ FAILED"
        print(f"{status} - {test}")
    
    print()
    all_passed = all(results.values())
    if all_passed:
        print("🎉 All tests passed!")
        print()
        print("📊 Check state_8_results.json for final solder volume calculations.")
    else:
        print("⚠️  Some tests failed. Check the output above for details.")
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
