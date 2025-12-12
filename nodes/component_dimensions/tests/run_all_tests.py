"""
Convenience script to run all component_dimensions tests in sequence.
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
    print("  Component Dimensions Workflow - Run All Tests")
    print("="*80)
    print()
    print("This will run all test scripts in sequence:")
    print("  1. test_search_urls_node.py")
    print("  2. test_scrape_attributes_node.py")
    print("  3. test_infer_dimensions_node.py")
    print()
    
    input("Press Enter to continue...")
    
    tests = [
        "test_search_urls_node.py",
        "test_scrape_attributes_node.py",
        "test_infer_dimensions_node.py"
    ]
    
    results = {}
    for test in tests:
        results[test] = run_test(test)
    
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
    else:
        print("⚠️  Some tests failed. Check the output above for details.")
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
