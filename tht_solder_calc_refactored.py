"""
THT Solder Calculator - Refactored
Main orchestrator class that coordinates all processing nodes
"""
import logging
from pathlib import Path
from typing import List, Dict
from pprint import pformat

from langchain_openai import ChatOpenAI
from openai import OpenAI
from dotenv import load_dotenv

from models import THTComponent, Hole
from nodes import (
    IdentifyRelevantFilesNode,
    ExtractTHTComponentsNode,
    ExtractComponentPositionsNode,
    ExtractHolePositionsNode, # extract hole positions and diameters
    ExtractLayerThicknessNode,
    
    DimensionWorkflow,
    PinDiameterWorkflow, 

    
    MatchPinsToHolesNode,
    CalculateSolderVolumeNode,
)


load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class THTSolderCalculator:
    """Main orchestrator class to calculate solder volume for THT components"""

    def __init__(self, project_dir: str, llm_model: str = "gpt-4o-mini"):
        """
        Initialize the calculator with all required nodes

        Args:
            project_dir: Path to the project directory
            llm_model: Name of the LLM model to use
        """
        self.project_dir = Path(project_dir)

        # Initialize LLMs and OpenAI client
        self.llm = ChatOpenAI(model_name=llm_model, temperature=0)
        self.llm_json = ChatOpenAI(
            model_name=llm_model,
            temperature=0,
            model_kwargs={"response_format": {"type": "json_object"}}
        )
        self.openai_client = OpenAI()

        # State variables
        self.tht_components: List[THTComponent] = []
        self.holes: List[Hole] = []
        self.layer_thickness: float = 0.0
        self.DEFAULT_PIN_FACTOR = 0.7

        # Temp directory for datasheets
        self.temp_dir = self.project_dir
        self.temp_dir.mkdir(exist_ok=True)

        # Initialize all nodes
        self._initialize_nodes()

        logger.info("========================================")
        logger.info(f"THTSolderCalculator initialized for project: {self.project_dir}")

    def _initialize_nodes(self) -> None:
        """Initialize all processing nodes"""
        self.identify_files_node = IdentifyRelevantFilesNode(
            project_dir=self.project_dir,
            llm_json=self.llm_json
        )

        self.extract_tht_components_node = ExtractTHTComponentsNode(
            project_dir=self.project_dir,
            llm_json=self.llm_json
        )

        self.extract_positions_node = ExtractComponentPositionsNode(
            project_dir=self.project_dir,
            llm_json=self.llm_json
        )

        self.extract_hole_positions_and_diameters_node = ExtractHolePositionsNode(
            project_dir=self.project_dir,
            llm_json=self.llm_json
        )

        self.extract_layer_thickness_node = ExtractLayerThicknessNode(
            project_dir=self.project_dir,
            llm_json=self.llm_json
        )

        # Initialize workflow nodes
        self.dimension_workflow = DimensionWorkflow(llm=self.llm)
        
        # For pin diameter workflow, we need a vision-capable model
        self.llm_vision = ChatOpenAI(model_name="gpt-4o", temperature=0)
        pdf_images_dir = self.project_dir / "pdf_images"
        pdf_images_dir.mkdir(exist_ok=True)
        self.pin_diameter_workflow = PinDiameterWorkflow(
            llm=self.llm,
            llm_vision=self.llm_vision,
            pdf_images_dir=str(pdf_images_dir)
        )

        self.match_pins_node = MatchPinsToHolesNode(
            fallback_pin_factor=self.DEFAULT_PIN_FACTOR
        )

        self.calculate_volume_node = CalculateSolderVolumeNode()

    def extract_hole_diameters_node(self, drill_diameters_file: str) -> Dict[str, float]:
        """
        Extract hole diameters from drill diameters file
        This method extracts tool diameter mappings from the drill report file.
        For API compatibility.
        
        Args:
            drill_diameters_file: Name of the drill diameters file (e.g., .DRR)
            
        Returns:
            Dictionary mapping tool IDs to diameters in mm (e.g., {'T01': 0.7, 'T02': 1.1})
        """
        try:
            from langchain.prompts import PromptTemplate
            from langchain.output_parsers import StructuredOutputParser, ResponseSchema
            
            drill_path = self.project_dir / drill_diameters_file
            
            # Load file with encoding fallback
            encodings = ['utf-8', 'latin-1', 'windows-1252']
            content = None
            for encoding in encodings:
                try:
                    with open(drill_path, 'r', encoding=encoding) as f:
                        content = f.read()
                        logger.info(f"Loaded drill diameters file with encoding {encoding}")
                        break
                except UnicodeDecodeError:
                    continue

            if content is None:
                raise ValueError(f"Could not decode {drill_path}")

            # Define schema for JSON output
            schema = [
                ResponseSchema(
                    name="diameters",
                    description="Object mapping tool IDs (e.g., 'T01') to their diameters in millimeters",
                    type="object"
                )
            ]
            parser = StructuredOutputParser.from_response_schemas(schema)
            format_instructions = parser.get_format_instructions()

            prompt = PromptTemplate(
                input_variables=["content"],
                partial_variables={"format_instructions": format_instructions},
                template="""
                Analyze the following drill diameters file content (likely a drill report) and extract tool diameters.
                Look for tool definitions (e.g., 'T01 0.7mm (28mil)') and extract the diameter in millimeters.
                Return a JSON object with a single key 'diameters' mapping tool IDs (e.g., 'T01') to their diameters in millimeters.
                Ensure the output is a valid JSON object matching this schema:
                {format_instructions}
                Output only the JSON object, with no additional text or explanations.
                Content: {content}
                """
            )
            chain = prompt | self.llm_json | parser
            response = chain.invoke({"content": content})
            logger.info(f"Extracted diameters: {response['diameters']}")
            
            return response["diameters"]
            
        except Exception as e:
            logger.error(f"Error extracting hole diameters: {e}")
            raise

    def process(self, datasheet_paths: Dict[str, str] = None) -> List[Dict[str, float]]:
        """
        Main processing pipeline - orchestrates all nodes

        Args:
            datasheet_paths: Optional dictionary of datasheet paths (not used in refactored version)

        Returns:
            List of dictionaries containing solder volume calculations
        """
        try:
            logger.info("========================================")
            logger.info("Starting THT Solder Calculation Pipeline")
            logger.info("========================================")

            # Step 1: Identify relevant files
            files = self.identify_files_node()
            logger.info("files:\n%s", pformat(files))

            # Step 2: Extract data from various files
            tht_components_raw = self.extract_tht_components_node(bom_file=files['bom'])
            logger.info("tht_components_raw:\n%s", pformat(tht_components_raw))

            positions = self.extract_positions_node(pick_place_file=files['pick_and_place'])
            logger.info("positions:\n%s", pformat(positions))

            self.layer_thickness = self.extract_layer_thickness_node(layer_stack_file=files['layer_stack'])
            logger.info(f"layer_thickness: {self.layer_thickness}")

            # Step 3: Extract hole diameters
            diameters = self.extract_hole_diameters_node(drill_diameters_file=files['drill_diameters'])
            logger.info("diameters:\n%s", pformat(diameters))

            # Step 4: Extract hole positions (with layer_thickness)
            extract_hole_positions_node = ExtractHolePositionsNode(
                project_dir=self.project_dir,
                llm_json=self.llm_json,
                layer_thickness=self.layer_thickness
            )
            self.holes = extract_hole_positions_node(
                drill_positions_file=files['drill_positions'],
                diameters=diameters
            )
            logger.info(f"holes_assigned_length: {len(self.holes)}")

            pin_diameter_results = []
            component_width_and_length_results = None

            # Step 5 & 6: Process component data using new workflows
            for comp in tht_components_raw:
                ref_id = comp['ref_id']
                manufacturer = comp.get('manufacturer_name', '')
                part_number = comp.get('manufacturer_part_number', '')
                
                logger.info(f"Processing component {ref_id}: {manufacturer} {part_number}")
                
                # Extract dimensions using DimensionWorkflow
                dimension_state = self.dimension_workflow.execute(
                    manufacturer=manufacturer,
                    part_number=part_number
                )
                dimensions = dimension_state.get('dimensions', {})
                width = dimensions.get('width', 0)
                length = dimensions.get('length', 0)
                logger.info(f"Dimensions for {ref_id}: width={width}, length={length}")
                
                # Extract pin diameter using PinDiameterWorkflow
                pin_state = self.pin_diameter_workflow.execute(
                    ref_id=ref_id,
                    manufacturer_name=manufacturer,
                    manufacturer_part_number=part_number
                )
                pin_diameter = pin_state.get('pin_diameter', 0)
                logger.info(f"Pin diameter for {ref_id}: {pin_diameter}")

                # Capture global width/length once (MatchPinsToHolesNode expects a global dims object)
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
                self.tht_components.append(new_component)
                logger.info(f"added_tht_component: {new_component}")

            # Step 7: Match pins to holes
            matches = self.match_pins_node(
                tht_components=self.tht_components,
                holes=self.holes,
                component_center_positions=positions,
                component_width_and_length_results=component_width_and_length_results,
                pin_diameter_results=pin_diameter_results
            )
            logger.info("matches:\n%s", pformat(matches))

            # Step 8: Calculate solder volumes
            results = self.calculate_volume_node(matches=matches)
            logger.info("final_results:\n%s", pformat(results))
            logger.info("========================================")
            logger.info("THT Solder Calculation Pipeline Completed Successfully")
            logger.info("========================================")

            return results

        except Exception as e:
            logger.error(f"Error in processing pipeline: {e}")
            logger.error("========================================")
            raise
