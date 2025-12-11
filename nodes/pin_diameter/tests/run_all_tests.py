"""
Run all pin diameter workflow node tests in sequence.
This is a convenience script to execute the entire test suite.
"""

import subprocess
import sys
from pathlib import Path


def run_test(script_name: str) -> bool:
    """Run a test script and return success status."""
    print("\n" + "=" * 70)
    print(f"🚀 Running: {script_name}")
    print("=" * 70 + "\n")
    
    script_path = Path(__file__).parent / script_name
    
    result = subprocess.run(
        [sys.executable, str(script_path)],
        capture_output=False,
        text=True
    )
    
    success = result.returncode == 0
    
    if success:
        print(f"\n✅ {script_name} completed successfully")
    else:
        print(f"\n❌ {script_name} failed with exit code {result.returncode}")
    
    return success


def main():
    print("=" * 70)
    print("  Pin Diameter Workflow - Complete Test Suite")
    print("=" * 70)
    print("\nThis will run all node tests in sequence.")
    print("⚠️  Warning: This will use OpenAI API and download PDFs!\n")
    
    # List of tests in order
    tests = [
        "test_start_node.py",
        "test_generate_query_node.py",
        "test_web_search_node.py",
        "test_analyze_links_node.py",
        "test_scrape_page_node.py",
        "test_scrape_pdf_node.py",
        "test_extract_data_node.py",
    ]
    
    results = {}
    
    for test in tests:
        success = run_test(test)
        results[test] = success
        
        if not success:
            print(f"\n⚠️  Test failed. Stopping test suite.")
            print(f"   Fix the issue and run remaining tests manually,")
            print(f"   or re-run this script to start over.")
            break
    
    # Summary
    print("\n" + "=" * 70)
    print("  Test Suite Summary")
    print("=" * 70)
    
    for test, success in results.items():
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} - {test}")
    
    total = len(results)
    passed = sum(1 for s in results.values() if s)
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == len(tests):
        print("\n🎉 All tests completed successfully!")
        print("\n📊 Check the generated state JSON files for results.")
        print("🖼️  Check test_pdf_images/ for extracted images.")
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
