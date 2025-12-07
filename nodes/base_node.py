"""
Base Node class for all processing nodes in the THT Solder Calculator
Provides logging functionality for inputs and outputs
"""
import logging
from abc import ABC, abstractmethod
from typing import Any, Dict
from pprint import pformat
import time


logger = logging.getLogger(__name__)


class BaseNode(ABC):
    """
    Abstract base class for all processing nodes.
    Each node should implement the execute method.
    """

    def __init__(self, node_name: str):
        """
        Initialize the base node

        Args:
            node_name: Name of the node for logging purposes
        """
        self.node_name = node_name
        logger.info(f"========================================")
        logger.info(f"Initializing Node: {self.node_name}")

    def log_input(self, **kwargs) -> None:
        """Log the input parameters to the node"""
        logger.info(f"[{self.node_name}] INPUT:")
        for key, value in kwargs.items():
            if isinstance(value, (int, float, str, bool, type(None))):
                logger.info(f"  {key}: {value}")
            elif isinstance(value, (list, dict)):
                logger.info(f"  {key}:\n{pformat(value, width=120, indent=4)}")
            else:
                logger.info(f"  {key}: <{type(value).__name__}>")

    def log_output(self, output: Any) -> None:
        """Log the output of the node"""
        logger.info(f"[{self.node_name}] OUTPUT:")
        if isinstance(output, (int, float, str, bool, type(None))):
            logger.info(f"  {output}")
        elif isinstance(output, (list, dict)):
            logger.info(f"{pformat(output, width=120, indent=2)}")
        else:
            logger.info(f"  <{type(output).__name__}>")
        logger.info(f"[{self.node_name}] COMPLETED")
        logger.info("========================================")

    @abstractmethod
    def execute(self, *args, **kwargs) -> Any:
        """
        Execute the node's processing logic
        
        Returns:
            The result of the node's processing
        """
        pass

    def __call__(self, *args, **kwargs) -> Any:
        """
        Call the node's execute method with automatic input/output logging
        
        Returns:
            The result of the execute method
        """
        start_time = time.time()
        
        # Log inputs
        self.log_input(**kwargs)
        
        # Execute the node
        result = self.execute(*args, **kwargs)
        
        # Log outputs
        elapsed = time.time() - start_time
        logger.info(f"[{self.node_name}] Execution time: {elapsed:.2f}s")
        self.log_output(result)
        
        return result
