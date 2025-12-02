# backend/api.py
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pathlib import Path
import uuid
import zipfile
import shutil

from tht_solder_calc import THTSolderCalculator  # assumes same folder as api.py

BASE_DIR = Path(__file__).resolve().parent
PROJECTS_DIR = BASE_DIR / "projects"
PROJECTS_DIR.mkdir(exist_ok=True)

app = FastAPI()

# Allow your frontend and LangFlow to call the API
origins = [
    "http://localhost:5173",  # Vite frontend
    "http://localhost:3000",  # LangFlow UI (if it calls backend)
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunSolderAnalysisRequest(BaseModel):
    project_id: str


@app.post("/upload-project")
async def upload_project(file: UploadFile = File(...)):
    """
    Accepts a ZIP file, extracts it to projects/<project_id>/ and returns project_id.
    """
    if not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip files are supported")

    project_id = str(uuid.uuid4())
    project_dir = PROJECTS_DIR / project_id
    project_dir.mkdir(parents=True, exist_ok=True)

    zip_path = project_dir / file.filename

    # Save uploaded ZIP
    with open(zip_path, "wb") as f:
        f.write(await file.read())

    # Extract ZIP
    try:
        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            zip_ref.extractall(project_dir)
    except zipfile.BadZipFile:
        # Cleanup if broken
        shutil.rmtree(project_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="Invalid ZIP file")

    # Optionally delete ZIP after extraction
    zip_path.unlink(missing_ok=True)

    return {"project_id": project_id}


@app.post("/run-solder-analysis")
def run_solder_analysis(payload: RunSolderAnalysisRequest):
    """
    Runs THTSolderCalculator on a previously uploaded project.
    """
    project_dir = PROJECTS_DIR / payload.project_id
    if not project_dir.exists():
        raise HTTPException(status_code=404, detail="Unknown project_id")

    try:
        calculator = THTSolderCalculator(str(project_dir))
        results = calculator.process()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {e}")

    return {
        "project_id": payload.project_id,
        "solder_results": results,
    }
