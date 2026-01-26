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
from typing import Dict, List, Any
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import functools
from dataclasses import asdict, is_dataclass

from tht_solder_calc_refactored import THTSolderCalculator  # assumes same folder as api.py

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
    
    # Define the workflow nodes - matches refactored calculator
    nodes = [
        "IdentifyRelevantFiles",
        "ExtractTHTComponents",
        "ExtractComponentPositions",
        "ExtractLayerThickness",
        "ExtractHoleDiameters",
        "ExtractHolePositions",
        "ExtractComponentData",
        "MatchPinsToHoles",
        "CalculateSolderVolume"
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
        
        # Node 7: Extract Component Data (dimensions and pin diameter for each component)
        async def extract_component_data():
            await send_node_update(project_id, nodes[6], "running", 
                                 {"tht_components": results.get('tht_components', [])})
            
            def run_extract():
                tht_components_raw = results.get('tht_components', [])
                component_data_results = []
                
                for comp in tht_components_raw:
                    ref_id = comp.get('ref_id', '')
                    manufacturer = comp.get('manufacturer_name', '')
                    part_number = comp.get('manufacturer_part_number', '')
                    
                    # Extract dimensions using DimensionWorkflow
                    dimension_state = calculator.dimension_workflow.execute(
                        manufacturer=manufacturer,
                        part_number=part_number
                    )
                    dimensions = dimension_state.get('dimensions', {})
                    
                    # Extract pin diameter using PinDiameterWorkflow
                    pin_state = calculator.pin_diameter_workflow.execute(
                        ref_id=ref_id,
                        manufacturer_name=manufacturer,
                        manufacturer_part_number=part_number
                    )
                    
                    component_data_results.append({
                        'ref_id': ref_id,
                        'width': dimensions.get('width', 0),
                        'length': dimensions.get('length', 0),
                        'pin_diameter': pin_state.get('pin_diameter', 0)
                    })
                
                return component_data_results
            
            result = await loop.run_in_executor(executor, run_extract)
            await send_node_update(project_id, nodes[6], "completed",
                                 {"tht_components": results.get('tht_components', [])},
                                 {"component_data": result})
            return ('component_data', result)
        
        # Node 8: Match Pins to Holes
        async def match_pins_to_holes():
            await send_node_update(project_id, nodes[7], "running", 
                                 {"tht_components": calculator.tht_components,
                                  "holes": calculator.holes,
                                  "positions": results.get('positions', {})})
            
            def run_match():
                component_data = results.get('component_data', [])
                positions = results.get('positions', {})
                
                # Build component objects for matching
                from models import THTComponent
                calculator.tht_components = []
                component_width_and_length_results = None
                pin_diameter_results = []
                
                for comp_data in component_data:
                    ref_id = comp_data['ref_id']
                    width = comp_data['width']
                    length = comp_data['length']
                    pin_diameter = comp_data['pin_diameter']
                    
                    if component_width_and_length_results is None:
                        component_width_and_length_results = {
                            "width": width,
                            "length": length,
                        }
                    
                    pin_diameter_results.append({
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
                    pin_diameter_results=pin_diameter_results
                )
                return matches
            
            result = await loop.run_in_executor(executor, run_match)
            await send_node_update(project_id, nodes[7], "completed",
                                 {"tht_components": calculator.tht_components,
                                  "holes": calculator.holes},
                                 {"matches": result if result else []})
            return ('matches', result)
        
        # Node 9: Calculate Solder Volume
        async def calculate_solder_volume():
            await send_node_update(project_id, nodes[8], "running", 
                                 {"matches": results.get('matches', [])})
            
            def run_calculate():
                matches = results.get('matches', [])
                return calculator.calculate_volume_node(matches=matches)
            
            result = await loop.run_in_executor(executor, run_calculate)
            await send_node_update(project_id, nodes[8], "completed",
                                 {"matches": results.get('matches', [])},
                                 {"solder_volumes": result if result else []})
            return ('solder_volumes', result)
        
        # Execute remaining nodes sequentially
        try:
            comp_data_key, comp_data_value = await extract_component_data()
            results[comp_data_key] = comp_data_value
        except Exception as e:
            logger.error(f"Error extracting component data: {e}")
            raise
        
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
    if is_dataclass(data):
        return asdict(data)
    if isinstance(data, list):
        return [serialize_data(item) for item in data]
    if isinstance(data, dict):
        return {key: serialize_data(value) for key, value in data.items()}
    return data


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

