"""Query generation node for datasheet search."""

import logging
from typing import Dict, Any
from langchain_openai import ChatOpenAI
from langchain.prompts import PromptTemplate

logger = logging.getLogger(__name__)


class GenerateQueryNode:
    """Generates optimized search queries for datasheet finding."""
    
    def __init__(self, llm: ChatOpenAI):
        """Initialize the generate query node.
        
        Args:
            llm: Language model for query generation
        """
        self.llm = llm
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to generate search query.
        
        Args:
            state: Current workflow state
            
        Returns:
            Updated state with generated query
        """
        logger.info(f"Entering node_generate_query, retry_count={state['retry_count']}")
        
        if state["retry_count"] >= state["max_retries"]:
            logger.warning(f"Max retries ({state['max_retries']}) reached, setting final_pdf_url to None")
            state["final_pdf_url"] = None
            return state
        
        prompt = PromptTemplate(
            input_variables=["manufacturer", "part_number", "feedback"],
            template=(
                "Generate an optimized web search query to find a PDF datasheet or a page linking to a PDF datasheet "
                "for a component with manufacturer '{manufacturer}' and part number '{part_number}'. "
                "Ensure the query is concise and targets PDF files or distributor pages (e.g., DigiKey, Omron). "
                "If feedback is provided, refine the query based on: '{feedback}'. "
                "Return only the query string."
            )
        )
        
        try:
            query = self.llm.invoke(prompt.format(
                manufacturer=state["manufacturer_name"],
                part_number=state["manufacturer_part_number"],
                feedback=state["feedback"]
            )).content.strip()
            
            state["search_query"] = query
            logger.info(f"Generated search query: {query}")
            
        except Exception as e:
            logger.error(f"Failed to generate search query: {str(e)}")
            state["feedback"] = f"Query generation failed: {str(e)}"
            state["retry_count"] += 1
        
        return state
