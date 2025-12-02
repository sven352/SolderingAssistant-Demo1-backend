import os
import csv
import json
from typing import List, Dict, Optional
from dataclasses import dataclass
from langchain_community.document_loaders import UnstructuredFileLoader
from langchain.prompts import PromptTemplate
from langchain_openai import ChatOpenAI
from langchain.output_parsers import StructuredOutputParser, ResponseSchema
import re
import pandas as pd
import logging
from pathlib import Path
import requests
from duckduckgo_search import DDGS
from openai import OpenAI
from dotenv import load_dotenv
from pprint import pformat  # <- for pretty logging

load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class THTComponent:
    """Data class to store THT component information"""
    ref_id: str
    center_x: float
    center_y: float
    width: float
    length: float
    pins: List[Dict[str, float]]


@dataclass
class Hole:
    """Data class to store hole information"""
    x: float
    y: float
    diameter: float
    depth: float


class THTSolderCalculator:
    """Main class to calculate solder volume for THT components"""

    def __init__(self, project_dir: str, llm_model: str = "gpt-4o-mini"):
        self.project_dir = Path(project_dir)

        # LLMs and OpenAI client
        self.llm = ChatOpenAI(model_name=llm_model, temperature=0)
        self.llm_json = ChatOpenAI(
            model_name=llm_model,
            temperature=0,
            model_kwargs={"response_format": {"type": "json_object"}}
        )
        self.openai_client = OpenAI()  # Initialize OpenAI client

        self.tht_components: List[THTComponent] = []
        self.holes: List[Hole] = []
        self.layer_thickness: float = 0.0
        self.DEFAULT_PIN_FACTOR = 0.7
        self.temp_dir = self.project_dir #/ "temp_datasheets"
        self.temp_dir.mkdir(exist_ok=True)

        # Log separtion boundaries
        logger.info("========================================")
        # Log initial state (without dumping LLM / OpenAI client internals)
        self.log_state("after __init__")

    def log_state(self, node_name: str) -> None:
        logger.info(f"--- State {node_name} ---")
        for attr, value in self.__dict__.items():
            if attr.startswith("_"):
                continue
            if attr in ("llm", "llm_json", "openai_client"):
                continue
            # Only log simple values, skip classes/objects
            if isinstance(value, (int, float, str, list, dict)):
                logger.info(f"{attr}: {pformat(value)}")
            else:
                logger.info(f"{attr}: <skipped>")


    def validate_path(self, path: Path, is_file: bool = False) -> None:
        """Validate if a path exists and is a directory or file"""
        if not path.exists():
            raise FileNotFoundError(f"Path does not exist: {path}")
        if is_file and not path.is_file():
            raise FileNotFoundError(f"Path is not a file: {path}")
        if not is_file and not path.is_dir():
            raise FileNotFoundError(f"Path is not a directory: {path}")

    def identify_relevant_files(self) -> Dict[str, str]:
        """Identify BOM, PnP, layer-stack, drill diameters, and drill positions files"""
        try:
            logger.info("========================================")
            self.validate_path(self.project_dir)
            logger.info(f"Scanning project directory for relevant files: {self.project_dir}")
            files = os.listdir(self.project_dir)
            if not files:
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
                Given the following list of files: {file_list}
                Identify exactly one file for each of the following types:
                1. BOM file (Bill of Materials, typically .csv or .xlsx, contains component references)
                2. Pick-and-place file (typically .csv or .txt, contains component positions)
                3. Layer stack file (typically .txt or .lbr, contains PCB layer information)
                4. Drill diameters file (typically .drr, contains hole sizes)
                5. Drill positions file (typically .txt, contains hole coordinates in Excellon format)
                Return a JSON object matching this schema:
                {format_instructions}
                Ensure the output is a valid JSON object with string values, without additional text or Markdown.
                """
            )

            # Create the runnable sequence
            chain = prompt | self.llm_json | parser

            # Run the chain
            result = chain.invoke({"file_list": json.dumps(files)})
            logger.info("file_identification_result:\n%s", pformat(result))

            # Override for specific files
            for fname in files:
                fname_lower = fname.lower()
                if fname_lower == '2512_008_02_pogo_pin.drr':
                    result['drill_diameters'] = fname
                elif fname_lower == '2512_008_02_pogo_pin.txt':
                    result['drill_positions'] = fname

            # Validate the paths
            for file_type, fname in result.items():
                path = self.project_dir / fname
                self.validate_path(path, is_file=True)

            self.log_state("after identify_relevant_files")
            return result
        except Exception as e:
            logger.error(f"Error identifying files: {e}")
            raise

    def extract_tht_components(self, bom_file: str) -> List[Dict[str, str]]:
        """Extract THT components from BOM file with manufacturer details"""
        try:
            logger.info("========================================")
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

            self.log_state("after extract_tht_components (no attributes changed)")
            return result
        except Exception as e:
            logger.error(f"Error extracting THT components: {e}")
            raise

    def extract_component_positions(self, pick_place_file: str) -> Dict[str, Dict[str, float]]:
        """Extract component center positions from pick-and-place file, preferring CSV but falling back to TXT"""
        try:
            logger.info("========================================")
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
                delimiter = ',' if is_csv else '\t'  # Default to comma for CSV, tab for TXT

                # Try to detect delimiter
                for encoding in encodings:
                    try:
                        with open(current_path, 'r', encoding=encoding) as f:
                            sample = f.read(8192)  # Read first 8KB
                            try:
                                sniffer = csv.Sniffer()
                                delimiter = sniffer.sniff(sample, delimiters=',;\t').delimiter
                                logger.info(f"detected_delimiter_for_{current_path}: {delimiter}")
                                break
                            except csv.Error:
                                logger.warning(f"Could not detect delimiter for {current_path}, using default: '{delimiter}'")
                                break
                    except UnicodeDecodeError as e:
                        logger.warning(f"Failed to read {current_path} with encoding {encoding}: {e}")
                        continue

                if delimiter is None:
                    logger.warning(f"Could not determine encoding for {current_path}, skipping")
                    continue

                # Try loading with pandas
                for encoding in encodings:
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
                    description="Object mapping component reference IDs to their x, y coordinates",
                    type="object"
                )
            ]
            parser = StructuredOutputParser.from_response_schemas(schema)
            format_instructions = parser.get_format_instructions()

            prompt = PromptTemplate(
                input_variables=["content"],
                partial_variables={"format_instructions": format_instructions},
                template="""
                Analyze the following pick-and-place file content and extract component center positions (x, y).
                The content may be a CSV or plain text with component designators and their x, y coordinates.
                Look for columns or fields labeled 'Center-X(mm)' and 'Center-Y(mm)' for the coordinates.
                Return a JSON object with a single key 'positions' mapping component reference IDs (from 'Designator' column) to their x, y coordinates.
                Ensure the output is a valid JSON object matching this schema:
                {format_instructions}
                Content: {content}
                """
            )
            chain = prompt | self.llm_json | parser
            response = chain.invoke({"content": content})
            result = response["positions"]
            logger.info("component_positions:\n%s", pformat(result))

            self.log_state("after extract_component_positions (no attributes changed)")
            return result
        except Exception as e:
            logger.error(f"Error extracting component positions: {e}")
            raise

    def extract_layer_thickness(self, layer_stack_file: str) -> float:
        """Extract PCB thickness from layer stack file"""
        try:
            logger.info("========================================")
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

            self.layer_thickness = float(thickness)
            logger.info(f"layer_thickness: {self.layer_thickness}")

            self.log_state("after extract_layer_thickness")
            return self.layer_thickness
        except Exception as e:
            logger.error(f"Error extracting layer thickness: {e}")
            raise

    def extract_hole_diameters(self, drill_diameters_file: str) -> Dict[str, float]:
        """Extract hole diameters from drill diameters file (.DRR)"""
        try:
            logger.info("========================================")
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

            self.log_state("after extract_hole_diameters (no attributes changed)")
            return {k: float(v) for k, v in diameters.items()}
        except Exception as e:
            logger.error(f"Error extracting hole diameters: {e}")
            raise

    def extract_hole_positions(self, drill_positions_file: str, diameters: Dict[str, float]) -> List[Hole]:
        """Extract hole positions and combine with diameters from drill file (.TXT)"""
        try:
            logger.info("========================================")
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
            self.log_state("after extract_hole_positions (before assigning self.holes)")
            return holes
        except Exception as e:
            logger.error(f"Error extracting hole positions: {e}")
            raise

    def extract_component_data(self, component_info: Dict[str, str]) -> Dict[str, float]:
        """Extract pin diameter, component width, and length from datasheet found online"""
        try:
            logger.info("========================================")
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
                    self.log_state(f"after extract_component_data (no datasheet for {ref_id})")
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
                self.log_state(f"after extract_component_data (no pdf url for {ref_id})")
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
                self.log_state(f"after extract_component_data (download failed for {ref_id})")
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
                self.log_state(f"after extract_component_data (parse failed for {ref_id})")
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

            self.log_state(f"after extract_component_data for {ref_id} (attributes mostly unchanged)")
            return response
        except Exception as e:
            logger.error(f"Error extracting component data for {component_info.get('ref_id', 'UNKNOWN')}: {e}")
            default_data = {
                "pin_diameter": 0.5,
                "width": 5.0,
                "length": 5.0
            }
            logger.info(f"component_data_default_due_to_exception:\n{pformat(default_data)}")
            self.log_state("after extract_component_data (exception)")
            return default_data

    def match_pins_to_holes(self) -> List[Dict[str, float]]:
        """Match pins to holes based on component area and hole positions"""
        logger.info("========================================")
        matches = []
        for component in self.tht_components:
            # Calculate component bounding box
            x_min = component.center_x - component.width / 2
            x_max = component.center_x + component.width / 2
            y_min = component.center_y - component.length / 2
            y_max = component.center_y + component.length / 2

            for hole in self.holes:
                # Check if hole is within component bounds
                if (x_min <= hole.x <= x_max and y_min <= hole.y <= y_max):
                    for pin in component.pins:
                        matches.append({
                            'component_id': component.ref_id,
                            'hole_x': hole.x,
                            'hole_y': hole.y,
                            'hole_diameter': hole.diameter,
                            'hole_depth': hole.depth,
                            'pin_diameter': pin.get('diameter', hole.diameter * self.DEFAULT_PIN_FACTOR)
                        })

        logger.info(f"matches_length: {len(matches)}")
        self.log_state("after match_pins_to_holes")
        return matches

    def calculate_solder_volume(self, matches: List[Dict[str, float]]) -> List[Dict[str, float]]:
        """Calculate solder volume for each pin-hole match"""
        logger.info("========================================")
        results = []
        for match in matches:
            hole_area = 3.14159 * (match['hole_diameter'] / 2) ** 2
            pin_area = 3.14159 * (match['pin_diameter'] / 2) ** 2
            volume = (hole_area - pin_area) * match['hole_depth']
            results.append({
                'component_id': match['component_id'],
                'hole_x': match['hole_x'],
                'hole_y': match['hole_y'],
                'solder_volume_mm3': volume
            })

        logger.info(f"solder_volume_results_length: {len(results)}")
        self.log_state("after calculate_solder_volume")
        return results

    def process(self, datasheet_paths: Dict[str, str] = None) -> List[Dict[str, float]]:
        """Main processing pipeline"""
        try:
            logger.info("========================================")
            # Step 1: Identify relevant files
            files = self.identify_relevant_files()
            # Pretty-print instead of one long line
            logger.info("files:\n%s", pformat(files))

            # Step 2: Extract data
            tht_components = self.extract_tht_components(files['bom'])
            logger.info("tht_components_raw:\n%s", pformat(tht_components))

            positions = self.extract_component_positions(files['pick_and_place'])
            logger.info("positions:\n%s", pformat(positions))

            self.layer_thickness = self.extract_layer_thickness(files['layer_stack'])
            logger.info(f"layer_thickness: {self.layer_thickness}")

            diameters = self.extract_hole_diameters(files['drill_diameters'])
            logger.info("diameters:\n%s", pformat(diameters))

            self.holes = self.extract_hole_positions(files['drill_positions'], diameters)
            logger.info(f"holes_assigned_length: {len(self.holes)}")
            self.log_state("after assigning holes in process")

            # Step 3 & 4: Process component data
            for comp in tht_components:
                ref_id = comp['ref_id']
                component_data = self.extract_component_data(comp)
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
                self.log_state(f"after adding component {ref_id}")

            # Step 5: Match pins to holes
            matches = self.match_pins_to_holes()
            logger.info("matches:\n%s", pformat(matches))

            # Step 6: Calculate solder volumes
            results = self.calculate_solder_volume(matches)
            logger.info("final_results:\n%s", pformat(results))
            self.log_state("after process (end)")
            return results

        except Exception as e:
            logger.error(f"Error in processing pipeline: {e}")
            self.log_state("after process (exception)")
            raise


def main():
    """Main execution function"""
    logger.info("========================================")
    project_dir = r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01"
    # project_dir = "C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_01_Charging_Case_v2.04\Rev2.04"
    
    try:
        calculator = THTSolderCalculator(project_dir)
        results = calculator.process()

        # Output results
        output_path = Path("solder_volumes.json")
        with open(output_path, 'w') as f:
            json.dump(results, f, indent=2)
        logger.info(f"Solder volume calculations completed successfully. Results saved to {output_path}")
    except Exception as e:
        logger.error(f"Failed to execute main: {e}")
        raise


if __name__ == "__main__":
    main()
