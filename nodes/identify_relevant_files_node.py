"""
Node for identifying relevant files in the project directory
"""
import os
import json
from typing import Dict
from pathlib import Path
from pprint import pformat
import logging

from langchain.prompts import PromptTemplate
from langchain.output_parsers import StructuredOutputParser, ResponseSchema
from langchain_openai import ChatOpenAI

from .base_node import BaseNode


logger = logging.getLogger(__name__)


class IdentifyRelevantFilesNode(BaseNode):
    """
    Identifies BOM, PnP, layer-stack, drill diameters, and drill positions files
    from the project directory
    """

    def __init__(self, project_dir: Path, llm_json: ChatOpenAI):
        """
        Initialize the node

        Args:
            project_dir: Path to the project directory
            llm_json: LLM instance configured for JSON output
        """
        super().__init__("IdentifyRelevantFiles")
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

    def execute(self) -> Dict[str, str]:
        """
        Execute file identification

        Returns:
            Dictionary mapping file types to filenames (relative paths from project_dir)
        """
        try:
            self.validate_path(self.project_dir)
            logger.info(f"Scanning project directory for relevant files: {self.project_dir}")
            
            # Recursively find all files in the project directory
            all_files = []
            for root, dirs, files in os.walk(self.project_dir):
                for file in files:
                    # Get relative path from project_dir
                    full_path = Path(root) / file
                    rel_path = full_path.relative_to(self.project_dir)
                    all_files.append(str(rel_path).replace('\\', '/'))  # Use forward slashes
            
            if not all_files:
                raise FileNotFoundError(f"No files found in {self.project_dir}")

            # Define the JSON schema
            schema = [
                ResponseSchema(name="bom", description="BOM filename", type="string"),
                ResponseSchema(name="pick_and_place", description="Pick-and-place filename", type="string"),
                ResponseSchema(name="layer_stack", description="Layer-stack filename", type="string"),
                ResponseSchema(name="drill_diameters", description="Drill diameters filename (e.g., .DRR)", type="string"),
                ResponseSchema(name="drill_positions", description="Drill positions filename (e.g., .TXT)", type="string")
            ]
            parser = StructuredOutputParser.from_response_schemas(schema)
            format_instructions = parser.get_format_instructions()

            # Build the prompt
            prompt = PromptTemplate(
                input_variables=["file_list"],
                partial_variables={"format_instructions": format_instructions},
                template="""
                Given the following list of files (with relative paths): {file_list}
                Identify exactly one file for each of the following types:
                1. BOM file (Bill of Materials, typically .csv or .xlsx, contains component references)
                2. Pick-and-place file (typically .csv or .txt, contains component positions)
                3. Layer stack file (typically .txt or .lbr, contains PCB layer information)
                4. Drill diameters file (typically .drr, contains hole sizes)
                5. Drill positions file (typically .txt, contains hole coordinates in Excellon format)
                
                Return the FULL RELATIVE PATH (including any subdirectories) for each file.
                Return a JSON object matching this schema:
                {format_instructions}
                Ensure the output is a valid JSON object with string values, without additional text or Markdown.
                """
            )

            # Create the runnable sequence
            chain = prompt | self.llm_json | parser

            # Run the chain
            result = chain.invoke({"file_list": json.dumps(all_files)})
            logger.info("file_identification_result:\n%s", pformat(result))

            # Override for specific files (check basename only)
            for file_path in all_files:
                fname = os.path.basename(file_path)
                fname_lower = fname.lower()
                if fname_lower == '2512_008_02_pogo_pin.drr':
                    result['drill_diameters'] = file_path
                elif fname_lower == '2512_008_02_pogo_pin.txt':
                    result['drill_positions'] = file_path

            # Validate the paths
            for file_type, fname in result.items():
                path = self.project_dir / fname
                self.validate_path(path, is_file=True)

            return result
        except Exception as e:
            logger.error(f"Error identifying files: {e}")
            raise
