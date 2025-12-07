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
from models import Hole


logger = logging.getLogger(__name__)


class ExtractHolePositionsNode(BaseNode):
    """
    Extracts hole positions and combines with diameters from drill file (.TXT)
    """

    def __init__(self, project_dir: Path, llm_json: ChatOpenAI, layer_thickness: float):
        """
        Initialize the node

        Args:
            project_dir: Path to the project directory
            llm_json: LLM instance configured for JSON output
            layer_thickness: PCB thickness in millimeters
        """
        super().__init__("ExtractHolePositions")
        self.project_dir = project_dir
        self.llm_json = llm_json
        self.layer_thickness = layer_thickness

    def validate_path(self, path: Path, is_file: bool = False) -> None:
        """Validate if a path exists and is a directory or file"""
        if not path.exists():
            raise FileNotFoundError(f"Path does not exist: {path}")
        if is_file and not path.is_file():
            raise FileNotFoundError(f"Path is not a file: {path}")
        if not is_file and not path.is_dir():
            raise FileNotFoundError(f"Path is not a directory: {path}")

    def execute(self, drill_positions_file: str, diameters: Dict[str, float]) -> List[Hole]:
        """
        Extract hole positions and combine with diameters

        Args:
            drill_positions_file: Name of the drill positions file
            diameters: Dictionary mapping tool IDs to diameters

        Returns:
            List of Hole objects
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
                    name="holes",
                    description="List of objects with x, y, and tool_id properties",
                    type="array"
                )
            ]
            parser = StructuredOutputParser.from_response_schemas(schema)
            format_instructions = parser.get_format_instructions()

            prompt = PromptTemplate(
                input_variables=["content"],
                partial_variables={"format_instructions": format_instructions},
                template="""
                Analyze the following drill file content in Excellon format and extract hole positions (x, y) and tool IDs.
                The file contains:
                - Tool definitions (e.g., 'T01C0.7' for tool T01 with diameter 0.7 mm).
                - Hole coordinates (e.g., 'X-00037515Y-00053875T01' for x=-3.7515 mm, y=-5.3875 mm with tool T01).
                - Units as 'METRIC' (millimeters) or 'INCH' (convert to mm using 1 inch = 25.4 mm).
                - Coordinates in 4:4 format (e.g., 'X-00037515' = -3.7515 mm, divide by 10000).
                Return a JSON object with a single key 'holes' containing a list of objects with 'x', 'y', and 'tool_id' (e.g., 'T01') properties.
                Ensure the output is a valid JSON object matching this schema:
                {format_instructions}
                Output only the JSON object, with no additional text or explanations.
                Content: {content}
                """
            )
            chain = prompt | self.llm_json | parser
            response = chain.invoke({"content": content})
            logger.info("hole_positions_response:\n%s", pformat(response))
            holes_data = response["holes"]
            logger.info("holes_data:\n%s", pformat(holes_data))

            # Combine positions with diameters
            holes = [
                Hole(
                    x=float(h['x']),
                    y=float(h['y']),
                    diameter=diameters.get(h['tool_id'], 0.7),  # Default to 0.7 mm if tool_id not found
                    depth=self.layer_thickness
                ) for h in holes_data
            ]

            logger.info(f"holes_list_length: {len(holes)}")
            return holes
        except Exception as e:
            logger.error(f"Error extracting hole positions: {e}")
            raise
