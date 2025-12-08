# backend/api.py
from fastapi import FastAPI, UploadFile, File, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pathlib import Path
import uuid
import zipfile
import shutil
import asyncio
import json
from typing import Dict, List, Any
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import functools

from tht_solder_calc_refactored import THTSolderCalculator  # assumes same folder as api.py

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

# Store active WebSocket connections
active_connections: Dict[str, List[WebSocket]] = {}

# Store active WebSocket connections
active_connections: Dict[str, List[WebSocket]] = {}

# Thread pool for running synchronous code
executor = ThreadPoolExecutor(max_workers=4)


class NodeStatus(BaseModel):
    node_name: str
    status: str  # "pending", "running", "completed", "error"
    input_data: Dict[str, Any] = {}
    output_data: Any = None
    error_message: str = None
    start_time: str = None
    end_time: str = None


async def broadcast_to_project(project_id: str, message: dict):
    """Send message to all WebSocket connections for a project"""
    if project_id in active_connections:
        disconnected = []
        for websocket in active_connections[project_id]:
            try:
                await websocket.send_json(message)
            except:
                disconnected.append(websocket)
        
        # Clean up disconnected clients
        for ws in disconnected:
            active_connections[project_id].remove(ws)


class RunSolderAnalysisRequest(BaseModel):
    project_id: str


@app.post("/upload-project")
async def upload_project(file: UploadFile = File(...)):
    """
    Accepts a ZIP file or folder, extracts it to projects/<project_id>/ and returns project_id.
    """
    project_id = str(uuid.uuid4())
    project_dir = PROJECTS_DIR / project_id
    project_dir.mkdir(parents=True, exist_ok=True)

    # Handle ZIP files
    if file.filename.lower().endswith(".zip"):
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
    else:
        # Handle direct file upload (save to project directory)
        file_path = project_dir / file.filename
        with open(file_path, "wb") as f:
            f.write(await file.read())

    return {"project_id": project_id}


@app.websocket("/ws/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: str):
    """WebSocket endpoint for real-time node execution updates"""
    await websocket.accept()
    
    if project_id not in active_connections:
        active_connections[project_id] = []
    active_connections[project_id].append(websocket)
    
    try:
        while True:
            # Keep connection alive
            data = await websocket.receive_text()
            # Echo back for heartbeat
            await websocket.send_json({"type": "heartbeat", "data": "pong"})
    except WebSocketDisconnect:
        active_connections[project_id].remove(websocket)
        if not active_connections[project_id]:
            del active_connections[project_id]


@app.post("/run-solder-analysis")
async def run_solder_analysis(payload: RunSolderAnalysisRequest):
    """
    Runs THTSolderCalculator on a previously uploaded project with step-by-step updates.
    """
    project_id = payload.project_id
    project_dir = PROJECTS_DIR / project_id
    
    if not project_dir.exists():
        raise HTTPException(status_code=404, detail="Unknown project_id")

    # Start analysis in background
    asyncio.create_task(execute_analysis_workflow(project_id, str(project_dir)))
    
    return {
        "project_id": project_id,
        "status": "started",
        "message": "Analysis started. Connect to WebSocket for real-time updates."
    }


async def execute_analysis_workflow(project_id: str, project_dir: str):
    """Execute the analysis workflow with real-time updates"""
    
    # Define the workflow nodes (for now, only execute the first one)
    nodes = [
        "IdentifyRelevantFiles",
        # TODO: Add remaining nodes when ready
        # "ExtractTHTComponents",
        # "ExtractComponentPositions",
        # "ExtractLayerThickness",
        # "ExtractHoleDiameters",
        # "ExtractHolePositions",
        # "ExtractComponentData",
        # "MatchPinsToHoles",
        # "CalculateSolderVolume"
    ]
    
    try:
        # Initialize all nodes as pending
        await broadcast_to_project(project_id, {
            "type": "workflow_start",
            "nodes": nodes
        })
        
        calculator = THTSolderCalculator(project_dir)
        
        # Execute workflow with tracking (only first node for now)
        results = await execute_with_tracking(calculator, project_id, nodes)
        
        # Send completion message
        await broadcast_to_project(project_id, {
            "type": "workflow_complete",
            "results": results
        })
        
    except Exception as e:
        await broadcast_to_project(project_id, {
            "type": "workflow_error",
            "error": str(e)
        })


async def execute_with_tracking(calculator: THTSolderCalculator, project_id: str, nodes: List[str]):
    """Execute calculator nodes with tracking and broadcasting updates"""
    
    loop = asyncio.get_event_loop()
    
    try:
        # Node 1: Identify relevant files
        await send_node_update(project_id, nodes[0], "running", {})
        files = await loop.run_in_executor(executor, calculator.identify_files_node)
        await send_node_update(project_id, nodes[0], "completed", {"input": {}}, {"files": files})
        
        # TODO: Add remaining nodes when ready
        # # Node 2: Extract THT components
        # await send_node_update(project_id, nodes[1], "running", {"bom_file": files['bom']})
        # tht_components_raw = await loop.run_in_executor(
        #     executor, 
        #     calculator.extract_tht_components_node,
        #     files['bom']
        # )
        # await send_node_update(project_id, nodes[1], "completed", 
        #                      {"bom_file": files['bom']}, 
        #                      {"tht_components": tht_components_raw})
        
        # # Node 3: Extract component positions
        # await send_node_update(project_id, nodes[2], "running", {"pick_place_file": files['pick_and_place']})
        # positions = await loop.run_in_executor(
        #     executor,
        #     calculator.extract_positions_node,
        #     files['pick_and_place']
        # )
        # await send_node_update(project_id, nodes[2], "completed",
        #                      {"pick_place_file": files['pick_and_place']},
        #                      {"positions": positions})
        
        # # Node 4: Extract layer thickness
        # await send_node_update(project_id, nodes[3], "running", {"layer_stack_file": files['layer_stack']})
        # layer_thickness = await loop.run_in_executor(
        #     executor,
        #     calculator.extract_layer_thickness_node,
        #     files['layer_stack']
        # )
        # calculator.layer_thickness = layer_thickness
        # await send_node_update(project_id, nodes[3], "completed",
        #                      {"layer_stack_file": files['layer_stack']},
        #                      {"layer_thickness": layer_thickness})
        
        # # Node 5: Extract hole diameters
        # await send_node_update(project_id, nodes[4], "running", {"drill_diameters_file": files['drill_diameters']})
        # diameters = await loop.run_in_executor(
        #     executor,
        #     calculator.extract_hole_diameters_node,
        #     files['drill_diameters']
        # )
        # await send_node_update(project_id, nodes[4], "completed",
        #                      {"drill_diameters_file": files['drill_diameters']},
        #                      {"diameters": diameters})
        
        # # Node 6: Extract hole positions
        # # ... remaining nodes ...
        
        # Return the results (only first node for now)
        return {"files": files}
        
    except Exception as e:
        # Find which node failed
        import traceback
        error_msg = traceback.format_exc()
        await broadcast_to_project(project_id, {
            "type": "node_error",
            "error": str(e),
            "traceback": error_msg
        })
        raise


async def send_node_update(project_id: str, node_name: str, status: str, 
                          input_data: Dict = None, output_data: Any = None):
    """Send node status update via WebSocket"""
    message = {
        "type": "node_update",
        "node_name": node_name,
        "status": status,
        "input_data": input_data or {},
        "output_data": output_data,
        "timestamp": datetime.now().isoformat()
    }
    await broadcast_to_project(project_id, message)

