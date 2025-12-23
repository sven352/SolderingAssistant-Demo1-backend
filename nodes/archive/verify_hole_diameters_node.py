"""
Node for extracting hole diameters from drill diameters file
"""
from typing import Dict
from pathlib import Path
from pprint import pformat
import logging

from langchain.prompts import PromptTemplate
from langchain.output_parsers import StructuredOutputParser, ResponseSchema
from langchain_openai import ChatOpenAI

from ..base_node import BaseNode


logger = logging.getLogger(__name__)


class VerifyHoleDiametersNode(BaseNode):
    """
    Extracts hole diameters from drill diameters file (.DRR)
    """

    def __init__(self, project_dir: Path, llm_json: ChatOpenAI):
        """
        Initialize the node

        Args:
            project_dir: Path to the project directory
            llm_json: LLM instance configured for JSON output
        """
        super().__init__("ExtractHoleDiameters")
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

    def execute(self, drill_diameters_file: str) -> Dict[str, float]:
        """
        Extract hole diameters from drill diameters file

        Args:
            drill_diameters_file: Name of the drill diameters file

        Returns:
            Dictionary mapping tool IDs to their diameters in millimeters
        """
        try:
            drill_path = self.project_dir / drill_diameters_file
            self.validate_path(drill_path, is_file=True)

            # Load file with encoding fallback
            encodings = ['utf-8', 'latin-1', 'windows-1252']
            content = None
            for encoding in encodings:
                try:
                    with open(drill_path, 'r', encoding=encoding) as f:
                        content = f.read()
                        logger.info(f"Loaded drill diameters file {drill_path} with encoding {encoding} (truncated): {content[:100]}...")
                        break
                except UnicodeDecodeError:
                    logger.warning(f"Failed to load {drill_path} with encoding {encoding}")
                    continue

            if content is None:
                raise ValueError(f"Could not decode {drill_path} with tried encodings: {encodings}")

            # Define schema for JSON output
            schema = [
                ResponseSchema(
                    name="diameters",
                    description="Object mapping tool IDs (e.g., 'T1') to their diameters in millimeters",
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
                Look for tool definitions (e.g., 'T1 0.7mm (28mil)') and extract the diameter in millimeters.
                Return a JSON object with a single key 'diameters' mapping tool IDs (e.g., 'T1') to their diameters in millimeters.
                Ensure the output is a valid JSON object matching this schema:
                {format_instructions}
                Output only the JSON object, with no additional text or explanations.
                Content: {content}
                """
            )
            chain = prompt | self.llm_json | parser
            response = chain.invoke({"content": content})
            logger.info("hole_diameters_response:\n%s", pformat(response))
            diameters = response["diameters"]
            logger.info("diameters:\n%s", pformat(diameters))

            return {k: float(v) for k, v in diameters.items()}
        except Exception as e:
            logger.error(f"Error extracting hole diameters: {e}")
            raise

# Backwards compatibility: older code imported ExtractHoleDiametersNode
ExtractHoleDiametersNode = VerifyHoleDiametersNode
