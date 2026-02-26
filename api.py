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
import logging
import os
from typing import Dict, List, Any, Optional
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from enum import Enum
import functools
from dataclasses import asdict, is_dataclass
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from tht_solder_calc_refactored import THTSolderCalculator  # assumes same folder as api.py
from node_validation import NodeValidator, NodeValidationError

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
PROJECTS_DIR = BASE_DIR / "projects"
PROJECTS_DIR.mkdir(exist_ok=True)

app = FastAPI()

# Allow your frontend and LangFlow to call the API
origins = [
    "http://localhost:5173",  # Vite frontend
    "http://127.0.0.1:5173",  # Vite frontend (alternative address)
    "http://localhost:3000",  # LangFlow UI (if it calls backend)
    "http://127.0.0.1:3000",  # LangFlow UI (alternative address)
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Store active WebSocket connections
active_connections: Dict[str, List[WebSocket]] = {}

# Thread pool for running synchronous code
executor = ThreadPoolExecutor(max_workers=4)


@app.get("/health")
async def health_check():
    """Simple health check endpoint to test CORS"""
    return {"status": "ok", "message": "Backend is running"}


@app.options("/upload-project")
async def upload_project_options():
    """Handle preflight OPTIONS request for upload-project"""
    return {"message": "OK"}


class NodeStatus(BaseModel):
    node_name: str
    status: str  # "pending", "running", "completed", "error"
    input_data: Dict[str, Any] = {}
    output_data: Any = None
    error_message: str = None
    start_time: str = None
    end_time: str = None


class ExecutionMode(str, Enum):
    AUTOMATIC = "automatic"  # Execute all nodes automatically
    STEP_BY_STEP = "step_by_step"  # Execute nodes one by one


class WorkflowState(BaseModel):
    project_id: str
    mode: ExecutionMode = ExecutionMode.AUTOMATIC
    nodes: List[str] = []
    current_node_index: int = 0
    results: Dict[str, Any] = {}
    calculator: Optional[Any] = None  # Will store THTSolderCalculator instance
    node_dependencies: Dict[str, List[str]] = {}
    node_validations: Dict[str, Dict[str, Any]] = {}  # Store validation results for each node
    failed_nodes: List[str] = []  # Track nodes that failed validation
    
    class Config:
        arbitrary_types_allowed = True


class ExecuteNodeRequest(BaseModel):
    project_id: str
    node_name: str


class SetExecutionModeRequest(BaseModel):
    project_id: str
    mode: ExecutionMode


class SubmitManualDataRequest(BaseModel):
    project_id: str
    node_name: str
    manual_data: Dict[str, Any]


class GetNodeValidationRequest(BaseModel):
    project_id: str
    node_name: str


# Store workflow states per project (after WorkflowState class is defined)
workflow_states: Dict[str, WorkflowState] = {}


async def broadcast_to_project(project_id: str, message: dict):
    """Send message to all WebSocket connections for a project"""
    logger.info(f"Broadcasting message type '{message.get('type')}' to project {project_id}")
    logger.info(f"Active connections: {list(active_connections.keys())}")
    logger.info(f"Connections for this project: {len(active_connections.get(project_id, []))}")
    
    if project_id in active_connections:
        disconnected = []
        for websocket in active_connections[project_id]:
            try:
                await websocket.send_json(message)
                logger.info(f"Successfully sent message to WebSocket")
            except Exception as e:
                logger.error(f"Failed to send WebSocket message: {e}")
                disconnected.append(websocket)
        
        # Clean up disconnected clients
        for ws in disconnected:
            active_connections[project_id].remove(ws)
    else:
        logger.warning(f"No active connections found for project {project_id}")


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


class InitProjectFromPathRequest(BaseModel):
    path: str


@app.post("/init-project-from-path")
async def init_project_from_path(payload: InitProjectFromPathRequest):
    """
    Initialize a project from a local file-system path (ZIP file or directory).
    Extracts (for ZIPs) or copies the contents into a fresh projects/<project_id>/ directory
    and returns the new project_id so the frontend can start a workflow against it.
    """
    source_path = Path(payload.path)

    if not source_path.exists():
        raise HTTPException(status_code=400, detail=f"Path does not exist: {source_path}")

    project_id = str(uuid.uuid4())
    project_dir = PROJECTS_DIR / project_id
    project_dir.mkdir(parents=True, exist_ok=True)

    try:
        if source_path.suffix.lower() == ".zip":
            # Extract ZIP directly into the project directory
            try:
                with zipfile.ZipFile(source_path, "r") as zip_ref:
                    zip_ref.extractall(project_dir)
            except zipfile.BadZipFile:
                shutil.rmtree(project_dir, ignore_errors=True)
                raise HTTPException(status_code=400, detail="Invalid ZIP file")
        elif source_path.is_dir():
            # Copy directory contents into the project directory
            shutil.copytree(str(source_path), str(project_dir), dirs_exist_ok=True)
        else:
            # Single file – place it inside the project directory
            shutil.copy2(str(source_path), str(project_dir / source_path.name))
    except HTTPException:
        raise
    except Exception as exc:
        shutil.rmtree(project_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Failed to initialize project: {exc}") from exc

    logger.info(f"Initialized project {project_id} from path {source_path}")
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


@app.get("/workflow-state/{project_id}")
async def get_workflow_state(project_id: str):
    """Get the current workflow state for a project"""
    if project_id not in workflow_states:
        raise HTTPException(status_code=404, detail="Project not found or workflow not initialized")
    
    state = workflow_states[project_id]
    return {
        "project_id": project_id,
        "mode": state.mode,
        "nodes": state.nodes,
        "current_node_index": state.current_node_index,
        "completed_nodes": [node for i, node in enumerate(state.nodes) if i < state.current_node_index],
        "next_node": state.nodes[state.current_node_index] if state.current_node_index < len(state.nodes) else None
    }


@app.post("/set-execution-mode")
async def set_execution_mode(payload: SetExecutionModeRequest):
    """Set the execution mode for a project (automatic or step-by-step)"""
    project_id = payload.project_id
    
    if project_id not in workflow_states:
        # Initialize workflow state if it doesn't exist
        # Note: We don't check if project directory exists yet because user might set mode before upload
        nodes = [
            "IdentifyRelevantFiles",
            "ExtractTHTComponents", 
            "ExtractComponentPositions",
            "ExtractLayerThickness",
            "ExtractHoleDiameters",
            "ExtractHolePositions",
            "SearchUrls",
            "ScrapeAttributes", 
            "InferDimensions",
            "WebSearch",
            "ScrapePdf",
            "PinDiameterFromImage",
            "MatchPinsToHoles",
            "CalculateSolderVolume"
        ]
        
        workflow_states[project_id] = WorkflowState(
            project_id=project_id,
            nodes=nodes,
            mode=payload.mode,  # Use the requested mode
            node_dependencies=get_node_dependencies()
        )
        logger.info(f"Created new workflow state for project {project_id} with mode {payload.mode}")
    else:
        # Update existing workflow state mode
        workflow_states[project_id].mode = payload.mode
        logger.info(f"Updated workflow state for project {project_id} to mode {payload.mode}")
    
    # Broadcast mode change to connected clients
    await broadcast_to_project(project_id, {
        "type": "execution_mode_changed",
        "mode": payload.mode.value
    })
    
    return {"project_id": project_id, "mode": payload.mode}


@app.post("/execute-node")
async def execute_node(payload: ExecuteNodeRequest):
    """Execute a specific node in the workflow"""
    project_id = payload.project_id
    node_name = payload.node_name
    
    if project_id not in workflow_states:
        raise HTTPException(status_code=404, detail="Workflow not initialized for this project")
    
    state = workflow_states[project_id]
    
    if node_name not in state.nodes:
        raise HTTPException(status_code=400, detail=f"Unknown node: {node_name}")
    
    # Check if dependencies are satisfied
    if not await check_node_dependencies(project_id, node_name):
        raise HTTPException(status_code=400, detail=f"Dependencies not satisfied for node: {node_name}")
    
    # Execute the node
    asyncio.create_task(execute_single_node(project_id, node_name))
    
    return {
        "project_id": project_id,
        "node_name": node_name,
        "status": "started",
        "message": f"Execution of {node_name} started"
    }


@app.post("/execute-next-node")
async def execute_next_node(request: dict):
    """Execute the next node in the workflow sequence"""
    project_id = request.get("project_id")
    
    if not project_id or project_id not in workflow_states:
        raise HTTPException(status_code=404, detail="Workflow not initialized for this project")
    
    state = workflow_states[project_id]
    
    if state.current_node_index >= len(state.nodes):
        return {
            "project_id": project_id,
            "status": "complete",
            "message": "All nodes have been executed"
        }
    
    next_node = state.nodes[state.current_node_index]
    
    # Execute the next node
    asyncio.create_task(execute_single_node(project_id, next_node))
    
    return {
        "project_id": project_id,
        "node_name": next_node,
        "status": "started",
        "message": f"Execution of {next_node} started"
    }


@app.post("/reset-workflow")
async def reset_workflow(request: dict):
    """Reset the workflow state for a project"""
    project_id = request.get("project_id")
    
    if not project_id:
        raise HTTPException(status_code=400, detail="project_id is required")
    
    project_dir = PROJECTS_DIR / project_id
    if not project_dir.exists():
        raise HTTPException(status_code=404, detail="Unknown project_id")
    
    # Reset workflow state
    nodes = [
        "IdentifyRelevantFiles",
        "ExtractTHTComponents",
        "ExtractComponentPositions", 
        "ExtractLayerThickness",
        "ExtractHoleDiameters",
        "ExtractHolePositions",
        "SearchUrls",
        "ScrapeAttributes",
        "InferDimensions",
        "WebSearch", 
        "ScrapePdf",
        "PinDiameterFromImage",
        "MatchPinsToHoles",
        "CalculateSolderVolume"
    ]
    
    workflow_states[project_id] = WorkflowState(
        project_id=project_id,
        nodes=nodes,
        mode=workflow_states.get(project_id, WorkflowState(project_id=project_id)).mode,
        node_dependencies=get_node_dependencies()
    )
    
    # Broadcast reset to connected clients
    await broadcast_to_project(project_id, {
        "type": "workflow_reset",
        "nodes": nodes
    })
    
    return {
        "project_id": project_id,
        "status": "reset",
        "message": "Workflow has been reset"
    }


@app.post("/get-node-validation")
async def get_node_validation(request: GetNodeValidationRequest):
    """Get validation status and required inputs for a node"""
    project_id = request.project_id
    node_name = request.node_name
    
    if project_id not in workflow_states:
        raise HTTPException(status_code=404, detail="Workflow not initialized for this project")
    
    state = workflow_states[project_id]
    
    # Get validation status if node has been executed
    validation_info = state.node_validations.get(node_name, {})
    
    # Get required inputs for the node
    required_inputs = NodeValidator.get_required_inputs(node_name)
    
    # Get current input/output data for the node
    current_input_data = None
    current_output_data = None
    
    # Try to get data from state.results using the node's result key
    result_key = get_result_key_for_node(node_name)
    if result_key in state.results:
        current_output_data = state.results[result_key]
    
    # For input data, we can check if the node has dependencies and get their output
    node_dependencies_map = get_node_dependencies()
    if node_name in node_dependencies_map:
        dependencies = node_dependencies_map[node_name]
        current_input_data = {}
        for dep_node in dependencies:
            dep_result_key = get_result_key_for_node(dep_node)
            if dep_result_key in state.results:
                current_input_data[dep_result_key] = state.results[dep_result_key]
    
    return {
        "project_id": project_id,
        "node_name": node_name,
        "validation_status": validation_info,
        "required_inputs": required_inputs,
        "is_failed": node_name in state.failed_nodes,
        "current_input_data": current_input_data,
        "current_output_data": current_output_data
    }


@app.post("/submit-manual-data")
async def submit_manual_data(request: SubmitManualDataRequest):
    """Submit manual data for a node and execute it with that data"""
    project_id = request.project_id
    node_name = request.node_name
    manual_data = request.manual_data
    
    if project_id not in workflow_states:
        raise HTTPException(status_code=404, detail="Workflow not initialized for this project")
    
    state = workflow_states[project_id]
    
    try:
        # Basic validation - ensure manual_data is not empty
        if not manual_data:
            raise HTTPException(
                status_code=400, 
                detail="Manual data cannot be empty"
            )
        
        # For manual input, we need to execute the node with the provided input data
        # Get the project directory
        project_dir = PROJECTS_DIR / project_id
        
        # Initialize calculator if needed
        if not state.calculator:
            if project_dir.exists():
                state.calculator = THTSolderCalculator(str(project_dir))
            else:
                # If no project directory, create a minimal calculator for manual mode
                state.calculator = THTSolderCalculator("")
        
        # Execute the specific node with manual input data
        success = await execute_node_with_input(project_id, node_name, manual_data)
        
        if success:
            # Remove from failed nodes if present
            if node_name in state.failed_nodes:
                state.failed_nodes.remove(node_name)
            
            return {
                "project_id": project_id,
                "node_name": node_name,
                "status": "success",
                "message": f"Manual data processed successfully for {node_name}"
            }
        else:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to process manual data for {node_name}"
            )
            
    except Exception as e:
        logger.error(f"Error processing manual data for {node_name}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def get_node_dependencies() -> Dict[str, List[str]]:
    """Define node dependencies for the workflow"""
    return {
        "IdentifyRelevantFiles": [],
        "ExtractTHTComponents": ["IdentifyRelevantFiles"],
        "ExtractComponentPositions": ["IdentifyRelevantFiles"],
        "ExtractLayerThickness": ["IdentifyRelevantFiles"],
        "ExtractHoleDiameters": ["IdentifyRelevantFiles"],
        "ExtractHolePositions": ["ExtractLayerThickness", "ExtractHoleDiameters"],
        "SearchUrls": ["ExtractTHTComponents"],
        "ScrapeAttributes": ["SearchUrls"],
        "InferDimensions": ["ScrapeAttributes"],
        "WebSearch": ["ExtractTHTComponents"],
        "ScrapePdf": ["WebSearch"],
        "PinDiameterFromImage": ["ScrapePdf"],
        "MatchPinsToHoles": ["ExtractHolePositions", "ExtractComponentPositions", "InferDimensions", "PinDiameterFromImage"],
        "CalculateSolderVolume": ["MatchPinsToHoles"]
    }


async def check_node_dependencies(project_id: str, node_name: str) -> bool:
    """Check if all dependencies for a node are satisfied"""
    if project_id not in workflow_states:
        return False
    
    state = workflow_states[project_id]
    dependencies = state.node_dependencies.get(node_name, [])
    
    logger.info(f"Checking dependencies for {node_name}: {dependencies}")
    
    # Check if all dependencies have been completed by looking at results
    for dep in dependencies:
        # Check if dependency has results (meaning it was completed)
        dep_key = get_result_key_for_node(dep)
        if dep_key not in state.results:
            logger.info(f"Dependency {dep} not satisfied - no results found for key {dep_key}")
            return False
    
    logger.info(f"All dependencies satisfied for {node_name}")
    return True


def get_result_key_for_node(node_name: str) -> str:
    """Get the result key that a node stores its output under"""
    result_key_mapping = {
        "IdentifyRelevantFiles": "files",
        "ExtractTHTComponents": "tht_components", 
        "ExtractComponentPositions": "positions",
        "ExtractLayerThickness": "layer_thickness",
        "ExtractHoleDiameters": "diameters",
        "ExtractHolePositions": "holes",
        "SearchUrls": "url_search_results",
        "ScrapeAttributes": "attribute_results",
        "InferDimensions": "dimension_results", 
        "WebSearch": "web_search_results",
        "ScrapePdf": "pdf_scrape_results",
        "PinDiameterFromImage": "pin_diameter_results",
        "MatchPinsToHoles": "matches",
        "CalculateSolderVolume": "final_results"
    }
    return result_key_mapping.get(node_name, node_name.lower())


async def validate_and_update_node_status(project_id: str, node_name: str, input_data: Any, output_data: Any):
    """Validate node execution results and update workflow state accordingly"""
    if project_id not in workflow_states:
        return
    
    state = workflow_states[project_id]
    
    try:
        # Validate the node execution
        is_successful, missing_fields, validation_message = NodeValidator.validate_node_success(
            node_name, input_data, output_data
        )
        
        # Store validation results
        state.node_validations[node_name] = {
            "is_successful": is_successful,
            "missing_fields": missing_fields,
            "validation_message": validation_message,
            "manual_input": False
        }
        
        if is_successful:
            # Remove from failed nodes if it was there
            if node_name in state.failed_nodes:
                state.failed_nodes.remove(node_name)
            
            await send_node_update(project_id, node_name, "completed", input_data, output_data)
        else:
            # Add to failed nodes list
            if node_name not in state.failed_nodes:
                state.failed_nodes.append(node_name)
            
            # Send validation failure message
            await broadcast_to_project(project_id, {
                "type": "node_validation_failed",
                "node_name": node_name,
                "validation_message": validation_message,
                "missing_fields": missing_fields,
                "required_inputs": NodeValidator.get_required_inputs(node_name)
            })
            
            await send_node_update(project_id, node_name, "error", input_data, {
                "error": "Validation failed",
                "validation_message": validation_message,
                "missing_fields": missing_fields
            })
            
    except Exception as e:
        logger.error(f"Error during validation of {node_name}: {e}")
        # Default to success if validation fails
        await send_node_update(project_id, node_name, "completed", input_data, output_data)


async def execute_single_node(project_id: str, node_name: str):
    """Execute a single node in the workflow"""
    if project_id not in workflow_states:
        logger.error(f"No workflow state found for project {project_id}")
        return
    
    state = workflow_states[project_id]
    
    # Initialize calculator if not already done
    if state.calculator is None:
        project_dir = PROJECTS_DIR / project_id
        state.calculator = THTSolderCalculator(str(project_dir))
    
    calculator = state.calculator
    loop = asyncio.get_event_loop()
    
    try:
        await send_node_update(project_id, node_name, "running", {})
        
        # Execute the specific node
        if node_name == "IdentifyRelevantFiles":
            result = await loop.run_in_executor(executor, calculator.identify_files_node)
            state.results["files"] = result
            await validate_and_update_node_status(project_id, node_name, {}, result)
            
        elif node_name == "ExtractTHTComponents":
            files = state.results.get("files", {})
            bom_file = files.get('bom')
            if not bom_file:
                raise ValueError("BOM file not found. Run IdentifyRelevantFiles first.")
            result = await loop.run_in_executor(executor, calculator.extract_tht_components_node, bom_file)
            state.results["tht_components"] = result
            await validate_and_update_node_status(project_id, node_name, {"bom_file": bom_file}, result)
            
        elif node_name == "ExtractComponentPositions":
            files = state.results.get("files", {})
            pick_place_file = files.get('pick_and_place')
            if not pick_place_file:
                raise ValueError("Pick and place file not found. Run IdentifyRelevantFiles first.")
            result = await loop.run_in_executor(executor, calculator.extract_positions_node, pick_place_file)
            state.results["positions"] = result
            await validate_and_update_node_status(project_id, node_name, {"pick_place_file": pick_place_file}, result)
            
        elif node_name == "ExtractLayerThickness":
            files = state.results.get("files", {})
            layer_stack_file = files.get('layer_stack')
            if not layer_stack_file:
                raise ValueError("Layer stack file not found. Run IdentifyRelevantFiles first.")
            result = await loop.run_in_executor(executor, calculator.extract_layer_thickness_node, layer_stack_file)
            calculator.layer_thickness = result
            state.results["layer_thickness"] = result
            await validate_and_update_node_status(project_id, node_name, {"layer_stack_file": layer_stack_file}, result)
            
        elif node_name == "ExtractHoleDiameters":
            files = state.results.get("files", {})
            drill_diameters_file = files.get('drill_diameters')
            if not drill_diameters_file:
                raise ValueError("Drill diameters file not found. Run IdentifyRelevantFiles first.")
            result = await loop.run_in_executor(executor, calculator.extract_hole_diameters_node, drill_diameters_file)
            state.results["diameters"] = result
            await validate_and_update_node_status(project_id, node_name, {"drill_diameters_file": drill_diameters_file}, result)
            
        elif node_name == "ExtractHolePositions":
            files = state.results.get("files", {})
            drill_positions_file = files.get('drill_positions')
            diameters = state.results.get("diameters", {})
            layer_thickness = state.results.get("layer_thickness", 1.6)
            
            if not drill_positions_file:
                raise ValueError("Drill positions file not found. Run IdentifyRelevantFiles first.")
            
            from nodes.extract_hole_diameters_and_positions_node import ExtractHolePositionsNode
            
            def run_extract():
                hole_positions_node = ExtractHolePositionsNode(
                    project_dir=Path(calculator.project_dir),
                    llm_json=calculator.llm_json,
                    layer_thickness=layer_thickness
                )
                return hole_positions_node(drill_positions_file, diameters)
            
            result = await loop.run_in_executor(executor, run_extract)
            calculator.holes = result
            state.results["holes"] = result
            await send_node_update(project_id, node_name, "completed", 
                                 {"drill_positions_file": drill_positions_file}, {"holes": result})
        
        # Add other node implementations here as needed...
        elif node_name == "SearchUrls":
            # Component dimensions workflow - Step 1
            tht_components = state.results.get("tht_components", [])
            if not tht_components:
                raise ValueError("THT components not found. Run ExtractTHTComponents first.")
            
            from nodes.component_dimensions.search_urls_node import SearchUrlsNode
            search_node = SearchUrlsNode(model="gpt-4o")
            
            search_results = {}
            for component in tht_components:
                ref_id = component.get('ref_id')
                manufacturer = component.get('manufacturer_name', 'Unknown')  # Fixed key name
                part_number = component.get('manufacturer_part_number', 'Unknown')
                
                # Initialize state for this component
                search_state = {
                    "manufacturer": manufacturer,
                    "part_number": part_number,
                    "search_query": "",
                    "candidate_urls": []
                }
                
                result_state = await loop.run_in_executor(executor, search_node.execute, search_state)
                search_results[ref_id] = result_state
            
            state.results["url_search_results"] = search_results
            await send_node_update(project_id, node_name, "completed", {"components": len(tht_components)}, {"url_search_results": search_results})
            
        elif node_name == "ScrapeAttributes":
            # Component dimensions workflow - Step 2
            url_search_results = state.results.get("url_search_results", {})
            if not url_search_results:
                raise ValueError("URL search results not found. Run SearchUrls first.")
                
            from nodes.component_dimensions.scrape_attributes_node import ScrapeAttributesNode
            scrape_node = ScrapeAttributesNode(calculator.llm)
            
            attribute_results = {}
            for ref_id, search_state in url_search_results.items():
                if search_state.get('candidate_urls'):
                    result_state = await loop.run_in_executor(executor, scrape_node.execute, search_state)
                    attribute_results[ref_id] = result_state
                else:
                    # No URLs found, create empty result
                    attribute_results[ref_id] = {**search_state, "attributes": {}}
            
            state.results["attribute_results"] = attribute_results
            await send_node_update(project_id, node_name, "completed", {"processed_components": len(attribute_results)}, {"attribute_results": attribute_results})
            
        elif node_name == "InferDimensions":
            # Component dimensions workflow - Step 3
            attribute_results = state.results.get("attribute_results", {})
            if not attribute_results:
                raise ValueError("Attribute results not found. Run ScrapeAttributes first.")
                
            from nodes.component_dimensions.infer_dimensions_node import InferDimensionsNode
            infer_node = InferDimensionsNode(calculator.llm)
            
            dimension_results = {}
            for ref_id, attr_state in attribute_results.items():
                result_state = await loop.run_in_executor(executor, infer_node.execute, attr_state)
                dimension_results[ref_id] = result_state
            
            state.results["dimension_results"] = dimension_results
            await send_node_update(project_id, node_name, "completed", {"processed_components": len(dimension_results)}, {"dimension_results": dimension_results})
            
        elif node_name == "WebSearch":
            # Pin diameter workflow - Step 1
            tht_components = state.results.get("tht_components", [])
            if not tht_components:
                raise ValueError("THT components not found. Run ExtractTHTComponents first.")
                
            from nodes.pin_diameter.web_search_node import WebSearchNode
            web_search_node = WebSearchNode(calculator.llm)
            
            web_search_results = {}
            for component in tht_components:
                ref_id = component.get('ref_id')
                manufacturer = component.get('manufacturer_name', 'Unknown')  # Fixed key name
                part_number = component.get('manufacturer_part_number', 'Unknown')
                
                # Initialize state for pin diameter workflow
                search_state = {
                    "ref_id": ref_id,
                    "manufacturer_name": manufacturer,
                    "manufacturer_part_number": part_number,
                    "retry_count": 0,
                    "max_retries": 2,
                    "candidate_pdf_urls": [],
                    "search_results": []
                }
                
                result_state = await loop.run_in_executor(executor, web_search_node.execute, search_state)
                web_search_results[ref_id] = result_state
            
            state.results["web_search_results"] = web_search_results
            await validate_and_update_node_status(project_id, node_name, tht_components, web_search_results)
            
        elif node_name == "ScrapePdf":
            # Pin diameter workflow - Step 2
            web_search_results = state.results.get("web_search_results", {})
            if not web_search_results:
                raise ValueError("Web search results not found. Run WebSearch first.")
                
            from nodes.pin_diameter.scrape_pdf_node import ScrapePdfNode
            pdf_scrape_node = ScrapePdfNode(calculator.llm, str(calculator.project_dir))
            
            pdf_results = {}
            for ref_id, search_state in web_search_results.items():
                result_state = await loop.run_in_executor(executor, pdf_scrape_node.execute, search_state)
                pdf_results[ref_id] = result_state
            
            state.results["pdf_scrape_results"] = pdf_results
            await validate_and_update_node_status(project_id, node_name, web_search_results, pdf_results)
            
        elif node_name == "PinDiameterFromImage":
            # Pin diameter workflow - Step 3
            pdf_results = state.results.get("pdf_scrape_results", {})
            if not pdf_results:
                raise ValueError("PDF results not found. Run ScrapePdf first.")
                
            from nodes.pin_diameter.pin_diameter_from_image_node import PinDiameterFromImageNode
            extract_node = PinDiameterFromImageNode(calculator.llm, calculator.llm_vision)
            
            pin_diameter_results = {}
            for ref_id, pdf_state in pdf_results.items():
                result_state = await loop.run_in_executor(executor, extract_node.execute, pdf_state)
                pin_diameter_results[ref_id] = result_state
            
            state.results["pin_diameter_results"] = pin_diameter_results
            await send_node_update(project_id, node_name, "completed", {"processed_components": len(pin_diameter_results)}, {"pin_diameter_results": pin_diameter_results})
            
        elif node_name == "MatchPinsToHoles":
            # Get required data
            tht_components = state.results.get("tht_components", [])
            positions = state.results.get("positions", {})
            holes = state.results.get("holes", {})
            dimension_results = state.results.get("dimension_results", {})
            pin_diameter_results = state.results.get("pin_diameter_results", {})
            
            if not all([tht_components, holes]):
                raise ValueError("Missing required data. Ensure previous nodes have completed successfully.")
            
            # Format data for match_pins_node
            component_width_and_length_results = None
            pin_diameter_list = []
            
            for component in tht_components:
                ref_id = component.get('ref_id')
                
                # Get dimensions
                dims = dimension_results.get(ref_id, {}).get('dimensions', {})
                width = dims.get('width', 5.0)  # Default values
                length = dims.get('length', 5.0)
                
                # Get pin diameter
                pin_data = pin_diameter_results.get(ref_id, {})
                pin_diameter = pin_data.get('pin_diameter', 0.5)  # Default value
                
                if component_width_and_length_results is None:
                    component_width_and_length_results = {"width": width, "length": length}
                
                pin_diameter_list.append({
                    "ref_id": ref_id,
                    "pin_diameter": pin_diameter
                })
            
            result = await loop.run_in_executor(executor, calculator.match_pins_node, 
                                             tht_components, holes, positions, 
                                             component_width_and_length_results, pin_diameter_list)
            state.results["matches"] = result
            await send_node_update(project_id, node_name, "completed", 
                                 {"components": len(tht_components)}, {"matches": result})
            
        elif node_name == "CalculateSolderVolume":
            # Final calculation step
            matches = state.results.get("matches", [])
            if not matches:
                raise ValueError("Pin-to-hole matches not found. Run MatchPinsToHoles first.")
                
            result = await loop.run_in_executor(executor, calculator.calculate_volume_node, matches)
            state.results["final_results"] = result
            await send_node_update(project_id, node_name, "completed", 
                                 {"matches": len(matches)}, {"final_results": result})
        else:
            # For nodes not yet implemented in single execution
            raise ValueError(f"Single execution not yet implemented for node: {node_name}")
        
        # Update node index if executing in sequence
        node_index = state.nodes.index(node_name)
        logger.info(f"Node {node_name} completed. Node index: {node_index}, Current index: {state.current_node_index}")
        if node_index == state.current_node_index:
            state.current_node_index += 1
            logger.info(f"Updated current_node_index to: {state.current_node_index}")
        
        # Broadcast state update
        await broadcast_to_project(project_id, {
            "type": "workflow_state_updated",
            "current_node_index": state.current_node_index,
            "completed_nodes": [node for i, node in enumerate(state.nodes) if i < state.current_node_index]
        })
        
    except Exception as e:
        logger.error(f"Error executing node {node_name}: {e}")
        await send_node_update(project_id, node_name, "error", {}, None)
        await broadcast_to_project(project_id, {
            "type": "node_error",
            "node_name": node_name,
            "error": str(e)
        })


async def execute_analysis_workflow(project_id: str, project_dir: str):
    """Execute the analysis workflow with real-time updates"""
    
    # Define the workflow nodes - includes subdivided component data extraction
    nodes = [
        "IdentifyRelevantFiles",
        "ExtractTHTComponents",
        "ExtractComponentPositions",
        "ExtractLayerThickness",
        "ExtractHoleDiameters",
        "ExtractHolePositions",
        "SearchUrls",
        "ScrapeAttributes",
        "InferDimensions",
        "WebSearch",
        "ScrapePdf",
        "PinDiameterFromImage",
        "MatchPinsToHoles",
        "CalculateSolderVolume"
    ]
    
    # Initialize workflow state if not already present
    if project_id not in workflow_states:
        workflow_states[project_id] = WorkflowState(
            project_id=project_id,
            nodes=nodes,
            mode=ExecutionMode.STEP_BY_STEP,  # Default to step-by-step mode for individual node control
            node_dependencies=get_node_dependencies()
        )
    else:
        # Update nodes list if workflow state already exists
        workflow_states[project_id].nodes = nodes
        workflow_states[project_id].node_dependencies = get_node_dependencies()
    
    state = workflow_states[project_id]
    
    logger.info(f"Starting workflow for project {project_id} in mode: {state.mode}")
    
    try:
        # Initialize all nodes as pending
        await broadcast_to_project(project_id, {
            "type": "workflow_start",
            "nodes": nodes,
            "mode": state.mode.value
        })
        
        calculator = THTSolderCalculator(project_dir)
        state.calculator = calculator  # Store calculator in state
        
        # Check execution mode
        if state.mode == ExecutionMode.STEP_BY_STEP:
            logger.info(f"Step-by-step mode detected for project {project_id}, waiting for user input")
            # In step-by-step mode, wait for user to trigger node execution
            await broadcast_to_project(project_id, {
                "type": "workflow_ready",
                "message": "Workflow ready for step-by-step execution. Use Execute Next Node to continue."
            })
            return  # Don't execute automatically
        
        # Execute workflow with tracking (automatic mode)
        results = await execute_with_tracking(calculator, project_id, nodes)
        
        # Convert results to JSON-serializable format
        serializable_results = {}
        for key, value in results.items():
            try:
                # Handle dataclasses
                if is_dataclass(value):
                    serializable_results[key] = asdict(value)
                # Try to convert Pydantic models or other objects to dict
                elif hasattr(value, 'model_dump'):
                    serializable_results[key] = value.model_dump()
                elif hasattr(value, 'dict'):
                    serializable_results[key] = value.dict()
                elif isinstance(value, list):
                    serializable_results[key] = [
                        asdict(item) if is_dataclass(item) else
                        item.model_dump() if hasattr(item, 'model_dump') else 
                        item.dict() if hasattr(item, 'dict') else 
                        item for item in value
                    ]
                else:
                    serializable_results[key] = value
            except Exception as e:
                logger.warning(f"Could not serialize {key}: {e}")
                serializable_results[key] = str(value)
        
        # Send completion message
        await broadcast_to_project(project_id, {
            "type": "workflow_complete",
            "results": serializable_results
        })
        logger.info(f"Workflow complete for project {project_id}. Results keys: {serializable_results.keys()}")
        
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
        
        # Nodes 2-6: Execute in parallel with dependencies
        # First batch: Nodes that only depend on files (can run in parallel)
        parallel_batch_1 = []
        
        # Node 2: Extract THT components
        async def extract_tht():
            await send_node_update(project_id, nodes[1], "running", {"bom_file": files['bom']})
            result = await loop.run_in_executor(
                executor, 
                calculator.extract_tht_components_node,
                files['bom']
            )
            await send_node_update(project_id, nodes[1], "completed", 
                                 {"bom_file": files['bom']}, 
                                 {"tht_components": result if result else []})
            return ('tht_components', result)
        
        # Node 3: Extract component positions
        async def extract_positions():
            await send_node_update(project_id, nodes[2], "running", {"pick_place_file": files['pick_and_place']})
            result = await loop.run_in_executor(
                executor,
                calculator.extract_positions_node,
                files['pick_and_place']
            )
            await send_node_update(project_id, nodes[2], "completed",
                                 {"pick_place_file": files['pick_and_place']},
                                 {"positions": result if result else {}})
            return ('positions', result)
        
        # Node 4: Extract layer thickness
        async def extract_layer_thickness():
            await send_node_update(project_id, nodes[3], "running", {"layer_stack_file": files['layer_stack']})
            result = await loop.run_in_executor(
                executor,
                calculator.extract_layer_thickness_node,
                files['layer_stack']
            )
            calculator.layer_thickness = result
            await send_node_update(project_id, nodes[3], "completed",
                                 {"layer_stack_file": files['layer_stack']},
                                 {"layer_thickness": result})
            return ('layer_thickness', result)
        
        # Node 5: Extract hole diameters
        async def extract_diameters():
            await send_node_update(project_id, nodes[4], "running", {"drill_diameters_file": files['drill_diameters']})
            result = await loop.run_in_executor(
                executor,
                calculator.extract_hole_diameters_node,
                files['drill_diameters']
            )
            await send_node_update(project_id, nodes[4], "completed",
                                 {"drill_diameters_file": files['drill_diameters']},
                                 {"diameters": result if result else {}})
            return ('diameters', result)
        
        # Execute first batch in parallel
        parallel_batch_1 = [
            extract_tht(),
            extract_positions(),
            extract_layer_thickness(),
            extract_diameters()
        ]
        
        results_batch_1 = await asyncio.gather(*parallel_batch_1, return_exceptions=True)
        
        # Process batch 1 results
        results = {"files": files}
        diameters = None
        layer_thickness = None
        
        for item in results_batch_1:
            if isinstance(item, Exception):
                logger.error(f"Error in batch 1: {item}")
                continue
            key, value = item
            results[key] = value
            if key == 'diameters':
                diameters = value
            elif key == 'layer_thickness':
                layer_thickness = value
        
        # Node 6: Extract hole positions (depends on diameters and layer_thickness)
        async def extract_hole_positions():
            await send_node_update(project_id, nodes[5], "running", 
                                 {"drill_positions_file": files['drill_positions'],
                                  "diameters": diameters if diameters else {},
                                  "layer_thickness": layer_thickness})
            
            from nodes.extract_hole_diameters_and_positions_node import ExtractHolePositionsNode
            
            def run_extract():
                hole_positions_node = ExtractHolePositionsNode(
                    project_dir=Path(calculator.project_dir),
                    llm_json=calculator.llm_json,
                    layer_thickness=layer_thickness or 1.6  # Default if not available
                )
                return hole_positions_node(
                    drill_positions_file=files['drill_positions'],
                    diameters=diameters or {}
                )
            
            result = await loop.run_in_executor(executor, run_extract)
            await send_node_update(project_id, nodes[5], "completed",
                                 {"drill_positions_file": files['drill_positions']},
                                 {"holes": result if result else []})
            return ('holes', result)
        
        # Execute node 6 after batch 1 completes
        try:
            holes_key, holes_value = await extract_hole_positions()
            results[holes_key] = holes_value
            calculator.holes = holes_value  # Store in calculator for later use
        except Exception as e:
            logger.error(f"Error extracting hole positions: {e}")
            # Continue even if hole positions fail
        
        # Component data workflows executed in parallel branches
        
        # Dimension workflow nodes (sequential)
        async def search_urls():
            await send_node_update(project_id, nodes[6], "running", 
                                 {"tht_components": results.get('tht_components', [])})
            
            def run_search():
                from nodes.component_dimensions.search_urls_node import SearchUrlsNode
                tht_components = results.get('tht_components', [])
                all_search_results = {}
                
                search_node = SearchUrlsNode(model="gpt-4o")
                
                for comp in tht_components:
                    manufacturer = comp.get('manufacturer_name', '')
                    part_number = comp.get('manufacturer_part_number', '')
                    ref_id = comp.get('ref_id', '')
                    
                    if manufacturer and part_number:
                        state = {
                            "manufacturer": manufacturer,
                            "part_number": part_number,
                            "search_query": "",
                            "candidate_urls": []
                        }
                        result_state = search_node.execute(state)
                        all_search_results[ref_id] = result_state
                
                return all_search_results
            
            result = await loop.run_in_executor(executor, run_search)
            await send_node_update(project_id, nodes[6], "completed",
                                 {"tht_components": results.get('tht_components', [])},
                                 {"url_search_results": result})
            return ('url_search_results', result)
        
        async def scrape_attributes():
            await send_node_update(project_id, nodes[7], "running", 
                                 {"url_search_results": results.get('url_search_results', {})})
            
            def run_scrape():
                from nodes.component_dimensions.scrape_attributes_node import ScrapeAttributesNode
                url_results = results.get('url_search_results', {})
                all_attribute_results = {}
                
                scrape_node = ScrapeAttributesNode(calculator.llm_json)
                
                for ref_id, search_state in url_results.items():
                    if search_state.get('candidate_urls'):
                        attribute_state = scrape_node.execute(search_state)
                        all_attribute_results[ref_id] = attribute_state
                    else:
                        # No URLs found, pass through the state
                        all_attribute_results[ref_id] = search_state
                
                return all_attribute_results
            
            result = await loop.run_in_executor(executor, run_scrape)
            await send_node_update(project_id, nodes[7], "completed",
                                 {"url_search_results": results.get('url_search_results', {})},
                                 {"attribute_results": result})
            return ('attribute_results', result)
        
        async def infer_dimensions():
            await send_node_update(project_id, nodes[8], "running", 
                                 {"attribute_results": results.get('attribute_results', {})})
            
            def run_infer():
                from nodes.component_dimensions.infer_dimensions_node import InferDimensionsNode
                attribute_results = results.get('attribute_results', {})
                all_dimension_results = {}
                
                infer_node = InferDimensionsNode(calculator.llm_json)
                
                for ref_id, attribute_state in attribute_results.items():
                    dimension_state = infer_node.execute(attribute_state)
                    all_dimension_results[ref_id] = dimension_state
                
                return all_dimension_results
            
            result = await loop.run_in_executor(executor, run_infer)
            await send_node_update(project_id, nodes[8], "completed",
                                 {"attribute_results": results.get('attribute_results', {})},
                                 {"dimension_results": result})
            return ('dimension_results', result)
        
        # Pin diameter workflow nodes (sequential)
        async def web_search():
            await send_node_update(project_id, nodes[9], "running", 
                                 {"tht_components": results.get('tht_components', [])})
            
            def run_web_search():
                from nodes.pin_diameter.web_search_node import WebSearchNode
                tht_components = results.get('tht_components', [])
                all_web_search_results = {}
                
                web_search_node = WebSearchNode(calculator.llm_vision)
                
                for comp in tht_components:
                    manufacturer = comp.get('manufacturer_name', '')
                    part_number = comp.get('manufacturer_part_number', '')
                    ref_id = comp.get('ref_id', '')
                    
                    logger.info(f"Processing web search for {ref_id}: {manufacturer} {part_number}")
                    
                    if manufacturer and part_number:
                        try:
                            state = {
                                "ref_id": ref_id,
                                "manufacturer_name": manufacturer,
                                "manufacturer_part_number": part_number,
                                "search_query": "",
                                "search_results": []
                            }
                            result_state = web_search_node.execute(state)
                            all_web_search_results[ref_id] = result_state
                            logger.info(f"Web search completed for {ref_id}")
                        except Exception as e:
                            logger.error(f"Web search failed for {ref_id}: {e}")
                            # Continue with empty results for this component
                            all_web_search_results[ref_id] = {
                                "ref_id": ref_id,
                                "manufacturer_name": manufacturer,
                                "manufacturer_part_number": part_number,
                                "search_query": "",
                                "search_results": []
                            }
                
                return all_web_search_results
            
            result = await loop.run_in_executor(executor, run_web_search)
            await send_node_update(project_id, nodes[9], "completed",
                                 {"tht_components": results.get('tht_components', [])},
                                 {"web_search_results": result})
            return ('web_search_results', result)
        
        async def scrape_pdf():
            await send_node_update(project_id, nodes[10], "running", 
                                 {"web_search_results": results.get('web_search_results', {})})
            
            def run_scrape_pdf():
                from nodes.pin_diameter.scrape_pdf_node import ScrapePdfNode
                web_search_results = results.get('web_search_results', {})
                all_pdf_results = {}
                
                scrape_pdf_node = ScrapePdfNode(calculator.llm_vision)
                
                for ref_id, search_state in web_search_results.items():
                    try:
                        if search_state.get('search_results'):
                            logger.info(f"Scraping PDF for {ref_id}")
                            pdf_state = scrape_pdf_node.execute(search_state)
                            all_pdf_results[ref_id] = pdf_state
                            logger.info(f"PDF scrape completed for {ref_id}")
                        else:
                            # No PDFs found, pass through the state
                            logger.info(f"No PDFs found for {ref_id}, passing through state")
                            all_pdf_results[ref_id] = search_state
                    except Exception as e:
                        logger.error(f"PDF scraping failed for {ref_id}: {e}")
                        # Continue with empty state for this component
                        all_pdf_results[ref_id] = search_state
                
                return all_pdf_results
            
            result = await loop.run_in_executor(executor, run_scrape_pdf)
            await send_node_update(project_id, nodes[10], "completed",
                                 {"web_search_results": results.get('web_search_results', {})},
                                 {"pdf_scrape_results": result})
            return ('pdf_scrape_results', result)
        
        async def pin_diameter_from_image():
            await send_node_update(project_id, nodes[11], "running", 
                                 {"pdf_scrape_results": results.get('pdf_scrape_results', {})})
            
            def run_pin_diameter():
                from nodes.pin_diameter.pin_diameter_from_image_node import PinDiameterFromImageNode
                pdf_results = results.get('pdf_scrape_results', {})
                all_pin_diameter_results = {}
                
                pin_diameter_node = PinDiameterFromImageNode(calculator.llm_json, calculator.llm_vision)
                
                for ref_id, pdf_state in pdf_results.items():
                    try:
                        logger.info(f"Extracting pin diameter from image for {ref_id}")
                        logger.info(f"PDF state for {ref_id}: {pdf_state}")
                        pin_diameter_state = pin_diameter_node.execute(pdf_state)
                        all_pin_diameter_results[ref_id] = pin_diameter_state
                        logger.info(f"Pin diameter extraction completed for {ref_id}: {pin_diameter_state.get('pin_diameter', 'N/A')}")
                    except Exception as e:
                        logger.error(f"Pin diameter extraction failed for {ref_id}: {e}")
                        import traceback
                        logger.error(f"Pin diameter extraction traceback for {ref_id}: {traceback.format_exc()}")
                        # Continue with default pin diameter for this component
                        all_pin_diameter_results[ref_id] = {
                            **pdf_state,
                            "pin_diameter": 0.0
                        }
                
                return all_pin_diameter_results
            
            result = await loop.run_in_executor(executor, run_pin_diameter)
            await send_node_update(project_id, nodes[11], "completed",
                                 {"pdf_scrape_results": results.get('pdf_scrape_results', {})},
                                 {"pin_diameter_results": result})
            return ('pin_diameter_results', result)
        
        # Node 12: Match Pins to Holes
        async def match_pins_to_holes():
            await send_node_update(project_id, nodes[12], "running", 
                                 {"dimension_results": results.get('dimension_results', {}),
                                  "pin_diameter_results": results.get('pin_diameter_results', {}),
                                  "holes": calculator.holes,
                                  "positions": results.get('positions', {})})
            
            def run_match():
                dimension_results = results.get('dimension_results', {})
                pin_diameter_results = results.get('pin_diameter_results', {})
                positions = results.get('positions', {})
                
                logger.info(f"Matching pins to holes: {len(dimension_results)} dimension results, {len(pin_diameter_results)} pin diameter results")
                
                # Build component objects for matching
                from models import THTComponent
                calculator.tht_components = []
                component_width_and_length_results = None
                pin_diameter_results_list = []
                
                # Combine dimension and pin diameter results
                all_ref_ids = set(dimension_results.keys()) | set(pin_diameter_results.keys())
                
                for ref_id in all_ref_ids:
                    dimension_state = dimension_results.get(ref_id, {})
                    pin_diameter_state = pin_diameter_results.get(ref_id, {})
                    
                    dimensions = dimension_state.get('dimensions', {})
                    width = dimensions.get('width', 0)
                    length = dimensions.get('length', 0)
                    pin_diameter = pin_diameter_state.get('pin_diameter', 0.0)
                    
                    # Debug logging to see what we're getting
                    logger.info(f"Component {ref_id}: width={width}, length={length}, pin_diameter={pin_diameter}")
                    
                    if component_width_and_length_results is None:
                        component_width_and_length_results = {
                            "width": width,
                            "length": length,
                        }
                    
                    pin_diameter_results_list.append({
                        "ref_id": ref_id,
                        "pin_diameter": pin_diameter
                    })
                    
                    new_component = THTComponent(
                        ref_id=ref_id,
                        center_x=positions.get(ref_id, {}).get('x', 0),
                        center_y=positions.get(ref_id, {}).get('y', 0),
                        width=width,
                        length=length,
                        pins=[{'diameter': pin_diameter}]
                    )
                    calculator.tht_components.append(new_component)
                
                # Perform matching
                matches = calculator.match_pins_node(
                    tht_components=calculator.tht_components,
                    holes=calculator.holes,
                    component_center_positions=positions,
                    component_width_and_length_results=component_width_and_length_results,
                    pin_diameter_results=pin_diameter_results_list
                )
                return matches
            
            result = await loop.run_in_executor(executor, run_match)
            await send_node_update(project_id, nodes[12], "completed",
                                 {"tht_components": calculator.tht_components,
                                  "holes": calculator.holes},
                                 {"matches": result if result else []})
            return ('matches', result)
        
        # Node 13: Calculate Solder Volume
        async def calculate_solder_volume():
            await send_node_update(project_id, nodes[13], "running", 
                                 {"matches": results.get('matches', [])})
            
            def run_calculate():
                matches = results.get('matches', [])
                return calculator.calculate_volume_node(matches=matches)
            
            result = await loop.run_in_executor(executor, run_calculate)
            await send_node_update(project_id, nodes[13], "completed",
                                 {"matches": results.get('matches', [])},
                                 {"solder_volumes": result if result else []})
            return ('solder_volumes', result)
        
        # Execute dimension workflow sequentially
        try:
            logger.info("Starting dimension workflow")
            url_search_key, url_search_value = await search_urls()
            results[url_search_key] = url_search_value
            logger.info(f"URL search completed with {len(url_search_value)} results")
            
            attribute_key, attribute_value = await scrape_attributes()
            results[attribute_key] = attribute_value
            logger.info(f"Attribute scraping completed with {len(attribute_value)} results")
            
            dimension_key, dimension_value = await infer_dimensions()
            results[dimension_key] = dimension_value
            logger.info(f"Dimension inference completed with {len(dimension_value)} results")
        except Exception as e:
            logger.error(f"Error in dimension workflow: {e}")
            # Set empty dimension results to ensure consistency
            results['url_search_results'] = {}
            results['attribute_results'] = {}
            results['dimension_results'] = {}
        
        # Execute pin diameter workflow sequentially  
        try:
            logger.info("Starting pin diameter workflow")
            web_search_key, web_search_value = await web_search()
            results[web_search_key] = web_search_value
            logger.info(f"Web search completed with {len(web_search_value)} results")
            
            pdf_key, pdf_value = await scrape_pdf()
            results[pdf_key] = pdf_value
            logger.info(f"PDF scraping completed with {len(pdf_value)} results")
            
            pin_diameter_key, pin_diameter_value = await pin_diameter_from_image()
            results[pin_diameter_key] = pin_diameter_value
            logger.info(f"Pin diameter extraction completed with {len(pin_diameter_value)} results")
            
            # Debug: Print pin diameter results
            for ref_id, result in pin_diameter_value.items():
                pin_diameter = result.get('pin_diameter', 'N/A')
                logger.info(f"Final pin diameter for {ref_id}: {pin_diameter}")
                
        except Exception as e:
            logger.error(f"Error in pin diameter workflow: {e}")
            import traceback
            logger.error(f"Pin diameter workflow traceback: {traceback.format_exc()}")
            # Set empty pin diameter results to ensure consistency
            results['web_search_results'] = {}
            results['pdf_scrape_results'] = {}
            results['pin_diameter_results'] = {}
        
        # Wait for both workflows to complete before proceeding
        logger.info("Both component data workflows completed. Proceeding to match pins to holes.")
        logger.info(f"Available results keys: {list(results.keys())}")
        logger.info(f"Dimension results available: {'dimension_results' in results}")
        logger.info(f"Pin diameter results available: {'pin_diameter_results' in results}")
        
        # Execute remaining nodes sequentially - only after both workflows are done
        try:
            matches_key, matches_value = await match_pins_to_holes()
            results[matches_key] = matches_value
        except Exception as e:
            logger.error(f"Error matching pins to holes: {e}")
            raise
        
        try:
            volumes_key, volumes_value = await calculate_solder_volume()
            results[volumes_key] = volumes_value
        except Exception as e:
            logger.error(f"Error calculating solder volumes: {e}")
            raise
        
        return results
        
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


def serialize_data(data: Any) -> Any:
    """Recursively serialize data, converting dataclasses to dicts"""
    if data is None:
        return None
    if isinstance(data, bytes):
        return f"<bytes: {len(data)} bytes>"  # Handle bytes objects
    if is_dataclass(data):
        return asdict(data)
    if isinstance(data, list):
        return [serialize_data(item) for item in data]
    if isinstance(data, dict):
        return {key: serialize_data(value) for key, value in data.items()}
    # Handle other non-serializable types
    try:
        import json
        json.dumps(data)
        return data
    except (TypeError, ValueError):
        return str(data)  # Fallback to string representation


async def send_node_update(project_id: str, node_name: str, status: str, 
                          input_data: Dict = None, output_data: Any = None):
    """Send node status update via WebSocket"""
    message = {
        "type": "node_update",
        "node_name": node_name,
        "status": status,
        "input_data": serialize_data(input_data or {}),
        "output_data": serialize_data(output_data),
        "timestamp": datetime.now().isoformat()
    }
    await broadcast_to_project(project_id, message)


async def execute_node_with_input(project_id: str, node_name: str, input_data: Dict[str, Any]) -> bool:
    """Execute a specific node with manual input data"""
    try:
        if project_id not in workflow_states:
            logger.error(f"Project {project_id} not found in workflow_states")
            return False
            
        state = workflow_states[project_id]
        calculator = state.calculator
        
        if not calculator:
            logger.error(f"Calculator not initialized for project {project_id}")
            return False
        
        # Broadcast that node is starting
        await broadcast_to_project(project_id, {
            "type": "node_update", 
            "node_name": node_name,
            "status": "running",
            "input_data": input_data,
            "timestamp": datetime.now().isoformat()
        })
        
        # Execute the node with manual input
        result = None
        
        if node_name == "IdentifyRelevantFiles":
            # Accept 'project_dir' (preferred) or legacy 'project_zip_path' key
            raw_path = input_data.get('project_dir') or input_data.get('project_zip_path', '')

            from pathlib import Path as _Path
            from nodes.identify_relevant_files_node import IdentifyRelevantFilesNode as _IRFNode

            if raw_path:
                resolved_path = _Path(raw_path)

                # If a ZIP file was provided, extract it into this project's directory first
                if resolved_path.suffix.lower() == '.zip':
                    project_extract_dir = PROJECTS_DIR / project_id
                    project_extract_dir.mkdir(parents=True, exist_ok=True)
                    try:
                        with zipfile.ZipFile(resolved_path, 'r') as zip_ref:
                            zip_ref.extractall(project_extract_dir)
                        logger.info(f"Extracted ZIP {resolved_path} to {project_extract_dir}")
                    except zipfile.BadZipFile as exc:
                        raise ValueError(f"Invalid ZIP file: {resolved_path}") from exc
                    resolved_path = project_extract_dir

                if not resolved_path.is_dir():
                    raise FileNotFoundError(f"project_dir is not a directory: {resolved_path}")
            else:
                # No path supplied — fall back to the project directory that was set up on upload
                resolved_path = _Path(calculator.project_dir)

            node = _IRFNode(project_dir=resolved_path, llm_json=calculator.llm_json)
            result = node()
            
        elif node_name == "ExtractTHTComponents":
            # Accept dedicated 'bom_file' key OR the 'bom' key that comes from
            # an IdentifyRelevantFiles-style dict (e.g. {bom, pick_and_place, ...})
            bom_file = input_data.get('bom_file') or input_data.get('bom', '')

            # If the user passed a full file-identification dict (all five file keys),
            # store it in state.results['files'] so downstream nodes can find their
            # files without requiring a separate IdentifyRelevantFiles manual input.
            file_id_keys = {'bom', 'pick_and_place', 'layer_stack', 'drill_diameters', 'drill_positions'}
            if file_id_keys.issubset(input_data.keys()) and 'files' not in state.results:
                state.results['files'] = input_data
                logger.info(f"Stored file identification dict in state.results['files'] from ExtractTHTComponents manual input")

            result = calculator.extract_tht_components_node(bom_file)
            
        elif node_name == "ExtractComponentPositions":
            # For ExtractComponentPositions, the input should be the pick & place file path
            pick_place_file = input_data.get('pick_place_file', '')
            result = calculator.extract_component_positions_node(pick_place_file)
            
        elif node_name == "ExtractLayerThickness":
            # For ExtractLayerThickness, the input should be the layer stack file path
            layer_stack_file = input_data.get('layer_stack_file', '')
            result = calculator.extract_layer_thickness_node(layer_stack_file)
            
        elif node_name == "ExtractHoleDiameters":
            # For ExtractHoleDiameters, the input should be the drill diameters file path
            drill_diameters_file = input_data.get('drill_diameters_file', '')
            result = calculator.extract_hole_diameters_node(drill_diameters_file)
            
        elif node_name == "ExtractHolePositions":
            # For ExtractHolePositions, the input should be the drill positions file path
            drill_positions_file = input_data.get('drill_positions_file', '')
            result = calculator.extract_hole_positions_node(drill_positions_file)
        
        # Add other node executions as needed...
        else:
            logger.warning(f"Manual execution not implemented for node: {node_name}")
            result = input_data  # Use input as output for unimplemented nodes
        
        # Store the result
        if result is not None:
            result_key = get_result_key_for_node(node_name)
            state.results[result_key] = result
            
            # Update validation status
            state.node_validations[node_name] = {
                "is_successful": True,
                "missing_fields": [],
                "validation_message": "Executed with manual input data",
                "manual_input": True
            }
            
            # Broadcast success
            await broadcast_to_project(project_id, {
                "type": "node_update",
                "node_name": node_name, 
                "status": "completed",
                "input_data": input_data,
                "output_data": result,
                "manual_input": True,
                "timestamp": datetime.now().isoformat()
            })
            
            return True
        else:
            # Broadcast error
            await broadcast_to_project(project_id, {
                "type": "node_update",
                "node_name": node_name,
                "status": "error", 
                "input_data": input_data,
                "error_message": f"Failed to execute {node_name} with manual input",
                "timestamp": datetime.now().isoformat()
            })
            
            return False
            
    except Exception as e:
        logger.error(f"Error executing {node_name} with manual input: {e}")
        
        # Broadcast error
        await broadcast_to_project(project_id, {
            "type": "node_update",
            "node_name": node_name,
            "status": "error",
            "input_data": input_data,
            "error_message": str(e),
            "timestamp": datetime.now().isoformat()
        })
        
        return False


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8004)