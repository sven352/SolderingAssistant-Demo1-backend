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

    def __init__(self, project_dir: Path, llm_json: ChatOpenAI, layer_thickness: float | None = None):
        """
        Initialize the node

        Args:
            project_dir: Path to the project directory
            llm_json: LLM instance configured for JSON output
        """
        super().__init__("ExtractHolePositions")
        self.project_dir = project_dir
        self.llm_json = llm_json
        self.layer_thickness = layer_thickness

    def parse_coordinate_from_string(self, original_cord_value: str) -> tuple[float, float]:
        """
        Parse x and y coordinates directly from the original coordinate string.
        
        Args:
            original_cord_value: Original coordinate string (e.g., 'X-00037515Y-00053875')
            
        Returns:
            Tuple of (x, y) in mm
            
        Raises:
            ValueError: If the coordinate string cannot be parsed
        """
        try:
            import re
            
            # Pattern to match X and Y coordinates with optional signs
            # Format: X[+/-]nnnnnnnnY[+/-]nnnnnnnn
            pattern = r'X([+-]?\d+)Y([+-]?\d+)'
            match = re.search(pattern, original_cord_value.upper())
            
            if not match:
                raise ValueError(f"Could not parse coordinate string: '{original_cord_value}'")
            
            x_str = match.group(1)
            y_str = match.group(2)
            
            # Handle sign separately
            x_sign = -1 if x_str.startswith('-') else 1
            y_sign = -1 if y_str.startswith('-') else 1
            
            # Remove sign for digit manipulation
            x_digits = x_str.lstrip('+-')
            y_digits = y_str.lstrip('+-')
            
            # Pad to 8 digits by adding trailing zeros if needed (4:4 format)
            # This handles cases like "0002794" -> "00027940" = 2.794 mm
            x_digits_padded = x_digits.ljust(8, '0')
            y_digits_padded = y_digits.ljust(8, '0')
            
            # Convert to integers then to mm (divide by 10000 for 4:4 format)
            x = x_sign * int(x_digits_padded) / 10000.0
            y = y_sign * int(y_digits_padded) / 10000.0
            
            return x, y
            
        except Exception as e:
            raise ValueError(f"Error parsing coordinate string '{original_cord_value}': {e}")

    def verify_coordinate_parsing(self, x: float, y: float, original_cord_value: str) -> bool:
        """
        Verify that the parsed x and y coordinates match the original coordinate string.
        
        Args:
            x: Parsed x coordinate in mm
            y: Parsed y coordinate in mm
            original_cord_value: Original coordinate string (e.g., 'X-00037515Y-00053875')
            
        Returns:
            True if coordinates match, False otherwise
        """
        try:
            # Parse the coordinates using the same logic as parse_coordinate_from_string
            import re
            pattern = r'X([+-]?\d+)Y([+-]?\d+)'
            match = re.search(pattern, original_cord_value.upper())
            
            if not match:
                logger.error(f"Could not parse original coordinate string: '{original_cord_value}'")
                return False
            
            x_str = match.group(1)
            y_str = match.group(2)
            
            # Handle sign separately
            x_sign = -1 if x_str.startswith('-') else 1
            y_sign = -1 if y_str.startswith('-') else 1
            
            # Remove sign for digit manipulation
            x_digits = x_str.lstrip('+-')
            y_digits = y_str.lstrip('+-')
            
            # Pad to 8 digits by adding trailing zeros if needed (4:4 format)
            x_digits_padded = x_digits.ljust(8, '0')
            y_digits_padded = y_digits.ljust(8, '0')
            
            # Convert to expected integer values
            x_expected_int = x_sign * int(x_digits_padded)
            y_expected_int = y_sign * int(y_digits_padded)
            
            # Convert the parsed x and y back to the integer format
            x_int = int(round(x * 10000))
            y_int = int(round(y * 10000))
            
            # Compare the numeric values
            if x_expected_int != x_int or y_expected_int != y_int:
                logger.warning(
                    f"Coordinate mismatch: original='{original_cord_value}' "
                    f"expected (x_int={x_expected_int}, y_int={y_expected_int}) vs "
                    f"parsed (x={x}, y={y}) -> (x_int={x_int}, y_int={y_int})"
                )
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error verifying coordinates for '{original_cord_value}': {e}")
            return False


    def validate_path(self, path: Path, is_file: bool = False) -> None:
        """Validate if a path exists and is a directory or file"""
        if not path.exists():
            raise FileNotFoundError(f"Path does not exist: {path}")
        if is_file and not path.is_file():
            raise FileNotFoundError(f"Path is not a file: {path}")
        if not is_file and not path.is_dir():
            raise FileNotFoundError(f"Path is not a directory: {path}")

    def _lookup_diameter(self, tool_id: str | None, tools: Dict[str, float], diameters_override: Dict[str, float] | None) -> float:
        """
        Resolve a diameter for a given tool id using:
        1) diameters_override (from separate drill report) if provided
        2) tools mapping extracted from the drill positions file
        Falls back to 0.0 if nothing matches.
        """
        if not tool_id:
            return 0.0

        lookup_ids = {tool_id}
        # Normalize common variants (T01 -> T1, T1 -> T01)
        try:
            stripped = tool_id.lstrip('Tt').lstrip('0')
            if stripped:
                lookup_ids.add(f"T{stripped}")
                lookup_ids.add(f"T{int(stripped):02d}")
        except Exception:
            pass

        for candidate in lookup_ids:
            if diameters_override and candidate in diameters_override:
                return float(diameters_override[candidate])
        for candidate in lookup_ids:
            if candidate in tools:
                return float(tools[candidate])
        return 0.0

    def execute(self, drill_positions_file: str, diameters: Dict[str, float] | None = None,
                layer_thickness: float | None = None) -> List[Hole]:
        """
        Extract hole positions, tool IDs, and diameters from drill file

        Args:
            drill_positions_file: Name of the drill positions file
            diameters: Optional dict of tool diameters (from drill report) to override/verify
            layer_thickness: Optional board thickness to attach to each hole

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

            # Verify coordinate parsing for each hole
            verified_holes = []
            corrected_holes = []
            failed_holes = []
            
            for h in holes_data:
                x = float(h['x'])
                y = float(h['y'])
                original_cord = h.get('original_cord_value', '')
                
                if not original_cord:
                    # No original coordinate to verify against
                    verified_holes.append(h)
                elif self.verify_coordinate_parsing(x, y, original_cord):
                    # Verification passed
                    verified_holes.append(h)
                else:
                    # Verification failed - try to correct from original string
                    try:
                        corrected_x, corrected_y = self.parse_coordinate_from_string(original_cord)
                        
                        # Verify the corrected values
                        if self.verify_coordinate_parsing(corrected_x, corrected_y, original_cord):
                            # Update the hole data with corrected values
                            h['x'] = corrected_x
                            h['y'] = corrected_y
                            verified_holes.append(h)
                            corrected_holes.append({
                                'original_cord': original_cord,
                                'old_x': x,
                                'old_y': y,
                                'new_x': corrected_x,
                                'new_y': corrected_y
                            })
                            logger.info(
                                f"Corrected coordinates for '{original_cord}': "
                                f"({x}, {y}) -> ({corrected_x}, {corrected_y})"
                            )
                        else:
                            # Even correction failed
                            failed_holes.append({
                                'hole': h,
                                'reason': 'Coordinate correction also failed verification'
                            })
                    except ValueError as e:
                        failed_holes.append({
                            'hole': h,
                            'reason': f'Could not parse coordinate string: {e}'
                        })
            
            # Log verification results
            if corrected_holes:
                logger.warning(f"Corrected {len(corrected_holes)} holes with parsing errors:")
                for corrected in corrected_holes:
                    logger.warning(
                        f"  '{corrected['original_cord']}': "
                        f"({corrected['old_x']}, {corrected['old_y']}) -> "
                        f"({corrected['new_x']}, {corrected['new_y']})"
                    )
            
            if failed_holes:
                logger.error(f"Failed to verify {len(failed_holes)} holes:")
                for failed in failed_holes:
                    logger.error(f"  {failed['hole']} - {failed['reason']}")
                raise ValueError(
                    f"Coordinate parsing verification failed for {len(failed_holes)} holes. "
                    f"Check logs for details."
                )
            
            logger.info(f"Successfully verified {len(verified_holes)} holes ({len(corrected_holes)} corrected)")

            # Create Hole objects with tool_id and diameter
            final_layer_thickness = (
                layer_thickness if layer_thickness is not None else self.layer_thickness
            )
            if final_layer_thickness is None:
                final_layer_thickness = 0.0

            holes = []
            for h in verified_holes:
                tool_id = h.get('tool_id')
                diameter = self._lookup_diameter(tool_id, tools, diameters)
                holes.append(
                    Hole(
                        x=float(h['x']),
                        y=float(h['y']),
                        diameter=diameter,
                        tool_id=tool_id,
                        layer_thickness=float(final_layer_thickness),
                        original_cord_value=h.get('original_cord_value')
                    )
                )

            logger.info(f"holes_list_length: {len(holes)}")
            logger.info(f"tool_definitions: {len(tools)} tools extracted")
            return holes
        except Exception as e:
            logger.error(f"Error extracting hole positions: {e}")
            raise
