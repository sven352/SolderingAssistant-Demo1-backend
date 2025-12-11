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
    ExtractLayerThicknessNode,
    ExtractHoleDiametersNode,
    ExtractHolePositionsNode,
    ExtractComponentDataNode,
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

        self.extract_layer_thickness_node = ExtractLayerThicknessNode(
            project_dir=self.project_dir,
            llm_json=self.llm_json
        )

        self.extract_hole_diameters_node = ExtractHoleDiametersNode(
            project_dir=self.project_dir,
            llm_json=self.llm_json
        )

        self.extract_component_data_node = ExtractComponentDataNode(
            project_dir=self.project_dir,
            llm_json=self.llm_json,
            openai_client=self.openai_client
        )

        self.match_pins_node = MatchPinsToHolesNode(
            default_pin_factor=self.DEFAULT_PIN_FACTOR
        )

        self.calculate_volume_node = CalculateSolderVolumeNode()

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

            diameters = self.extract_hole_diameters_node(drill_diameters_file=files['drill_diameters'])
            logger.info("diameters:\n%s", pformat(diameters))

            # Create extract_hole_positions_node with layer_thickness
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

            # Step 3 & 4: Process component data and create THTComponent objects
            for comp in tht_components_raw:
                ref_id = comp['ref_id']
                component_data = self.extract_component_data_node.execute(component_info=comp)
                logger.info(f"component_data_for_{ref_id}:\n{pformat(component_data)}")

                new_component = THTComponent(
                    ref_id=ref_id,
                    center_x=positions.get(ref_id, {}).get('x', 0),
                    center_y=positions.get(ref_id, {}).get('y', 0),
                    width=component_data['width'],
                    length=component_data['length'],
                    pins=[{'diameter': component_data['pin_diameter']}]
                )
                self.tht_components.append(new_component)
                logger.info(f"added_tht_component: {new_component}")

            # Step 5: Match pins to holes
            matches = self.match_pins_node(
                tht_components=self.tht_components,
                holes=self.holes
            )
            logger.info("matches:\n%s", pformat(matches))

            # Step 6: Calculate solder volumes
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
