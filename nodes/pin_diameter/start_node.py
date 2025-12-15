"""Start node for pin diameter workflow."""

import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)


class StartNode:
    """Initializes the pin diameter extraction workflow."""
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to initialize state.
        
        Args:
            state: Current workflow state
            
        Returns:
            Initialized state
            Creates search_query by combining manufacturer name and part number
        """
        logger.info(
            f"Starting node_start for component {state['manufacturer_name']} "
            f"{state['manufacturer_part_number']}"
        )
        
        state["search_query"] = (
            f"{state['manufacturer_name']} {state['manufacturer_part_number']} datasheet"
        )
        state["retry_count"] = 0
        state["max_retries"] = 2
        state["feedback"] = ""
        state["candidate_page_urls"] = []
        state["pin_diameter"] = None
        state["pdf_text"] = None
        state["pdf_images"] = []
        
        logger.info(
            f"Initialized state: search_query={state['search_query']}, "
            f"retry_count={state['retry_count']}"
        )
        
        return state
