"""
Node validation system for THT Soldering Assistant workflow.
Defines success/failure criteria for each node and provides validation functions.
"""
from typing import Dict, Any, List, Optional, Tuple
import logging
import re

logger = logging.getLogger(__name__)


class NodeValidationError(Exception):
    """Exception raised when node validation fails"""
    def __init__(self, node_name: str, missing_fields: List[str], error_message: str):
        self.node_name = node_name
        self.missing_fields = missing_fields
        self.error_message = error_message
        super().__init__(f"Node {node_name} validation failed: {error_message}")


class NodeValidator:
    """Validates workflow node inputs and outputs against success criteria"""
    
    @staticmethod
    def validate_node_success(node_name: str, input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """
        Validate if a node executed successfully based on its input/output data.
        
        Args:
            node_name: Name of the node to validate
            input_data: Input data that was passed to the node
            output_data: Output data produced by the node
            
        Returns:
            Tuple of (is_successful, missing_fields, validation_message)
        """
        validation_method = getattr(NodeValidator, f"_validate_{node_name}", None)
        if validation_method:
            return validation_method(input_data, output_data)
        else:
            # Default validation - just check if output exists
            if output_data is None or output_data == {}:
                return False, [], f"Node {node_name} produced no output"
            return True, [], f"Node {node_name} completed successfully"
    
    @staticmethod
    def get_required_inputs(node_name: str) -> Dict[str, str]:
        """
        Get required input fields and their descriptions for a node.
        
        Args:
            node_name: Name of the node
            
        Returns:
            Dictionary mapping field names to descriptions
        """
        input_requirements = {
            "IdentifyRelevantFiles": {
                "project_dir": "Path to the project directory. Accepts Windows (C:\\path\\to\\project) or Linux (/home/user/project) style paths."
            },
            
            "ExtractTHTComponents": {
                "bom_file": "Path to BOM (Bill of Materials) file containing component specifications"
            },
            
            "ExtractComponentPositions": {
                "pick_place_file": "Path to Pick & Place file containing component placement coordinates"
            },
            
            "ExtractLayerThickness": {
                "layer_stack_file": "Path to layer stack file containing PCB thickness information"
            },
            
            "ExtractHoleDiameters": {
                "drill_diameters_file": "Path to drill file containing hole diameter specifications"
            },
            
            "ExtractHolePositions": {
                "drill_positions_file": "Path to drill file containing hole position coordinates",
                "diameters": "Dictionary mapping hole diameters from ExtractHoleDiameters",
                "layer_thickness": "PCB layer thickness value from ExtractLayerThickness"
            },
            
            "SearchUrls": {
                "tht_components": "List of THT components with manufacturer and part number information"
            },
            
            "ScrapeAttributes": {
                "url_search_results": "Dictionary of component URLs found by SearchUrls node"
            },
            
            "InferDimensions": {
                "attribute_results": "Dictionary of scraped component attributes from ScrapeAttributes node"
            },
            
            "WebSearch": {
                "tht_components": "List of THT components with manufacturer and part number information",
                "alternative_pdf_urls": "Optional: Direct URLs to relevant component datasheets if search fails",
                "component_info": "Component manufacturer name and part number for manual search"
            },
            
            "ScrapePdf": {
                "web_search_results": "Dictionary of web search results from WebSearch node containing PDF URLs",
                "alternative_pdf_urls": "Optional: Direct URLs to relevant component datasheets",
                "manual_pdf_content": "Optional: Manually extracted text and images from component datasheets",
                "datasheet_files": "Optional: Local PDF files to process instead of URLs"
            },
            
            "PinDiameterFromImage": {
                "pdf_scrape_results": "Dictionary of PDF content and images from ScrapePdf node"
            },
            
            "MatchPinsToHoles": {
                "holes": "List of hole positions and diameters from ExtractHolePositions",
                "positions": "Dictionary of component center positions from ExtractComponentPositions", 
                "dimension_results": "Dictionary of component dimensions from InferDimensions",
                "pin_diameter_results": "Dictionary of pin diameters from PinDiameterFromImage"
            },
            
            "CalculateSolderVolume": {
                "matches": "List of matched pin-hole pairs from MatchPinsToHoles node"
            }
        }
        
        return input_requirements.get(node_name, {})
    
    # Specific validation methods for each node (working backward from final)
    
    @staticmethod
    def _validate_CalculateSolderVolume(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate final solder volume calculation node"""
        missing_fields = []
        
        # Check input: must have matches with required geometric data
        matches = input_data if isinstance(input_data, list) else []
        if not matches:
            missing_fields.append("matches")
            return False, missing_fields, "No pin-hole matches provided for solder volume calculation"
        
        # Check each match has required fields
        required_match_fields = ['component_id', 'hole_diameter', 'pin_diameter', 'hole_layer_thickness']
        for i, match in enumerate(matches):
            for field in required_match_fields:
                if field not in match or match[field] is None:
                    missing_fields.append(f"matches[{i}].{field}")
        
        if missing_fields:
            return False, missing_fields, f"Missing required fields in pin-hole matches: {missing_fields}"
        
        # Check output: must have volume calculations
        results = output_data if isinstance(output_data, list) else []
        if not results:
            return False, [], "Node failed to produce solder volume results"
        
        # Validate each result has volume calculation
        for i, result in enumerate(results):
            if 'solder_volume' not in result or result['solder_volume'] is None:
                return False, [], f"Missing solder volume calculation in result {i}"
            
            # Volume should be non-negative (could be zero if pin fills hole completely)
            try:
                volume = float(str(result['solder_volume']).replace('mm³', '').strip())
                if volume < 0:
                    return False, [], f"Invalid negative solder volume in result {i}: {volume}"
            except (ValueError, TypeError):
                return False, [], f"Invalid solder volume format in result {i}: {result['solder_volume']}"
        
        return True, [], f"Successfully calculated solder volume for {len(results)} pin-hole matches"
    
    @staticmethod
    def _validate_MatchPinsToHoles(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate pin-to-hole matching node"""
        missing_fields = []
        
        # Check input data structure (input_data should be kwargs dict)
        if not isinstance(input_data, dict):
            return False, [], "Invalid input data format - expected dictionary"
        
        # Check required input fields
        if 'holes' not in input_data or not input_data['holes']:
            missing_fields.append("holes")
        
        if 'positions' not in input_data or not input_data['positions']:
            missing_fields.append("positions") 
            
        if 'dimension_results' not in input_data or not input_data['dimension_results']:
            missing_fields.append("dimension_results")
            
        if 'pin_diameter_results' not in input_data or not input_data['pin_diameter_results']:
            missing_fields.append("pin_diameter_results")
        
        if missing_fields:
            return False, missing_fields, f"Missing required input data: {missing_fields}"
        
        # Check output: must have successful matches
        matches = output_data if isinstance(output_data, list) else []
        if not matches:
            return False, [], "No pin-hole matches found - check component positions and hole locations"
        
        # Validate match data quality
        required_fields = ['component_id', 'hole_x', 'hole_y', 'hole_diameter', 'pin_diameter']
        for i, match in enumerate(matches):
            for field in required_fields:
                if field not in match or match[field] is None:
                    return False, [], f"Match {i} missing required field: {field}"
        
        return True, [], f"Successfully matched {len(matches)} pins to holes"
    
    @staticmethod
    def _validate_PinDiameterFromImage(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate pin diameter extraction from datasheet images"""
        missing_fields = []
        
        # Check input: must have PDF scrape results with images
        if not isinstance(input_data, dict):
            missing_fields.append("pdf_scrape_results")
            return False, missing_fields, "Missing PDF scrape results with component images"
        
        # Check output: must have pin diameter data for components
        if not isinstance(output_data, dict) or not output_data:
            return False, [], "No pin diameter results extracted from images"
        
        # Check each component has pin diameter information
        valid_components = 0
        for comp_id, pin_data in output_data.items():
            if isinstance(pin_data, dict) and 'pin_diameter' in pin_data and pin_data['pin_diameter']:
                try:
                    # Validate pin diameter is a reasonable value (0.1mm to 5mm)
                    diameter_str = str(pin_data['pin_diameter']).replace('mm', '').strip()
                    diameter = float(diameter_str)
                    if 0.1 <= diameter <= 5.0:
                        valid_components += 1
                except (ValueError, TypeError):
                    continue
        
        if valid_components == 0:
            return False, [], "No valid pin diameters extracted - check datasheet image quality"
        
        return True, [], f"Successfully extracted pin diameters for {valid_components} components"
    
    @staticmethod
    def _validate_ScrapePdf(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate PDF scraping for datasheets"""
        missing_fields = []
        
        # Check input: must have web search results with PDF URLs
        if not isinstance(input_data, dict):
            missing_fields.append("web_search_results")
            return False, missing_fields, "Missing web search results with PDF URLs"
        
        # Check output: must have scraped content
        if not isinstance(output_data, dict) or not output_data:
            return False, [], "No PDF content scraped from datasheets"
        
        # Check for useful content - look at the actual structure
        valid_scrapes = 0
        for comp_id, scrape_data in output_data.items():
            if isinstance(scrape_data, dict):
                # Check if scraping was successful based on multiple indicators
                pdf_urls = scrape_data.get('candidate_pdf_urls', [])
                feedback = scrape_data.get('feedback', '')
                
                # If there were no PDFs to scrape, this is a failure
                if not pdf_urls or len(pdf_urls) == 0:
                    continue
                    
                # Check if scraping produced useful content
                has_pdf_text = scrape_data.get('pdf_text') and len(scrape_data['pdf_text']) > 100
                has_images = scrape_data.get('pdf_images') and len(scrape_data['pdf_images']) > 0
                has_final_url = scrape_data.get('final_pdf_url')
                has_downloaded_path = scrape_data.get('downloaded_pdf_path')
                
                # Success indicators: meaningful text content AND images extracted
                if has_pdf_text and has_images and (has_final_url or has_downloaded_path):
                    valid_scrapes += 1
                elif feedback and 'successfully' in feedback.lower():
                    valid_scrapes += 1
        
        if valid_scrapes == 0:
            return False, [], "No useful content extracted from PDFs - check PDF accessibility and relevance"
        
        return True, [], f"Successfully scraped content from {valid_scrapes} component datasheets"
    
    @staticmethod
    def _validate_WebSearch(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate web search for component datasheets"""
        missing_fields = []
        
        # Check input: must have THT components
        if not isinstance(input_data, list) or not input_data:
            missing_fields.append("tht_components")
            return False, missing_fields, "Missing THT components for web search"
        
        # Check output: must have search results
        if not isinstance(output_data, dict) or not output_data:
            return False, [], "No web search results found for components"
        
        # Check for useful URLs - look for candidate_pdf_urls with relevance scoring
        valid_searches = 0
        for comp_id, search_data in output_data.items():
            if isinstance(search_data, dict):
                pdf_urls = search_data.get('candidate_pdf_urls', [])
                manufacturer = search_data.get('manufacturer_name', '')
                part_number = search_data.get('manufacturer_part_number', '')
                
                if isinstance(pdf_urls, list) and len(pdf_urls) > 0:
                    # Check if at least one PDF URL seems relevant
                    relevant_urls = 0
                    for url in pdf_urls:
                        if isinstance(url, str):
                            url_lower = url.lower()
                            part_lower = part_number.lower() if part_number else ''
                            mfg_lower = manufacturer.lower() if manufacturer else ''
                            
                            # Score the URL for relevance
                            score = 0
                            
                            # High score for part number match
                            if part_lower and part_lower in url_lower:
                                score += 10
                            
                            # Medium score for manufacturer match
                            if mfg_lower and any(word in url_lower for word in mfg_lower.split() if len(word) > 2):
                                score += 5
                            
                            # Penalty for irrelevant content indicators
                            penalty_terms = ['orderable', 'translation', 'table', 'extrusion', 'industrial', 'sim']
                            for term in penalty_terms:
                                if term in url_lower:
                                    score -= 5
                            
                            if score > 0:
                                relevant_urls += 1
                    
                    if relevant_urls > 0:
                        valid_searches += 1
        
        if valid_searches == 0:
            return False, [], "No relevant datasheet PDF URLs found - search results contain mostly irrelevant documents"
        
        return True, [], f"Found relevant datasheet URLs for {valid_searches} components"
    
    @staticmethod
    def _validate_InferDimensions(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate component dimension inference"""
        missing_fields = []
        
        # Check input: must have scraped attributes
        if not isinstance(input_data, dict):
            missing_fields.append("attribute_results")
            return False, missing_fields, "Missing component attributes for dimension inference"
        
        # Check output: must have dimension data
        if not isinstance(output_data, dict) or not output_data:
            return False, [], "No component dimensions inferred"
        
        # Check dimension quality
        valid_dimensions = 0
        for comp_id, dim_data in output_data.items():
            if isinstance(dim_data, dict):
                width = dim_data.get('width') or dim_data.get('component_width')
                length = dim_data.get('length') or dim_data.get('component_length')
                
                if width and length:
                    try:
                        w = float(str(width).replace('mm', '').strip())
                        l = float(str(length).replace('mm', '').strip())
                        if 1.0 <= w <= 50.0 and 1.0 <= l <= 50.0:  # Reasonable component sizes
                            valid_dimensions += 1
                    except (ValueError, TypeError):
                        continue
        
        if valid_dimensions == 0:
            return False, [], "No valid component dimensions inferred - check scraped attributes"
        
        return True, [], f"Successfully inferred dimensions for {valid_dimensions} components"
    
    @staticmethod
    def _validate_ScrapeAttributes(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate component attribute scraping"""
        missing_fields = []
        
        # Check input: must have URLs from search
        if not isinstance(input_data, dict):
            missing_fields.append("url_search_results")
            return False, missing_fields, "Missing URL search results for attribute scraping"
        
        # Check output: must have scraped attributes
        if not isinstance(output_data, dict) or not output_data:
            return False, [], "No component attributes scraped from URLs"
        
        # Check attribute quality
        valid_scrapes = 0
        for comp_id, attr_data in output_data.items():
            if isinstance(attr_data, dict) and attr_data.get('attributes'):
                attributes = attr_data['attributes']
                if isinstance(attributes, dict) and len(attributes) > 0:
                    valid_scrapes += 1
        
        if valid_scrapes == 0:
            return False, [], "No useful attributes scraped - check URL accessibility"
        
        return True, [], f"Successfully scraped attributes for {valid_scrapes} components"
    
    @staticmethod
    def _validate_SearchUrls(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate URL search for component information"""
        missing_fields = []
        
        # Check input: must have THT components
        if not isinstance(input_data, list) or not input_data:
            missing_fields.append("tht_components")
            return False, missing_fields, "Missing THT components for URL search"
        
        # Check output: must have found URLs
        if not isinstance(output_data, dict) or not output_data:
            return False, [], "No URLs found for components"
        
        # Check URL quality
        valid_searches = 0
        for comp_id, search_data in output_data.items():
            if isinstance(search_data, dict) and search_data.get('candidate_urls'):
                urls = search_data['candidate_urls']
                if isinstance(urls, list) and len(urls) > 0:
                    valid_searches += 1
        
        if valid_searches == 0:
            return False, [], "No candidate URLs found - check component manufacturer/part information"
        
        return True, [], f"Found URLs for {valid_searches} components"
    
    @staticmethod
    def _validate_ExtractHolePositions(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate hole position extraction"""
        missing_fields = []
        
        # Check input requirements
        if not isinstance(input_data, dict):
            return False, [], "Invalid input format for hole position extraction"
        
        if 'drill_positions_file' not in input_data:
            missing_fields.append("drill_positions_file")
        if 'diameters' not in input_data:
            missing_fields.append("diameters")
        if 'layer_thickness' not in input_data:
            missing_fields.append("layer_thickness")
            
        if missing_fields:
            return False, missing_fields, f"Missing required inputs: {missing_fields}"
        
        # Check output: must have hole data
        if not isinstance(output_data, list) or not output_data:
            return False, [], "No holes extracted from drill files"
        
        # Validate hole data quality
        valid_holes = 0
        for hole in output_data:
            if isinstance(hole, dict):
                has_position = 'x' in hole and 'y' in hole and hole['x'] is not None and hole['y'] is not None
                has_diameter = 'diameter' in hole and hole['diameter'] is not None
                if has_position and has_diameter:
                    valid_holes += 1
        
        if valid_holes == 0:
            return False, [], "No valid holes with positions and diameters found"
        
        return True, [], f"Successfully extracted {valid_holes} holes with positions and diameters"
    
    @staticmethod
    def _validate_ExtractHoleDiameters(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate hole diameter extraction"""
        missing_fields = []
        
        # Check input: must have drill diameters file
        if not input_data:
            missing_fields.append("drill_diameters_file")
            return False, missing_fields, "Missing drill diameters file"
        
        # Check output: must have diameter mappings
        if not isinstance(output_data, dict) or not output_data:
            return False, [], "No hole diameters extracted from drill file"
        
        # Validate diameter values
        valid_diameters = 0
        for tool_id, diameter in output_data.items():
            try:
                diam_val = float(str(diameter).replace('mm', '').strip())
                if 0.1 <= diam_val <= 10.0:  # Reasonable drill sizes
                    valid_diameters += 1
            except (ValueError, TypeError):
                continue
        
        if valid_diameters == 0:
            return False, [], "No valid drill diameters found - check drill file format"
        
        return True, [], f"Successfully extracted {valid_diameters} drill diameters"
    
    @staticmethod
    def _validate_ExtractLayerThickness(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate layer thickness extraction"""
        missing_fields = []
        
        # Check input: must have layer stack file
        if not input_data:
            missing_fields.append("layer_stack_file")
            return False, missing_fields, "Missing layer stack file"
        
        # Check output: must have thickness value
        if output_data is None:
            return False, [], "No layer thickness extracted from layer stack file"
        
        # Validate thickness value
        try:
            thickness = float(str(output_data).replace('mm', '').strip())
            if thickness <= 0 or thickness > 20:  # Reasonable PCB thickness range
                return False, [], f"Invalid layer thickness value: {thickness}mm"
        except (ValueError, TypeError):
            return False, [], f"Invalid layer thickness format: {output_data}"
        
        return True, [], f"Successfully extracted layer thickness: {thickness}mm"
    
    @staticmethod
    def _validate_ExtractComponentPositions(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate component position extraction"""
        missing_fields = []
        
        # Check input: must have pick and place file
        if not input_data:
            missing_fields.append("pick_place_file")
            return False, missing_fields, "Missing pick and place file"
        
        # Check output: must have position data
        if not isinstance(output_data, dict) or not output_data:
            return False, [], "No component positions extracted from pick and place file"
        
        # Validate position data quality
        valid_positions = 0
        for comp_id, pos_data in output_data.items():
            if isinstance(pos_data, dict):
                has_coords = 'center_x' in pos_data and 'center_y' in pos_data
                coords_valid = (pos_data.get('center_x') is not None and 
                              pos_data.get('center_y') is not None)
                if has_coords and coords_valid:
                    valid_positions += 1
        
        if valid_positions == 0:
            return False, [], "No valid component positions found - check pick and place file format"
        
        return True, [], f"Successfully extracted positions for {valid_positions} components"
    
    @staticmethod
    def _validate_ExtractTHTComponents(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate THT component extraction"""
        missing_fields = []
        
        # Check input: must have BOM file
        if not input_data:
            missing_fields.append("bom_file")
            return False, missing_fields, "Missing BOM file"
        
        # Check output: must have THT components
        if not isinstance(output_data, list) or not output_data:
            return False, [], "No THT components found in BOM file"
        
        # Validate component data quality
        valid_components = 0
        for component in output_data:
            if isinstance(component, dict):
                has_ref = 'ref_id' in component and component['ref_id']
                has_mfg = ('manufacturer_name' in component and component['manufacturer_name'] and
                          'manufacturer_part_number' in component and component['manufacturer_part_number'])
                if has_ref and has_mfg:
                    valid_components += 1
        
        if valid_components == 0:
            return False, [], "No valid THT components with manufacturer information found"
        
        return True, [], f"Successfully extracted {valid_components} THT components"
    
    @staticmethod  
    def _validate_IdentifyRelevantFiles(input_data: Any, output_data: Any) -> Tuple[bool, List[str], str]:
        """Validate file identification"""
        missing_fields = []
        
        # Check output: must have identified files
        if not isinstance(output_data, dict) or not output_data:
            return False, [], "No relevant files identified in project"
        
        # Check for critical file types
        critical_files = ['bom', 'pick_and_place', 'layer_stack', 'drill_diameters', 'drill_positions']
        found_files = []
        
        for file_type in critical_files:
            if file_type in output_data and output_data[file_type]:
                found_files.append(file_type)
            else:
                missing_fields.append(file_type)
        
        if len(found_files) < 3:  # Need at least 3 critical files for basic workflow
            return False, missing_fields, f"Insufficient critical files found. Missing: {missing_fields}"
        
        return True, [], f"Successfully identified {len(found_files)} critical files: {found_files}"