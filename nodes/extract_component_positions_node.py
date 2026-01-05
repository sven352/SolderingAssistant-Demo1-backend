"""
Node for extracting component positions from pick-and-place file
"""
import csv
import pandas as pd
from typing import Dict
from pathlib import Path
from pprint import pformat
import logging

from langchain.prompts import PromptTemplate
from langchain.output_parsers import StructuredOutputParser, ResponseSchema
from langchain_openai import ChatOpenAI

from .base_node import BaseNode


logger = logging.getLogger(__name__)


class ExtractComponentPositionsNode(BaseNode):
    """
    Extracts component center positions and rotation from pick-and-place file
    """

    def __init__(self, project_dir: Path, llm_json: ChatOpenAI):
        """
        Initialize the node

        Args:
            project_dir: Path to the project directory
            llm_json: LLM instance configured for JSON output
        """
        super().__init__("ExtractComponentPositions")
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

    def execute(self, pick_place_file: str) -> Dict[str, Dict[str, float]]:
        """
        Extract component positions and rotation from pick-and-place file

        Args:
            pick_place_file: Name of the pick-and-place file

        Returns:
            Dictionary mapping component IDs to their x, y positions and rotation angle
            Format: {"component_id": {"x": float, "y": float, "rotation": float}}
        """
        try:
            pick_place_path = self.project_dir / pick_place_file
            self.validate_path(pick_place_path, is_file=True)

            # Prefer CSV, fallback to TXT
            content = None
            encodings = ['utf-8', 'latin-1', 'windows-1252']
            delimiter = None
            file_path = pick_place_path
            is_csv = pick_place_path.suffix.lower() == '.csv'

            # If CSV fails, try TXT
            alternative_file = pick_place_path.with_suffix('.txt' if is_csv else '.csv')
            files_to_try = [file_path]
            if alternative_file.exists():
                files_to_try.append(alternative_file)
                logger.info(f"Found alternative file: {alternative_file}")

            for current_path in files_to_try:
                logger.info(f"Attempting to load {current_path}")
                is_csv = current_path.suffix.lower() == '.csv'
                default_delimiter = ',' if is_csv else '\t'  # Default to comma for CSV, tab for TXT

                # Try to detect delimiter with each encoding
                detected_encoding = None
                delimiter = default_delimiter
                
                for encoding in encodings:
                    try:
                        with open(current_path, 'r', encoding=encoding) as f:
                            sample = f.read(8192)  # Read first 8KB
                            try:
                                sniffer = csv.Sniffer()
                                delimiter = sniffer.sniff(sample, delimiters=',;\t').delimiter
                                logger.info(f"Detected delimiter '{delimiter}' for {current_path} with encoding {encoding}")
                                detected_encoding = encoding
                                break
                            except csv.Error:
                                logger.warning(f"Could not detect delimiter for {current_path} with encoding {encoding}, using default: '{delimiter}'")
                                detected_encoding = encoding
                                delimiter = default_delimiter
                                break
                    except UnicodeDecodeError as e:
                        logger.warning(f"Failed to read {current_path} with encoding {encoding}: {e}")
                        continue

                # If delimiter detection failed for all encodings, still try to load with defaults
                if detected_encoding is None:
                    logger.warning(f"Could not detect delimiter/encoding for {current_path}, will try all encodings with default delimiter")
                    encodings_to_try = encodings
                else:
                    # Try detected encoding first, then fallback to others
                    encodings_to_try = [detected_encoding] + [enc for enc in encodings if enc != detected_encoding]

                # Try loading with pandas
                for encoding in encodings_to_try:
                    try:
                        df = pd.read_csv(
                            current_path,
                            encoding=encoding,
                            sep=delimiter,
                            skiprows=10,  # Skip header/metadata lines
                            comment='#',  # Skip comment lines
                            skip_blank_lines=True,
                            on_bad_lines='skip',  # Skip malformed lines
                            engine='python'
                        )
                        content = df.to_string()
                        logger.info(f"Loaded {current_path} with encoding {encoding} and delimiter '{delimiter}' (truncated): {content[:100]}...")
                        break
                    except (pd.errors.ParserError, UnicodeDecodeError) as e:
                        logger.warning(f"Failed to load {current_path} with encoding {encoding} and delimiter '{delimiter}': {e}")
                        continue

                if content is not None:
                    break

            # Fallback to raw text if parsing fails
            if content is None:
                logger.warning(f"Could not parse {pick_place_path} or alternative as CSV, falling back to raw text")
                for current_path in files_to_try:
                    for encoding in encodings:
                        try:
                            with open(current_path, 'r', encoding=encoding) as f:
                                content = f.read()
                                logger.info(f"Loaded {current_path} as raw text with encoding {encoding} (truncated): {content[:100]}...")
                                break
                        except UnicodeDecodeError:
                            logger.warning(f"Failed to load {current_path} as raw text with encoding {encoding}")
                            continue
                    if content is not None:
                        break

                if content is None:
                    raise ValueError(f"Could not decode {pick_place_path} or alternative with tried encodings: {encodings}")

            # Define schema for JSON output
            schema = [
                ResponseSchema(
                    name="positions",
                    description="Object mapping component reference IDs to their x, y coordinates and rotation angle",
                    type="object"
                )
            ]
            parser = StructuredOutputParser.from_response_schemas(schema)
            format_instructions = parser.get_format_instructions()

            prompt = PromptTemplate(
                input_variables=["content"],
                partial_variables={"format_instructions": format_instructions},
                template="""
                Analyze the following pick-and-place file content and extract component center positions (x, y) and rotation angles.
                The content may be a CSV or plain text with component designators, their x, y coordinates, and rotation angles.
                Look for columns or fields labeled:
                - 'Center-X(mm)' or 'X' for x-coordinate
                - 'Center-Y(mm)' or 'Y' for y-coordinate
                - 'Rotation' or 'Rot' or 'Angle' for rotation angle (in degrees)
                Return a JSON object with a single key 'positions' mapping component reference IDs (from 'Designator' column) to their x, y coordinates and rotation.
                Each component should have three values: x, y, and rotation.
                Ensure the output is a valid JSON object matching this schema:
                {format_instructions}
                Content: {content}
                """
            )
            chain = prompt | self.llm_json | parser
            response = chain.invoke({"content": content})
            result = response["positions"]
            logger.info("component_positions_and_rotation:\n%s", pformat(result))

            return result
        except Exception as e:
            logger.error(f"Error extracting component positions: {e}")
            raise
