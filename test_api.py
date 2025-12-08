"""
Quick test script to verify the API endpoints work correctly
"""
import requests
import json
from pathlib import Path

API_BASE = "http://localhost:8000"

def test_upload():
    """Test project upload endpoint"""
    print("Testing upload endpoint...")
    
    # Note: You need to provide a valid ZIP file path
    test_zip = Path("test_project.zip")
    
    if not test_zip.exists():
        print("⚠️  No test_project.zip found. Please create one to test upload.")
        return None
    
    with open(test_zip, "rb") as f:
        files = {"file": (test_zip.name, f, "application/zip")}
        response = requests.post(f"{API_BASE}/upload-project", files=files)
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Upload successful: {data['project_id']}")
        return data["project_id"]
    else:
        print(f"❌ Upload failed: {response.status_code} - {response.text}")
        return None

def test_analysis(project_id):
    """Test analysis endpoint"""
    print(f"\nTesting analysis endpoint for project {project_id}...")
    
    response = requests.post(
        f"{API_BASE}/run-solder-analysis",
        json={"project_id": project_id}
    )
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Analysis started: {data}")
        return True
    else:
        print(f"❌ Analysis failed: {response.status_code} - {response.text}")
        return False

def main():
    print("=" * 50)
    print("Backend API Test Script")
    print("=" * 50)
    print("\nMake sure the backend is running on http://localhost:8000")
    print("Run: uvicorn api:app --reload\n")
    
    # Test health check
    try:
        response = requests.get(f"{API_BASE}/docs")
        if response.status_code == 200:
            print("✅ Backend is running")
        else:
            print("⚠️  Backend returned unexpected status")
    except requests.exceptions.ConnectionError:
        print("❌ Cannot connect to backend. Is it running?")
        return
    
    # Test upload
    project_id = test_upload()
    
    # Test analysis if upload succeeded
    if project_id:
        test_analysis(project_id)
    
    print("\n" + "=" * 50)
    print("Note: To see real-time WebSocket updates, use the frontend!")
    print("=" * 50)

if __name__ == "__main__":
    main()
