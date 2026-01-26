"""PDF scraping and validation node."""

import logging
import os
import tempfile
from typing import Dict, Any, List, Optional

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
        self.llm = llm
        self.pdf_images_dir = pdf_images_dir
        os.makedirs(self.pdf_images_dir, exist_ok=True)

        self._session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(max_retries=2)
        self._session.mount("http://", adapter)
        self._session.mount("https://", adapter)

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        logger.info("Entering node_scrape_pdf")

        if not state.get("candidate_pdf_urls"):
            logger.warning("No candidate PDFs to scrape")
            state["feedback"] = "No candidate PDFs to scrape."
            state["retry_count"] += 1
            return state

        temp_pdf_path: Optional[str] = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temp_pdf:
                temp_pdf_path = temp_pdf.name

            for url in state["candidate_pdf_urls"]:
                logger.info(f"Processing PDF at {url}")

                try:
                    pdf_bytes = self._download_pdf(url)
                    if not pdf_bytes:
                        state["feedback"] = f"Failed to download PDF at {url}"
                        logger.warning(state["feedback"])
                        continue

                    with open(temp_pdf_path, "wb") as f:
                        f.write(pdf_bytes)

                    text = self._extract_text(temp_pdf_path)

                    # IMPORTANT: images now include rendered pages too
                    images = self._extract_images(temp_pdf_path)
                    state["pdf_images"] = images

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

    def _download_pdf(self, url: str) -> Optional[bytes]:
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
            r = self._session.get(url, headers=headers, timeout=20, allow_redirects=True)
            r.raise_for_status()
            ctype = (r.headers.get("Content-Type") or "").lower()
            # Some servers lie; but this is a helpful early signal
            if "pdf" not in ctype and not url.lower().endswith(".pdf"):
                logger.info("Downloaded content-type not pdf: %s", ctype)
            return r.content
        except Exception as e:
            logger.warning("PDF download failed (%s): %s", url, str(e))
            return None

    def _extract_text(self, pdf_path: str) -> str:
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
        """
        Returns a list of image bytes.

        IMPORTANT CHANGE:
        - Extract embedded images (as before)
        - PLUS render full pages to images (captures vector mechanical drawings)
        """
        images: List[bytes] = []
        doc = fitz.open(pdf_path)

        try:
            # (A) embedded images (original approach)
            for page_num, page in enumerate(doc, start=1):
                image_list = page.get_images(full=True)
                for img_index, img in enumerate(image_list, start=1):
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image.get("image")
                    if not image_bytes:
                        continue

                    images.append(image_bytes)

                    # Save extracted image
                    try:
                        im = Image.open(io.BytesIO(image_bytes))
                        filename = f"{self.pdf_images_dir}/embedded_page_{page_num}_img_{img_index}.png"
                        im.save(filename, "PNG")
                        logger.info(f"Saved embedded image to {filename}")
                    except Exception:
                        pass

            # (B) rendered pages (NEW) — this is the big reliability win
            # Limit pages to keep cost reasonable
            MAX_RENDER_PAGES = 6
            zoom = 2.0  # ~144 dpi (72*2). Increase if needed.

            for page_idx in range(min(len(doc), MAX_RENDER_PAGES)):
                page = doc[page_idx]
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat, alpha=False)

                png_bytes = pix.tobytes("png")
                images.append(png_bytes)

                filename = f"{self.pdf_images_dir}/render_page_{page_idx + 1}.png"
                try:
                    with open(filename, "wb") as f:
                        f.write(png_bytes)
                    logger.info(f"Saved rendered page image to {filename}")
                except Exception:
                    pass

        finally:
            doc.close()

        return images

    def _validate_pdf(self, text: str, state: Dict[str, Any]) -> bool:
        prompt = PromptTemplate(
            input_variables=["text", "manufacturer", "part_number"],
            template=(
                "Does the following PDF text contain a datasheet for a component with "
                "manufacturer '{manufacturer}' and part_number '{part_number}'? "
                "Respond with 'Yes' or 'No' and a brief explanation.\n\nText: {text}"
            ),
        )

        response = self.llm.invoke(
            prompt.format(
                text=text[:2000],
                manufacturer=state["manufacturer_name"],
                part_number=state["manufacturer_part_number"],
            )
        ).content.strip()

        logger.info(f"PDF validation response: {response}")
        return response.startswith("Yes")
