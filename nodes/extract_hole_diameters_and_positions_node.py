"""
Node for extracting hole positions from drill positions file
"""
from typing import List, Dict, Optional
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

        # Parsed from drill header when parsing file
        self._coord_decimals: int = 4
        self._coord_total_digits: int = 8  # int_digits + dec_digits (e.g. 4:4 => 8)
        self._unit_is_metric: bool = True
        self._zero_suppression: Optional[str] = None  # "LZ" or "TZ" or None

        # Internal: once we detect a mismatch between header and data, we can lock an override
        self._zero_suppression_override: Optional[str] = None  # "LZ" or "TZ" or None

    # ----------------------------
    # Header + coordinate utilities
    # ----------------------------
    def _parse_header_settings(self, content: str) -> None:
        """
        Extract header settings:
        - FILE_FORMAT=4:4 => dec_digits=4, total_digits=8
        - METRIC/LZ or INCH/TZ etc.
        """
        import re

        self._coord_decimals = 4
        self._coord_total_digits = 8
        self._unit_is_metric = True
        self._zero_suppression = None
        self._zero_suppression_override = None

        for raw in content.splitlines()[:300]:
            line = raw.strip()
            u = line.upper()

            # ;FILE_FORMAT=4:4
            m_fmt = re.search(r'FILE_FORMAT\s*=\s*(\d+)\s*:\s*(\d+)', u)
            if m_fmt:
                int_digits = int(m_fmt.group(1))
                dec_digits = int(m_fmt.group(2))
                self._coord_decimals = dec_digits
                self._coord_total_digits = int_digits + dec_digits

            # METRIC,LZ or INCH,TZ or METRIC (etc.)
            if "METRIC" in u:
                self._unit_is_metric = True
                if "LZ" in u:
                    self._zero_suppression = "LZ"
                elif "TZ" in u:
                    self._zero_suppression = "TZ"

            if "INCH" in u:
                self._unit_is_metric = False
                if "LZ" in u:
                    self._zero_suppression = "LZ"
                elif "TZ" in u:
                    self._zero_suppression = "TZ"

    def _effective_zero_suppression(self) -> Optional[str]:
        """
        Returns the currently effective zero suppression mode, considering runtime overrides.
        """
        return self._zero_suppression_override or self._zero_suppression

    def _maybe_autodetect_zero_suppression(self, digits: str) -> None:
        """
        Many real Excellon outputs lie in the header (e.g. say LZ but actually use TZ).
        We auto-detect TZ if we see short, non-zero tokens (common for trailing-zero suppression).

        IMPORTANT:
        - This is a *global* override for the file.
        - We do NOT try to be "smart" per tool here (that tends to cause subtle bugs).
        """
        total = self._coord_total_digits
        if len(digits) >= total:
            return

        # Heuristic: lots of short numeric tokens appear in TZ files.
        # If we see them early, switch to TZ.
        try:
            if int(digits) != 0:
                if self._zero_suppression_override != "TZ":
                    logger.info(
                        "Auto-detected TZ-style suppression from data tokens "
                        f"(example='{digits}', format={self._coord_total_digits - self._coord_decimals}:{self._coord_decimals}). "
                        "Overriding header zero suppression."
                    )
                self._zero_suppression_override = "TZ"
        except Exception:
            return

    def _coord_str_to_int_heuristic(
        self,
        signed_digits: str,
        last_value_int: Optional[int],
    ) -> int:
        """
        Convert a coordinate token value (e.g. "-0061902") into an integer in "implied decimal" units.
        For 4:4, implied scale is 10^4, so integer 12345678 => 1234.5678

        Fix for your current issue (T10 collapsing points):
        - If we *know* the suppression mode (LZ/TZ), we MUST stick to it.
          Letting "continuity" override LZ/TZ can make a tool block collapse into
          repeated/near-identical points when values jump in magnitude or have mixed digit lengths.
        """
        s = signed_digits.strip()
        sign = -1 if s.startswith("-") else 1
        digits = s.lstrip("+-")

        if digits == "":
            return 0

        total = self._coord_total_digits

        # Detect header mismatch based on token patterns
        self._maybe_autodetect_zero_suppression(digits)

        # Already full length
        if len(digits) == total:
            return sign * int(digits)

        # Too long: parse as-is (rare)
        if len(digits) > total:
            logger.warning(
                f"Coordinate has more than {total} digits ('{signed_digits}'). "
                f"Parsing raw integer; implied format may not match FILE_FORMAT."
            )
            return sign * int(digits)

        # len(digits) < total: compute both paddings
        cand_lz = sign * int(digits.rjust(total, "0"))   # pad left
        cand_tz = sign * int(digits.ljust(total, "0"))   # pad right

        eff = self._effective_zero_suppression()

        # If we have an explicit mode, DO NOT let continuity override it.
        if eff == "TZ":
            return cand_tz
        if eff == "LZ":
            return cand_lz

        # Unknown mode: use continuity if possible
        if last_value_int is not None:
            if abs(cand_tz - last_value_int) < abs(cand_lz - last_value_int):
                return cand_tz
            return cand_lz

        # Default
        return cand_lz

    def _int_to_mm(self, value_int: int) -> float:
        """
        Convert implied-decimal integer to mm, using header decimals + units.
        """
        scale = 10 ** self._coord_decimals
        v = value_int / float(scale)
        if not self._unit_is_metric:
            v *= 25.4
        return v

    # ----------------------------
    # Existing validation helpers
    # ----------------------------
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

    # ----------------------------
    # Parsing (regex-based, robust)
    # ----------------------------
    def _parse_excellon_with_regex(self, content: str) -> tuple[List[Dict], Dict[str, float]]:
        """
        Parse Excellon drill file using regex patterns (fast + deterministic).

        Supports:
        - Tool definitions: T01F00S00C0.7000 / T01C0.7000
        - Tool selection:  T01
        - Modal coordinates:
            * X...Y...
            * X...
            * Y...
          where missing axis means "same as previous".

        Key fix for "big holes wrong":
        - Modal coordinate continuity is tracked PER TOOL (modal state per tool).
        """
        import re

        # Read header settings first (units + format)
        self._parse_header_settings(content)

        tools: Dict[str, float] = {}
        holes_data: List[Dict] = []
        current_tool: Optional[str] = None

        # Modal coordinate state PER TOOL (implied-decimal integers)
        last_xy_by_tool: dict[str, tuple[Optional[int], Optional[int]]] = {}

        # Tool definition: T01C0.7000 or T01F00S00C0.7000
        tool_def_re = re.compile(r'^T(\d+)(?:F\d+S\d+)?C([\d.]+)', re.IGNORECASE)

        # Tool selection: T01
        tool_sel_re = re.compile(r'^T(\d+)\s*$', re.IGNORECASE)

        # Modal coordinate token:
        coord_re = re.compile(r'^(?:X([+-]?\d+))?(?:Y([+-]?\d+))?', re.IGNORECASE)

        for raw in content.splitlines():
            line = raw.strip()
            if not line:
                continue

            u = line.upper()

            # ignore comments and end/program lines
            if u.startswith(';'):
                continue
            if u in {'M48', 'M30', '%'}:
                continue

            # Units can also appear mid-file; refresh if present
            if "METRIC" in u:
                self._unit_is_metric = True
                if "LZ" in u:
                    self._zero_suppression = "LZ"
                elif "TZ" in u:
                    self._zero_suppression = "TZ"
            elif "INCH" in u:
                self._unit_is_metric = False
                if "LZ" in u:
                    self._zero_suppression = "LZ"
                elif "TZ" in u:
                    self._zero_suppression = "TZ"

            # Tool definitions
            m_tool = tool_def_re.match(line)
            if m_tool:
                tool_num = m_tool.group(1)
                diameter = float(m_tool.group(2))
                if not self._unit_is_metric:
                    diameter *= 25.4  # inches -> mm
                tools[f"T{int(tool_num):02d}"] = diameter
                continue

            # Tool selection
            m_sel = tool_sel_re.match(line)
            if m_sel:
                current_tool = f"T{int(m_sel.group(1)):02d}"
                if current_tool not in last_xy_by_tool:
                    last_xy_by_tool[current_tool] = (None, None)
                continue

            # Coordinate lines require a selected tool
            if current_tool is None:
                continue

            # Take first token if extra stuff exists
            token = line.split()[0].strip()
            if not (token.upper().startswith('X') or token.upper().startswith('Y')):
                continue

            m_coord = coord_re.match(token.upper())
            if not m_coord:
                continue

            x_part = m_coord.group(1)
            y_part = m_coord.group(2)

            if x_part is None and y_part is None:
                continue

            last_x_int, last_y_int = last_xy_by_tool.get(current_tool, (None, None))

            if x_part is not None:
                last_x_int = self._coord_str_to_int_heuristic(x_part, last_x_int)
            if y_part is not None:
                last_y_int = self._coord_str_to_int_heuristic(y_part, last_y_int)

            last_xy_by_tool[current_tool] = (last_x_int, last_y_int)

            if last_x_int is None or last_y_int is None:
                continue

            x_mm = self._int_to_mm(last_x_int)
            y_mm = self._int_to_mm(last_y_int)

            holes_data.append({
                "x": x_mm,
                "y": y_mm,
                "tool_id": current_tool,
                "original_cord_value": token,
            })

        if not tools:
            raise ValueError("No tool definitions found in drill file")
        if not holes_data:
            raise ValueError("No hole coordinates found in drill file")

        logger.info(
            f"Regex parser extracted {len(tools)} tools and {len(holes_data)} holes "
            f"(format={self._coord_total_digits - self._coord_decimals}:{self._coord_decimals}, "
            f"zero_suppression={self._effective_zero_suppression()}, metric={self._unit_is_metric})"
        )
        return holes_data, tools

    # ----------------------------
    # LLM fallback (unchanged)
    # ----------------------------
    def _parse_with_llm(self, content: str) -> tuple[List[Dict], Dict[str, float]]:
        """
        Parse drill file content using LLM (fallback for non-standard formats)

        Returns:
            Tuple of (holes_data, tools)
        """
        max_chars = 50000
        if len(content) > max_chars:
            lines = content.split('\n')
            header_lines = lines[:100]
            data_lines = lines[100:100+1000]
            content = '\n'.join(header_lines + data_lines)
            logger.warning(f"Truncated drill file to {len(content)} characters for LLM processing")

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
            2. A SAMPLE of hole positions with their associated tool IDs (up to 1000 holes)

            The file contains:
            - Tool definitions (e.g., 'T01F00S00C0.7000' means tool T01 has diameter 0.7 mm)
            - Tool selection lines (e.g., 'T01' means subsequent holes use tool T01)
            - Hole coordinates (modal; sometimes only X or only Y is present and the other axis should stay the same as previous)
            - Units: 'METRIC' (millimeters) or 'INCH' (convert to mm: 1 inch = 25.4 mm)
            - Coordinate format: e.g. 4:4 => implied decimals, often with zero suppression (LZ/TZ)

            Return a JSON object with:
            1. 'tools': Dictionary mapping tool IDs to diameters (e.g., {{"T01": 0.7, "T02": 1.1}})
            2. 'holes': List of objects with 'x', 'y', 'tool_id', and 'original_cord_value' properties

            {format_instructions}

            Content: {content}
            """
        )
        chain = prompt | self.llm_json | parser
        response = chain.invoke({"content": content})

        return response["holes"], response["tools"]

    # ----------------------------
    # Execute
    # ----------------------------
    def execute(
        self,
        drill_positions_file: str,
        diameters: Dict[str, float] | None = None,
        layer_thickness: float | None = None
    ) -> List[Hole]:
        """
        Extract hole positions, tool IDs, and diameters from drill file
        """
        try:
            drill_path = self.project_dir / drill_positions_file
            self.validate_path(drill_path, is_file=True)

            encodings = ['utf-8', 'latin-1', 'windows-1252']
            content = None
            for encoding in encodings:
                try:
                    with open(drill_path, 'r', encoding=encoding) as f:
                        content = f.read()
                        logger.info(
                            f"Loaded drill positions file {drill_path} with encoding {encoding} "
                            f"(truncated): {content[:100]}..."
                        )
                        break
                except UnicodeDecodeError:
                    logger.warning(f"Failed to load {drill_path} with encoding {encoding}")
                    continue

            if content is None:
                raise ValueError(f"Could not decode {drill_path} with tried encodings: {encodings}")

            try:
                holes_data, tools = self._parse_excellon_with_regex(content)
                logger.info(f"Successfully parsed with regex: {len(holes_data)} holes, {len(tools)} tools")
                verified_holes = holes_data
            except Exception as regex_error:
                logger.warning(f"Regex parsing failed: {regex_error}, falling back to LLM")
                holes_data, tools = self._parse_with_llm(content)
                verified_holes = holes_data

            logger.info("hole_positions_response:\n%s", pformat({'tools': tools, 'holes': len(verified_holes)}))
            logger.info("tools:\n%s", pformat(tools))
            logger.info(f"holes_data: {len(verified_holes)} holes extracted")

            final_layer_thickness = layer_thickness if layer_thickness is not None else self.layer_thickness
            if final_layer_thickness is None:
                final_layer_thickness = 0.0

            holes: List[Hole] = []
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
