"""
Node for extracting layer thickness from layer stack file
"""
import re
from typing import Dict
from pathlib import Path
from pprint import pformat
import logging

from langchain.prompts import PromptTemplate
from langchain.output_parsers import StructuredOutputParser, ResponseSchema
from langchain_openai import ChatOpenAI

from .base_node import BaseNode


logger = logging.getLogger(__name__)


class ExtractLayerThicknessNode(BaseNode):
    """
    Extracts PCB thickness from layer stack file
    """

    def __init__(self, project_dir: Path, llm_json: ChatOpenAI):
        """
        Initialize the node

        Args:
            project_dir: Path to the project directory
            llm_json: LLM instance configured for JSON output
        """
        super().__init__("ExtractLayerThickness")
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

    def execute(self, layer_stack_file: str) -> float:
        """
        Extract PCB thickness from layer stack file

        Args:
            layer_stack_file: Name of the layer stack file

        Returns:
            Total PCB thickness in millimeters
        """
        try:
            layer_stack_path = self.project_dir / layer_stack_file
            self.validate_path(layer_stack_path, is_file=True)

            # Load file with encoding fallback
            encodings = ['utf-8', 'latin-1', 'windows-1252']
            content = None
            for encoding in encodings:
                try:
                    with open(layer_stack_path, 'r', encoding=encoding) as f:
                        content = f.read()
                        logger.info(f"Loaded layer stack file with encoding {encoding} (truncated): {content[:100]}...")
                        break
                except UnicodeDecodeError:
                    logger.warning(f"Failed to load {layer_stack_path} with encoding {encoding}")
                    continue

            if content is None:
                raise ValueError(f"Could not decode {layer_stack_path} with tried encodings: {encodings}")

            # Define schema for JSON output
            schema = [
                ResponseSchema(
                    name="thickness_mm",
                    description="Total PCB thickness in millimeters",
                    type="number"
                )
            ]
            parser = StructuredOutputParser.from_response_schemas(schema)
            format_instructions = parser.get_format_instructions()

            prompt = PromptTemplate(
                input_variables=["content"],
                partial_variables={"format_instructions": format_instructions},
                template="""
                Analyze the following layer stack file content and extract the total PCB thickness.
                Sum the thicknesses of all relevant layers (e.g., solder, copper, dielectric, excluding overlays).
                Convert the total from mils to millimeters (1 mil = 0.0254 mm) if necessary.
                Return a JSON object with a single key 'thickness_mm' containing the total thickness in millimeters as a number.
                Ensure the output is a valid JSON object matching this schema:
                {format_instructions}
                Output only the JSON object, with no additional text or explanations.
                Content: {content}
                """
            )
            chain = prompt | self.llm_json | parser
            response = chain.invoke({"content": content})
            logger.info("layer_thickness_response:\n%s", pformat(response))

            # Extract thickness
            thickness = response["thickness_mm"]

            # Fallback parsing in case of malformed response
            if not isinstance(thickness, (int, float)):
                logger.warning(f"Unexpected thickness type: {type(thickness)}, attempting to parse")
                match = re.search(r'\d+\.\d+', str(thickness))
                if match:
                    thickness = float(match.group())
                    logger.info(f"Parsed thickness from string: {thickness}")
                else:
                    raise ValueError(f"Could not parse thickness from response: {response}")

            result = float(thickness)
            logger.info(f"layer_thickness: {result}")

            return result
        except Exception as e:
            logger.error(f"Error extracting layer thickness: {e}")
            raise
