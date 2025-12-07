"""
Node for extracting component data from datasheets
"""
import re
import requests
from typing import Dict
from pathlib import Path
from pprint import pformat
import logging

from langchain_community.document_loaders import UnstructuredFileLoader
from langchain.prompts import PromptTemplate
from langchain.output_parsers import StructuredOutputParser, ResponseSchema
from langchain_openai import ChatOpenAI
from openai import OpenAI
from duckduckgo_search import DDGS

from .base_node import BaseNode


logger = logging.getLogger(__name__)


class ExtractComponentDataNode(BaseNode):
    """
    Extracts pin diameter, component width, and length from datasheet found online
    """

    def __init__(self, temp_dir: Path, llm_json: ChatOpenAI, openai_client: OpenAI):
        """
        Initialize the node

        Args:
            temp_dir: Path to temporary directory for downloading datasheets
            llm_json: LLM instance configured for JSON output
            openai_client: OpenAI client for search API
        """
        super().__init__("ExtractComponentData")
        self.temp_dir = temp_dir
        self.llm_json = llm_json
        self.openai_client = openai_client

    def execute(self, component_info: Dict[str, str]) -> Dict[str, float]:
        """
        Extract component data from online datasheet

        Args:
            component_info: Dictionary containing ref_id, manufacturer_name, manufacturer_part_number

        Returns:
            Dictionary with pin_diameter, width, and length in millimeters
        """
        try:
            ref_id = component_info['ref_id']
            manufacturer_name = component_info['manufacturer_name']
            part_number = component_info['manufacturer_part_number']
            logger.info(f"Searching datasheet for {ref_id}: {manufacturer_name} {part_number}")

            # Search for datasheet using ChatGPT Search API
            query = (
                f"Find the datasheet for {manufacturer_name} {part_number} in PDF format."
                f"Search from trusted sources like omron.com, mouser.com, digikey.com, or farnell.com."
            )

            logger.info(f"Using ChatGPT Search API for query: {query}")
            try:
                response = self.openai_client.chat.completions.create(
                    model="gpt-4o",
                    messages=[
                        {"role": "user", "content": query}
                    ]
                )
                search_result = response.choices[0].message.content
                logger.info(f"chatgpt_search_result_for_{ref_id} (truncated): {search_result[:200]}...")

                # Extract PDF URL from response (assuming response contains URLs)
                pdf_url = None
                url_pattern = re.compile(r'(https?://[^\s]+\.pdf)')
                urls = url_pattern.findall(search_result)
                for url in urls:
                    if url.lower().endswith('.pdf'):
                        pdf_url = url
                        break

            except Exception as e:
                logger.warning(f"ChatGPT Search API failed for {manufacturer_name} {part_number}: {e}")
                pdf_url = None

            # Fallback to DuckDuckGo if ChatGPT Search API fails or returns no PDF
            if not pdf_url:
                logger.info(f"Falling back to DuckDuckGo search for {manufacturer_name} {part_number}")
                query = f"{manufacturer_name} {part_number} datasheet filetype:pdf site:*.pdf"
                with DDGS() as ddgs:
                    results = list(ddgs.text(query, max_results=5))

                if not results:
                    logger.warning(f"No datasheet found for {manufacturer_name} {part_number}")
                    default_data = {
                        "pin_diameter": 0.5,
                        "width": 5.0,
                        "length": 5.0
                    }
                    logger.info(f"component_data_default_for_{ref_id}:\n{pformat(default_data)}")
                    return default_data

                pdf_url = None
                for result in results:
                    if result['href'].lower().endswith('.pdf'):
                        pdf_url = result['href']
                        break

            if not pdf_url:
                logger.warning(f"No PDF datasheet found for {manufacturer_name} {part_number}")
                default_data = {
                    "pin_diameter": 0.5,
                    "width": 5.0,
                    "length": 5.0
                }
                logger.info(f"component_data_default_for_{ref_id}:\n{pformat(default_data)}")
                return default_data

            # Download PDF
            datasheet_path = self.temp_dir / f"{ref_id}_{manufacturer_name}_{part_number}.pdf"
            try:
                response = requests.get(pdf_url, stream=True, timeout=10)
                response.raise_for_status()
                with open(datasheet_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                logger.info(f"Downloaded datasheet to {datasheet_path}")
            except Exception as e:
                logger.error(f"Failed to download datasheet from {pdf_url}: {e}")
                default_data = {
                    "pin_diameter": 0.5,
                    "width": 5.0,
                    "length": 5.0
                }
                logger.info(f"component_data_default_for_{ref_id} (download failed):\n{pformat(default_data)}")
                return default_data

            # Load and parse PDF
            try:
                loader = UnstructuredFileLoader(datasheet_path)
                docs = loader.load()
                content = docs[0].page_content
                logger.info(f"Loaded datasheet content for {ref_id} (truncated): {content[:200]}...")
            except Exception as e:
                logger.error(f"Failed to load datasheet {datasheet_path}: {e}")
                default_data = {
                    "pin_diameter": 0.5,
                    "width": 5.0,
                    "length": 5.0
                }
                logger.info(f"component_data_default_for_{ref_id} (parse failed):\n{pformat(default_data)}")
                return default_data

            # Define schema for JSON output
            schema = [
                ResponseSchema(name="pin_diameter", description="Pin diameter in millimeters", type="number"),
                ResponseSchema(name="width", description="Component width in millimeters", type="number"),
                ResponseSchema(name="length", description="Component length in millimeters", type="number")
            ]
            parser = StructuredOutputParser.from_response_schemas(schema)
            format_instructions = parser.get_format_instructions()

            prompt = PromptTemplate(
                input_variables=["content"],
                partial_variables={"format_instructions": format_instructions},
                template="""
                Analyze the following datasheet content for a THT component and extract:
                1. Pin diameter in millimeters
                2. Component width in millimeters
                3. Component length in millimeters
                If measurements are in inches, convert to millimeters (1 inch = 25.4 mm).
                If any value is missing or unclear, use reasonable defaults (e.g., pin_diameter: 0.5 mm, width: 5.0 mm, length: 5.0 mm).
                Return a JSON object matching this schema:
                {format_instructions}
                Output only the JSON object, with no additional text or explanations.
                Content: {content}
                """
            )
            chain = prompt | self.llm_json | parser
            response = chain.invoke({"content": content})
            logger.info(f"component_data_response_for_{ref_id}:\n{pformat(response)}")

            # Clean up downloaded datasheet
            try:
                datasheet_path.unlink()
                logger.info(f"Deleted temporary datasheet: {datasheet_path}")
            except Exception as e:
                logger.warning(f"Failed to delete temporary datasheet {datasheet_path}: {e}")

            return response
        except Exception as e:
            logger.error(f"Error extracting component data for {component_info.get('ref_id', 'UNKNOWN')}: {e}")
            default_data = {
                "pin_diameter": 0.5,
                "width": 5.0,
                "length": 5.0
            }
            logger.info(f"component_data_default_due_to_exception:\n{pformat(default_data)}")
            return default_data
