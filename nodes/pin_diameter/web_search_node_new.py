"""Simplified web search node for finding PDF datasheets."""

import logging
import re
from typing import Dict, Any, List
from langchain_openai import ChatOpenAI

logger = logging.getLogger(__name__)


class WebSearchNode:
    """Searches for datasheet PDF URLs using multi-strategy approach."""
    
    def __init__(self, llm: ChatOpenAI):
        """Initialize the web search node.
        
        Args:
            llm: Language model for web search
        """
        self.llm = llm
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to search for PDF datasheets.
        
        Args:
            state: Current workflow state with manufacturer_name and manufacturer_part_number
            
        Returns:
            Updated state with candidate_pdf_urls
        """
        manufacturer = state['manufacturer_name']
        part_number = state['manufacturer_part_number']
        retry_count = state.get('retry_count', 0)
        
        logger.info(f"Searching for {manufacturer} {part_number} datasheet (attempt {retry_count + 1})")
        
        # Initialize state
        state['candidate_pdf_urls'] = []
        state['search_results'] = []
        
        # Extract manufacturer domain for targeted search
        manufacturer_domain = self._extract_domain(manufacturer)
        
        # Define search strategies based on retry attempt
        if retry_count == 0:
            # First attempt: Direct PDF search
            strategies = [
                f'{manufacturer} {part_number} datasheet filetype:pdf',
                f'{part_number} datasheet site:mouser.com OR site:digikey.com filetype:pdf',
                f'{part_number} datasheet site:{manufacturer_domain} filetype:pdf',
            ]
        elif retry_count == 1:
            # Second attempt: Try product series and broader search
            series = self._extract_series(part_number)
            strategies = [
                f'{manufacturer} {series} series datasheet filetype:pdf',
                f'{manufacturer} {series} specifications PDF',
                f'{part_number} technical data sheet',
            ]
        else:
            # Final attempt: Very broad search
            series = self._extract_series(part_number)
            strategies = [
                f'{manufacturer} {series} connector datasheet',
                f'{part_number} pin specifications',
                f'{manufacturer} {part_number}',
            ]
        
        # Try each strategy until we find PDF URLs
        all_urls = []
        for i, query in enumerate(strategies, 1):
            logger.info(f"Strategy {i}/{len(strategies)}: {query}")
            
            try:
                # Perform web search
                response = self.llm.invoke(
                    f"Perform a web search for: {query}\n\n"
                    "CRITICAL: Prioritize finding direct PDF datasheet URLs.\n"
                    "Return a comma-separated list of up to 5 URLs that are most likely "
                    "to be PDF datasheets or pages containing datasheet download links.\n"
                    "Format: https://example.com/file.pdf, https://example2.com/datasheet\n"
                    "Return ONLY URLs, no additional text.",
                    tools=[{"type": "web_search"}]
                )
                
                # Extract text content
                if isinstance(response.content, list):
                    text_content = " ".join(
                        item.get("text", "")
                        for item in response.content
                        if isinstance(item, dict) and "text" in item
                    )
                else:
                    text_content = str(response.content).strip() if response.content else ""
                
                logger.debug(f"Search response: {text_content}")
                
                # Extract URLs from response
                urls = self._extract_urls(text_content)
                all_urls.extend(urls)
                
                # Count PDF URLs found
                pdf_urls = [url for url in all_urls if url.lower().endswith('.pdf')]
                logger.info(f"Found {len(urls)} URLs ({len(pdf_urls)} PDFs)")
                
                # If we found PDFs, we can stop
                if len(pdf_urls) >= 2:
                    logger.info(f"Success with strategy {i}: {len(pdf_urls)} PDFs found")
                    break
                    
            except Exception as e:
                logger.error(f"Search strategy {i} failed: {str(e)}")
                continue
        
        # Remove duplicates and separate PDFs from pages
        unique_urls = list(dict.fromkeys(all_urls))  # Preserve order
        pdf_urls = [url for url in unique_urls if self._is_pdf_url(url)]
        page_urls = [url for url in unique_urls if not self._is_pdf_url(url)]
        
        # Store results (prioritize PDFs)
        state['candidate_pdf_urls'] = pdf_urls[:5]
        state['candidate_page_urls'] = page_urls[:5]
        state['search_results'] = [
            {'url': url, 'title': '', 'snippet': ''} 
            for url in unique_urls[:10]
        ]
        
        # Update feedback
        if pdf_urls:
            state['feedback'] = f"Found {len(pdf_urls)} PDF datasheet(s)"
            logger.info(f"✅ Success: {len(pdf_urls)} PDF URLs found")
        else:
            state['feedback'] = f"No PDF URLs found with {len(strategies)} strategies"
            logger.warning(f"⚠️ No PDF URLs found, found {len(page_urls)} pages")
            state['retry_count'] = retry_count + 1
        
        return state
    
    def _extract_urls(self, text: str) -> List[str]:
        """Extract URLs from text response.
        
        Args:
            text: Text containing URLs
            
        Returns:
            List of extracted URLs
        """
        # Method 1: Split by comma (if formatted as requested)
        urls = []
        if ',' in text:
            parts = [p.strip() for p in text.split(',')]
            urls.extend([p for p in parts if p.startswith('http')])
        
        # Method 2: Regex pattern for URLs
        url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+(?:\.pdf|[^\s<>"{}|\\^`\[\]]*)'
        found_urls = re.findall(url_pattern, text)
        urls.extend(found_urls)
        
        # Clean URLs (remove trailing punctuation)
        cleaned_urls = []
        for url in urls:
            url = re.sub(r'[,;:)\]]+$', '', url)  # Remove trailing punctuation
            if url and url.startswith('http'):
                cleaned_urls.append(url)
        
        return cleaned_urls
    
    def _is_pdf_url(self, url: str) -> bool:
        """Check if URL is a direct PDF link.
        
        Args:
            url: URL to check
            
        Returns:
            True if URL ends with .pdf
        """
        return url.lower().endswith('.pdf')
    
    def _extract_domain(self, manufacturer: str) -> str:
        """Extract likely domain from manufacturer name.
        
        Args:
            manufacturer: Manufacturer name
            
        Returns:
            Likely domain name
        """
        # Remove common suffixes and clean name
        clean_name = manufacturer.lower()
        clean_name = re.sub(r'\s+(inc|corp|corporation|ltd|limited|electronics|semiconductor).*$', '', clean_name)
        clean_name = clean_name.replace(' ', '')
        return f"{clean_name}.com"
    
    def _extract_series(self, part_number: str) -> str:
        """Extract series name from part number.
        
        Args:
            part_number: Component part number (e.g., XG8T-0831)
            
        Returns:
            Series name (e.g., XG8T)
        """
        # Take prefix before numbers or special chars
        match = re.match(r'^([A-Z]+\d*[A-Z]*)', part_number.upper())
        return match.group(1) if match else part_number
