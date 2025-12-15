"""
Node for extracting hole positions from drill positions file
"""
from typing import List, Dict
from pathlib import Path
from pprint import pformat
import logging

from langchain.prompts import PromptTemplate
from langchain.output_parsers import StructuredOutputParser, ResponseSchema
from langchain_openai import ChatOpenAI

from .base_node import BaseNode
try:
    from models import Hole
except ImportError:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from models import Hole


logger = logging.getLogger(__name__)


class ExtractHolePositionsNode(BaseNode):
    """
    Extracts hole positions
    """

    def __init__(self, project_dir: Path, llm_json: ChatOpenAI): # ,layer_thickness: float)
        """
        Initialize the node

        Args:
            project_dir: Path to the project directory
            llm_json: LLM instance configured for JSON output
        """
        super().__init__("ExtractHolePositions")
        self.project_dir = project_dir
        self.llm_json = llm_json


    def validate_path(self, path: Path, is_file: bool = False) -> None:
        """Validate if a path exists and is a directory or file"""
        if not path.exists():
            raise FileNotFoundError(f"Path does not exist: {path}")
        if is_file and not path.is_file():
            raise FileNotFoundError(f"Path is not a file: {path}")
        if not is_file and not path.is_dir():
            raise FileNotFoundError(f"Path is not a directory: {path}")

    def execute(self, drill_positions_file: str) -> List[Hole]:
        """
        Extract hole positions, tool IDs, and diameters from drill file

        Args:
            drill_positions_file: Name of the drill positions file

        Returns:
            List of Hole objects with x, y, diameter, layer_thickness, and tool_id
        """
        try:
            drill_path = self.project_dir / drill_positions_file
            self.validate_path(drill_path, is_file=True)

            # Load file with encoding fallback
            encodings = ['utf-8', 'latin-1', 'windows-1252']
            content = None
            for encoding in encodings:
                try:
                    with open(drill_path, 'r', encoding=encoding) as f:
                        content = f.read()
                        logger.info(f"Loaded drill positions file {drill_path} with encoding {encoding} (truncated): {content[:100]}...")
                        break
                except UnicodeDecodeError:
                    logger.warning(f"Failed to load {drill_path} with encoding {encoding}")
                    continue

            if content is None:
                raise ValueError(f"Could not decode {drill_path} with tried encodings: {encodings}")

            # Define schema for JSON output
            schema = [
                ResponseSchema(
                    name="tools",
                    description="Dictionary mapping tool IDs to diameters in mm (e.g., {'T01': 0.7, 'T02': 1.1})",
                    type="object"
                ),
                ResponseSchema(
                    name="holes",
                    description="List of objects with x, y, tool_id, and original_cord_value properties",
                    type="array"
                )
            ]
            parser = StructuredOutputParser.from_response_schemas(schema)
            format_instructions = parser.get_format_instructions()

            prompt = PromptTemplate(
                input_variables=["content"],
                partial_variables={"format_instructions": format_instructions},
                template="""
                Analyze the following drill file content in Excellon format and extract:
                1. Tool definitions with their diameters
                2. Hole positions with their associated tool IDs

                Pay close attention to the correct decimal place for the position coordinates!!!
                Pay close attetion to the correct signs for the position coordinates!!!

        

                The file contains:
                - Tool definitions (e.g., 'T01F00S00C0.7000' means tool T01 has diameter 0.7 mm)
                - Tool selection lines (e.g., 'T01' means subsequent holes use tool T01)
                - Hole coordinates (e.g., 'X-00037515Y-00053875' for x=-3.7515 mm, y=-5.3875 mm)
                - Units: 'METRIC' (millimeters) or 'INCH' (convert to mm: 1 inch = 25.4 mm)
                - Coordinate format: 4:4 (e.g., 'X-00037515' = -3.7515 mm, divide by 10000)
                
                Return a JSON object with:
                1. 'tools': Dictionary mapping tool IDs to diameters (e.g., {{"T01": 0.7, "T02": 1.1}})
                2. 'holes': List of objects with 'x', 'y', 'tool_id', and 'original_cord_value' properties
                
                Important: Track which tool is active and assign it to each hole coordinate.
                For each hole, also include the 'original_cord_value' which is the original coordinate string from the file (e.g., 'X-00037515Y-00053875').
                
                Ensure the output matches this schema:
                {format_instructions}
                
                Output only the JSON object, with no additional text.
                
                Content: {content}
                """
            )
            chain = prompt | self.llm_json | parser
            response = chain.invoke({"content": content})
            logger.info("hole_positions_response:\n%s", pformat(response))
            
            tools = response["tools"]
            holes_data = response["holes"]
            logger.info("tools:\n%s", pformat(tools))
            logger.info("holes_data:\n%s", pformat(holes_data))

            # Create Hole objects with tool_id and diameter
            holes = [
                Hole(
                    x=float(h['x']),
                    y=float(h['y']),
                    diameter=float(tools.get(h['tool_id'], 0)) if h.get('tool_id') else None,
                    tool_id=h.get('tool_id'),
                    layer_thickness=None,  # layer_thickness/Hole Depth can be set later if needed
                    original_cord_value=h.get('original_cord_value')
                ) for h in holes_data
            ]

            logger.info(f"holes_list_length: {len(holes)}")
            logger.info(f"tool_definitions: {len(tools)} tools extracted")
            return holes
        except Exception as e:
            logger.error(f"Error extracting hole positions: {e}")
            raise
