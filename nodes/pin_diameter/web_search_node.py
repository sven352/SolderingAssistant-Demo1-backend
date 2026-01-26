"""Simplified web search node for finding PDF datasheets."""

import logging
import re
from typing import Dict, Any, List
from langchain_openai import ChatOpenAI
from duckduckgo_search import DDGS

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
        all_results = []
        
        for i, query in enumerate(strategies, 1):
            logger.info(f"Strategy {i}/{len(strategies)}: {query}")
            
            try:
                # Perform REAL web search using DuckDuckGo
                with DDGS() as ddgs:
                    search_results = list(ddgs.text(query, max_results=10))
                
                logger.info(f"DuckDuckGo returned {len(search_results)} results")
                
                # Extract URLs and metadata
                for result in search_results:
                    url = result.get('href', '')
                    title = result.get('title', '')
                    snippet = result.get('body', '')
                    
                    if url:
                        all_urls.append(url)
                        all_results.append({
                            'url': url,
                            'title': title,
                            'snippet': snippet
                        })
                
                # Count PDF URLs found
                pdf_urls = [url for url in all_urls if url.lower().endswith('.pdf')]
                logger.info(f"Found {len(all_urls)} URLs total ({len(pdf_urls)} PDFs)")
                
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
        
        # Use LLM to rank and filter the real search results
        if all_results:
            ranked_results = self._rank_results_with_llm(all_results, manufacturer, part_number)
            pdf_urls = [r['url'] for r in ranked_results if self._is_pdf_url(r['url'])][:5]
            page_urls = [r['url'] for r in ranked_results if not self._is_pdf_url(r['url'])][:5]
        
        # Store results (prioritize PDFs)
        state['candidate_pdf_urls'] = pdf_urls[:5]
        state['candidate_page_urls'] = page_urls[:5]
        state['search_results'] = all_results[:10]  # Use real search results
        
        # Update feedback
        if pdf_urls:
            state['feedback'] = f"Found {len(pdf_urls)} PDF datasheet(s)"
            logger.info(f"✅ Success: {len(pdf_urls)} PDF URLs found")
        else:
            state['feedback'] = f"No PDF URLs found with {len(strategies)} strategies"
            logger.warning(f"⚠️ No PDF URLs found, found {len(page_urls)} pages")
            state['retry_count'] = retry_count + 1
        
        return state
    
    def _rank_results_with_llm(self, results: List[Dict], manufacturer: str, part_number: str) -> List[Dict]:
        """Use LLM to rank and filter search results for relevance.
        
        Args:
            results: List of search results with url, title, snippet
            manufacturer: Component manufacturer name
            part_number: Component part number
            
        Returns:
            Ranked list of results (most relevant first)
        """
        try:
            # Format results for LLM analysis
            results_text = ""
            for i, result in enumerate(results, 1):
                results_text += f"{i}. {result['title']}\n   URL: {result['url']}\n   Snippet: {result['snippet'][:200]}...\n\n"
            
            prompt = f"""Analyze these search results for finding a datasheet for {manufacturer} {part_number}.
Rank them by relevance for finding component datasheets/specifications.

Search Results:
{results_text}

Return ONLY a comma-separated list of the result numbers (1-{len(results)}) in order of relevance (most relevant first).
Prioritize:
1. Direct PDF datasheets
2. Mouser, DigiKey, official manufacturer pages
3. URLs containing the exact part number
4. URLs with "datasheet" or "specifications"

Example output: 3,1,7,2"""
            
            response = self.llm.invoke(prompt)
            response_text = str(response.content).strip()
            
            # Parse the ranking
            try:
                rankings = [int(x.strip()) - 1 for x in response_text.split(',') if x.strip().isdigit()]
                ranked_results = []
                
                # Add results in ranked order
                for idx in rankings:
                    if 0 <= idx < len(results):
                        ranked_results.append(results[idx])
                
                # Add any missed results at the end
                added_indices = set(rankings)
                for i, result in enumerate(results):
                    if i not in added_indices:
                        ranked_results.append(result)
                
                logger.info(f"LLM ranked {len(ranked_results)} results")
                return ranked_results
                
            except Exception as e:
                logger.warning(f"Could not parse LLM ranking: {e}")
                return results
                
        except Exception as e:
            logger.warning(f"LLM ranking failed: {e}")
            return results
    
    def _extract_urls(self, text: str) -> List[str]:
        """Extract URLs from text response (kept for compatibility).
        
        Args:
            text: Text containing URLs
            
        Returns:
            List of extracted URLs
        """
        # This method is now mainly for backward compatibility
        # The real search uses direct URL extraction from API results
        url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+(?:\.pdf|[^\s<>"{}|\\^`\[\]]*)'
        found_urls = re.findall(url_pattern, text)
        
        # Clean URLs (remove trailing punctuation)
        cleaned_urls = []
        for url in found_urls:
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
