"""
THT Solder Calculator - Backward Compatibility Wrapper
This file maintains backward compatibility by re-exporting the refactored version
"""
import logging
import json
from pathlib import Path

# Import from refactored version
from tht_solder_calc_refactored import THTSolderCalculator
from models import THTComponent, Hole

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Re-export for backward compatibility
__all__ = ['THTSolderCalculator', 'THTComponent', 'Hole']


def main():
    """Main execution function"""
    logger.info("========================================")
    project_dir = r"C:\Users\was\Documents\SIPBB\Flexi-THT\2512_008_02_Pogo_Pin_v1.01"
    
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
