"""Improved PDF scraping node that processes only the most relevant PDF."""

import logging
import os
import hashlib
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse

import requests
import pdfplumber
import fitz  # PyMuPDF
from PIL import Image
import io

from langchain_openai import ChatOpenAI
from langchain.prompts import PromptTemplate

logger = logging.getLogger(__name__)


class ScrapePdfNode:
    """Downloads and validates PDF datasheets - processes only the best PDF."""

    def __init__(self, llm: ChatOpenAI, project_dir: str = "./"):
        self.llm = llm
        self.project_dir = project_dir
        
        # Create organized directory structure
        self.pdf_storage_dir = os.path.join(project_dir, "downloaded_pdfs")
        self.pdf_images_dir = os.path.join(project_dir, "pdf_images")
        
        os.makedirs(self.pdf_storage_dir, exist_ok=True)
        os.makedirs(self.pdf_images_dir, exist_ok=True)

        self._session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(max_retries=2)
        self._session.mount("http://", adapter)
        self._session.mount("https://", adapter)

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        logger.info("Entering improved ScrapePdf node")

        candidate_urls = state.get("candidate_pdf_urls", [])
        if not candidate_urls:
            logger.warning("No candidate PDFs to scrape")
            state["feedback"] = "No candidate PDFs to scrape."
            state["retry_count"] += 1
            return state

        manufacturer = state.get("manufacturer_name", "")
        part_number = state.get("manufacturer_part_number", "")
        ref_id = state.get("ref_id", "unknown")

        # Select the best PDF URL (most relevant one)
        best_url = self._select_best_pdf_url(candidate_urls, manufacturer, part_number)
        if not best_url:
            logger.warning("No relevant PDF URLs found")
            state["feedback"] = "No relevant PDF URLs found in candidates."
            state["retry_count"] += 1
            return state

        logger.info(f"Processing best PDF candidate: {best_url}")

        try:
            # Generate meaningful filename and path
            pdf_filename = self._generate_pdf_filename(best_url, ref_id, manufacturer, part_number)
            pdf_path = os.path.join(self.pdf_storage_dir, pdf_filename)
            
            # Check if PDF already exists (avoid re-downloading)
            if os.path.exists(pdf_path):
                logger.info(f"PDF already exists at {pdf_path}, reusing")
            else:
                # Download the PDF
                pdf_bytes = self._download_pdf(best_url)
                if not pdf_bytes:
                    state["feedback"] = f"Failed to download PDF from {best_url}"
                    logger.warning(state["feedback"])
                    state["retry_count"] += 1
                    return state

                # Save PDF to project directory
                with open(pdf_path, "wb") as f:
                    f.write(pdf_bytes)
                logger.info(f"Downloaded PDF saved to {pdf_path}")

            # Extract text and images
            text = self._extract_text(pdf_path)
            image_paths = self._extract_images(pdf_path, pdf_filename, ref_id)

            # Validate the PDF content
            if self._validate_pdf(text, state):
                state["final_pdf_url"] = best_url
                state["downloaded_pdf_path"] = pdf_path
                state["pdf_text"] = text
                state["pdf_images"] = image_paths
                state["feedback"] = f"Successfully processed PDF: {pdf_filename}"
                logger.info(f"Valid datasheet found and processed: {best_url}")
                return state
            else:
                state["feedback"] = f"PDF content validation failed for {best_url}"
                logger.warning(state["feedback"])

        except Exception as e:
            logger.error(f"Failed to process PDF {best_url}: {str(e)}")
            state["feedback"] = f"Failed to process PDF: {str(e)}"

        state["retry_count"] += 1
        return state

    def _select_best_pdf_url(self, urls: List[str], manufacturer: str, part_number: str) -> Optional[str]:
        """Select the most relevant PDF URL based on manufacturer and part number."""
        if not urls:
            return None

        scored_urls = []
        
        for url in urls:
            score = 0
            url_lower = url.lower()
            
            # High score for part number presence
            if part_number and part_number.lower() in url_lower:
                score += 10
            
            # Medium score for manufacturer name presence
            if manufacturer:
                mfg_words = manufacturer.lower().split()
                for word in mfg_words:
                    if len(word) > 2 and word in url_lower:
                        score += 5
            
            # Bonus for datasheet-specific terms
            datasheet_terms = ['datasheet', 'spec', 'manual']
            for term in datasheet_terms:
                if term in url_lower:
                    score += 2
            
            # Penalty for generic/irrelevant terms
            penalty_terms = ['orderable', 'translation', 'table', 'extrusion', 'industrial', 'sim']
            for term in penalty_terms:
                if term in url_lower:
                    score -= 8
            
            scored_urls.append((score, url))
        
        # Sort by score (highest first)
        scored_urls.sort(key=lambda x: x[0], reverse=True)
        
        logger.info(f"URL scoring results for {manufacturer} {part_number}:")
        for i, (score, url) in enumerate(scored_urls[:3]):  # Show top 3
            logger.info(f"  {i+1}. Score {score}: {url}")
        
        # Return the highest scoring URL, even if score is 0
        if scored_urls:
            return scored_urls[0][1]
        return None

    def _generate_pdf_filename(self, url: str, ref_id: str, manufacturer: str, part_number: str) -> str:
        """Generate a meaningful filename for the downloaded PDF."""
        # Extract filename from URL or create one
        parsed = urlparse(url)
        url_filename = os.path.basename(parsed.path)
        
        if url_filename and url_filename.endswith('.pdf'):
            base_name = url_filename[:-4]  # Remove .pdf extension
        else:
            # Create filename from component info
            safe_mfg = "".join(c for c in manufacturer if c.isalnum() or c in "_-")[:15]
            safe_part = "".join(c for c in part_number if c.isalnum() or c in "_-")[:15]
            base_name = f"{safe_mfg}_{safe_part}_datasheet" if safe_mfg and safe_part else "component_datasheet"
        
        # Add component reference and ensure uniqueness
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
        filename = f"{ref_id}_{base_name}_{url_hash}.pdf"
        
        return filename

    def _download_pdf(self, url: str) -> Optional[bytes]:
        """Download PDF from URL."""
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
            "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
            "Connection": "keep-alive",
        }
        try:
            logger.info(f"Downloading PDF from {url}")
            r = self._session.get(url, headers=headers, timeout=30, allow_redirects=True)
            r.raise_for_status()
            
            # Verify content type
            ctype = (r.headers.get("Content-Type") or "").lower()
            if "pdf" not in ctype and not url.lower().endswith(".pdf"):
                logger.warning(f"Downloaded content may not be PDF. Content-Type: {ctype}")
            
            logger.info(f"Successfully downloaded {len(r.content)} bytes from {url}")
            return r.content
        except Exception as e:
            logger.warning(f"PDF download failed ({url}): {str(e)}")
            return None

    def _extract_text(self, pdf_path: str) -> str:
        """Extract text content from PDF."""
        text = ""
        try:
            with pdfplumber.open(pdf_path) as pdf:
                logger.info(f"Extracting text from PDF with {len(pdf.pages)} pages")
                for page_num, page in enumerate(pdf.pages, 1):
                    extracted = page.extract_text()
                    if extracted:
                        text += f"\\n--- Page {page_num} ---\\n"
                        text += extracted + "\\n"

                    # Extract table content
                    tables = page.extract_tables()
                    for table_num, table in enumerate(tables, 1):
                        text += f"\\n--- Page {page_num} Table {table_num} ---\\n"
                        for row in table:
                            text += " | ".join([str(cell) if cell else "" for cell in row]) + "\\n"
                            
                logger.info(f"Extracted {len(text)} characters of text")
        except Exception as e:
            logger.error(f"Failed to extract text from {pdf_path}: {e}")
        
        return text

    def _extract_images(self, pdf_path: str, pdf_filename: str, ref_id: str) -> List[str]:
        """Extract images from PDF and save them with meaningful names."""
        image_paths = []
        pdf_base_name = os.path.splitext(pdf_filename)[0]  # Remove .pdf extension
        
        try:
            doc = fitz.open(pdf_path)
            logger.info(f"Extracting images from PDF with {len(doc)} pages")

            # Extract embedded images
            for page_num, page in enumerate(doc, start=1):
                image_list = page.get_images(full=True)
                for img_index, img in enumerate(image_list, start=1):
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image.get("image")
                    if not image_bytes:
                        continue

                    # Create meaningful filename
                    img_filename = f"{ref_id}_{pdf_base_name}_embedded_p{page_num}_img{img_index}.png"
                    img_path = os.path.join(self.pdf_images_dir, img_filename)

                    try:
                        im = Image.open(io.BytesIO(image_bytes))
                        im.save(img_path, "PNG")
                        image_paths.append(img_path)
                        logger.info(f"Saved embedded image: {img_filename}")
                    except Exception as e:
                        logger.warning(f"Failed to save embedded image: {e}")

            # Render pages to images (for vector drawings)
            MAX_RENDER_PAGES = 6
            zoom = 2.0  # ~144 dpi

            for page_idx in range(min(len(doc), MAX_RENDER_PAGES)):
                page = doc[page_idx]
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat, alpha=False)

                png_bytes = pix.tobytes("png")
                
                # Create meaningful filename for rendered page
                page_filename = f"{ref_id}_{pdf_base_name}_page{page_idx + 1}.png"
                page_path = os.path.join(self.pdf_images_dir, page_filename)

                try:
                    with open(page_path, "wb") as f:
                        f.write(png_bytes)
                    image_paths.append(page_path)
                    logger.info(f"Saved rendered page: {page_filename}")
                except Exception as e:
                    logger.warning(f"Failed to save rendered page: {e}")

            doc.close()
            logger.info(f"Extracted total of {len(image_paths)} images")

        except Exception as e:
            logger.error(f"Failed to extract images from {pdf_path}: {e}")

        return image_paths

    def _validate_pdf(self, text: str, state: Dict[str, Any]) -> bool:
        """Validate that PDF contains relevant datasheet information."""
        if len(text.strip()) < 100:
            logger.warning("PDF text too short to be a valid datasheet")
            return False

        # Basic keyword validation first
        datasheet_keywords = ['pin', 'electrical', 'specification', 'characteristic', 'dimension', 'package']
        text_lower = text.lower()
        keyword_matches = sum(1 for keyword in datasheet_keywords if keyword in text_lower)
        
        if keyword_matches < 2:
            logger.warning(f"PDF lacks datasheet keywords (found {keyword_matches})")
            return False

        # LLM validation for more sophisticated check
        prompt = PromptTemplate(
            input_variables=["text", "manufacturer", "part_number"],
            template=(
                "Does the following PDF text contain a datasheet for a component with "
                "manufacturer '{manufacturer}' and part_number '{part_number}'? "
                "Look for technical specifications, pin configurations, electrical characteristics, or mechanical drawings. "
                "Respond with 'Yes' or 'No' and a brief explanation.\\n\\nText: {text}"
            ),
        )

        try:
            response = self.llm.invoke(
                prompt.format(
                    text=text[:3000],  # Increased text limit for better validation
                    manufacturer=state.get("manufacturer_name", ""),
                    part_number=state.get("manufacturer_part_number", ""),
                )
            ).content.strip()

            logger.info(f"PDF validation response: {response}")
            is_valid = response.lower().startswith("yes")
            
            if is_valid:
                logger.info("PDF validation successful")
            else:
                logger.warning("PDF validation failed by LLM")
                
            return is_valid
            
        except Exception as e:
            logger.error(f"PDF validation failed: {e}")
            # Fallback to keyword validation
            return keyword_matches >= 2
