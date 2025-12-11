"""PDF scraping and validation node."""

import logging
import os
import tempfile
from typing import Dict, Any, List
import requests
import pdfplumber
import fitz  # PyMuPDF
from PIL import Image
import io
from langchain_openai import ChatOpenAI
from langchain.prompts import PromptTemplate

logger = logging.getLogger(__name__)


class ScrapePdfNode:
    """Downloads and validates PDF datasheets."""
    
    def __init__(self, llm: ChatOpenAI, pdf_images_dir: str = "./pdf_images"):
        """Initialize the scrape PDF node.
        
        Args:
            llm: Language model for PDF validation
            pdf_images_dir: Directory to save extracted images
        """
        self.llm = llm
        self.pdf_images_dir = pdf_images_dir
        os.makedirs(self.pdf_images_dir, exist_ok=True)
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node to scrape and validate PDFs.
        
        Args:
            state: Current workflow state
            
        Returns:
            Updated state with PDF text and images
        """
        logger.info("Entering node_scrape_pdf")
        
        if not state.get("candidate_pdf_urls"):
            logger.warning("No candidate PDFs to scrape")
            state["feedback"] = "No candidate PDFs to scrape."
            state["retry_count"] += 1
            return state
        
        temp_pdf_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temp_pdf:
                temp_pdf_path = temp_pdf.name
            
            for url in state["candidate_pdf_urls"]:
                logger.info(f"Processing PDF at {url}")
                
                try:
                    # Download PDF
                    response = requests.get(url, stream=True, timeout=10)
                    response.raise_for_status()
                    
                    with open(temp_pdf_path, "wb") as f:
                        f.write(response.content)
                    
                    # Extract text
                    text = self._extract_text(temp_pdf_path)
                    
                    # Extract images
                    images = self._extract_images(temp_pdf_path)
                    state["pdf_images"] = images
                    
                    # Validate PDF
                    if self._validate_pdf(text, state):
                        state["final_pdf_url"] = url
                        state["pdf_text"] = text
                        logger.info(f"Valid datasheet found at {url}")
                        return state
                    else:
                        state["feedback"] = f"PDF at {url} is not a valid datasheet"
                        logger.warning(state["feedback"])
                        
                except Exception as e:
                    logger.error(f"Failed to process PDF at {url}: {str(e)}")
                    state["feedback"] = f"Failed to process PDF at {url}: {str(e)}"
        
        finally:
            if temp_pdf_path and os.path.exists(temp_pdf_path):
                os.remove(temp_pdf_path)
                logger.info(f"Removed temporary file: {temp_pdf_path}")
        
        state["retry_count"] += 1
        logger.info(f"Incremented retry_count to {state['retry_count']}")
        
        return state
    
    def _extract_text(self, pdf_path: str) -> str:
        """Extract text from PDF.
        
        Args:
            pdf_path: Path to PDF file
            
        Returns:
            Extracted text
        """
        text = ""
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                extracted = page.extract_text()
                if extracted:
                    text += extracted + "\n"
                
                tables = page.extract_tables()
                for table in tables:
                    for row in table:
                        text += " ".join([str(cell) for cell in row if cell]) + "\n"
        
        return text
    
    def _extract_images(self, pdf_path: str) -> List[bytes]:
        """Extract images from PDF.
        
        Args:
            pdf_path: Path to PDF file
            
        Returns:
            List of image bytes
        """
        images: List[bytes] = []
        doc = fitz.open(pdf_path)
        
        try:
            for page_num, page in enumerate(doc):
                image_list = page.get_images(full=True)
                for img_index, img in enumerate(image_list):
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    images.append(image_bytes)
                    
                    # Save image as PNG
                    image = Image.open(io.BytesIO(image_bytes))
                    filename = f"{self.pdf_images_dir}/page_{page_num + 1}_img_{img_index + 1}.png"
                    image.save(filename, "PNG")
                    logger.info(f"Saved image to {filename}")
        finally:
            doc.close()
        
        return images
    
    def _validate_pdf(self, text: str, state: Dict[str, Any]) -> bool:
        """Validate if PDF is a datasheet for the component.
        
        Args:
            text: Extracted PDF text
            state: Current workflow state
            
        Returns:
            True if valid datasheet, False otherwise
        """
        prompt = PromptTemplate(
            input_variables=["text", "manufacturer", "part_number"],
            template=(
                "Does the following PDF text contain a datasheet for a component with "
                "manufacturer '{manufacturer}' and part_number '{part_number}'? "
                "Respond with 'Yes' or 'No' and a brief explanation.\n\nText: {text}"
            )
        )
        
        response = self.llm.invoke(prompt.format(
            text=text[:2000],
            manufacturer=state["manufacturer_name"],
            part_number=state["manufacturer_part_number"]
        )).content.strip()
        
        logger.info(f"PDF validation response: {response}")
        
        return response.startswith("Yes")
