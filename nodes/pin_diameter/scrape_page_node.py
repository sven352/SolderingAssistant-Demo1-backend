"""Page scraping node for extracting PDF links."""

import logging
import re
from typing import Dict, Any
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class ScrapePageNode:
    """Scrapes web pages to find datasheet PDF links."""
    
    def __init__(self):
        """Initialize the scrape page node."""
        self.headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to scrape pages.
        
        Args:
            state: Current workflow state
            
        Returns:
            Updated state with extracted PDF URLs
        """
        logger.info("Entering node_scrape_page")
        
        if not state.get("candidate_page_urls"):
            logger.warning("No candidate pages to scrape")
            state["feedback"] = "No candidate pages to scrape."
            return state
        
        for url in state["candidate_page_urls"]:
            logger.info(f"Scraping page at {url}")
            
            try:
                response = requests.get(url, headers=self.headers, timeout=10)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                
                datasheet_link = None
                
                # Search in tables
                for table in soup.find_all("table"):
                    for row in table.find_all("tr"):
                        if "Datasheet" in row.text:
                            link = row.find("a", href=True)
                            if link and link["href"].lower().endswith(".pdf"):
                                datasheet_link = link["href"]
                                if not datasheet_link.startswith("http"):
                                    datasheet_link = urljoin(url, datasheet_link)
                                break
                    if datasheet_link:
                        break
                
                # Search in links
                if not datasheet_link:
                    for link in soup.find_all("a", href=True, string=re.compile(r"Datasheet", re.I)):
                        if link["href"].lower().endswith(".pdf"):
                            datasheet_link = link["href"]
                            if not datasheet_link.startswith("http"):
                                datasheet_link = urljoin(url, datasheet_link)
                            break
                
                if datasheet_link:
                    state["candidate_pdf_urls"].append(datasheet_link)
                    logger.info(f"Found datasheet link: {datasheet_link}")
                else:
                    state["feedback"] = f"No datasheet link found on page: {url}"
                    logger.warning(state["feedback"])
                    
            except Exception as e:
                logger.error(f"Failed to scrape page at {url}: {str(e)}")
                state["feedback"] = f"Page scrape failed at {url}: {str(e)}"
        
        state["candidate_pdf_urls"] = state["candidate_pdf_urls"][:3]
        logger.info(f"Updated candidate PDF URLs: {state['candidate_pdf_urls']}")
        
        return state
