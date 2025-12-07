"""
Node for extracting THT components from BOM file
"""
import pandas as pd
from typing import List, Dict
from pathlib import Path
from pprint import pformat
import logging

from langchain_community.document_loaders import UnstructuredFileLoader
from langchain.prompts import PromptTemplate
from langchain.output_parsers import StructuredOutputParser, ResponseSchema
from langchain_openai import ChatOpenAI

from .base_node import BaseNode


logger = logging.getLogger(__name__)


class ExtractTHTComponentsNode(BaseNode):
    """
    Extracts THT components from BOM file with manufacturer details
    """

    def __init__(self, project_dir: Path, llm_json: ChatOpenAI):
        """
        Initialize the node

        Args:
            project_dir: Path to the project directory
            llm_json: LLM instance configured for JSON output
        """
        super().__init__("ExtractTHTComponents")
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

    def execute(self, bom_file: str) -> List[Dict[str, str]]:
        """
        Extract THT components from BOM file

        Args:
            bom_file: Name of the BOM file

        Returns:
            List of dictionaries containing component information
        """
        try:
            bom_path = self.project_dir / bom_file
            self.validate_path(bom_path, is_file=True)
            
            if bom_path.suffix == '.xlsx':
                df = pd.read_excel(bom_path)
                content = df.to_string()
                logger.info(f"Loaded BOM content from Excel (truncated): {content[:100]}...")
            else:
                loader = UnstructuredFileLoader(bom_path)
                docs = loader.load()
                content = docs[0].page_content
                logger.info(f"Loaded BOM content (truncated): {content[:100]}...")

            # Define schema for JSON output
            schema = [
                ResponseSchema(
                    name="tht_components",
                    description="List of objects with reference ID, manufacturer name, and manufacturer part number for THT components",
                    type="array"
                )
            ]
            parser = StructuredOutputParser.from_response_schemas(schema)
            format_instructions = parser.get_format_instructions()

            prompt = PromptTemplate(
                input_variables=["content"],
                partial_variables={"format_instructions": format_instructions},
                template="""
                Analyze the following BOM file content and identify all THT components.
                For each THT component, extract:
                1. Reference ID (e.g., 'J1', 'R1')
                2. Manufacturer Name (e.g., 'Molex', 'TE Connectivity')
                3. Manufacturer Part Number (e.g., '53261-0271')
                Return a JSON object with a single key 'tht_components' containing a list of objects with 'ref_id', 'manufacturer_name', and 'manufacturer_part_number'.
                Ensure the output is a valid JSON object matching this schema:
                {format_instructions}
                Content: {content}
                """
            )
            chain = prompt | self.llm_json | parser
            response = chain.invoke({"content": content})
            result = response["tht_components"]
            logger.info("tht_components_extracted:\n%s", pformat(result))

            return result
        except Exception as e:
            logger.error(f"Error extracting THT components: {e}")
            raise
