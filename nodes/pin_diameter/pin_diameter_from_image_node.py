"""Data extraction node for pin diameter."""

import logging
import re
import base64
from typing import Dict, Any, Tuple
from langchain_openai import ChatOpenAI

logger = logging.getLogger(__name__)


class PinDiameterFromImageNode:
    """Extracts pin diameter from PDF text and images."""

    # generic mm number
    MM_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*mm", re.I)

    # more contextual patterns
    PIN_CTX_RE = re.compile(
        r"(?:pin|lead|terminal).{0,40}?(?:ø|⌀|dia\.?|diameter).{0,10}?(\d+(?:[.,]\d+)?)\s*mm",
        re.I,
    )
    HOLE_CTX_RE = re.compile(
        r"(?:hole|drill|pcb\s*hole|mounting\s*hole).{0,50}?(?:ø|⌀|dia\.?|diameter).{0,10}?(\d+(?:[.,]\d+)?)\s*mm",
        re.I,
    )

    def __init__(self, llm_json: ChatOpenAI, llm_vision: ChatOpenAI):
        self.llm_json = llm_json
        self.llm_vision = llm_vision

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        logger.info("Entering node_extract_data")

        if not state.get("pdf_text") or not state.get("final_pdf_url"):
            logger.warning("No valid PDF text or URL to extract data from")
            state["feedback"] = "No valid PDF text or URL for data extraction."
            state["retry_count"] += 1
            return state

        snippet = state["pdf_text"][:500].encode("utf-8", errors="replace").decode("utf-8")
        logger.info(f"PDF text snippet (first 500 chars): {snippet}")

        # 1) Try images first (now includes rendered pages thanks to ScrapePdfNode change)
        if state.get("pdf_images"):
            pin_diameter, hole_diameter = self._extract_from_images(state)
            if pin_diameter or hole_diameter:
                if pin_diameter:
                    state["pin_diameter"] = pin_diameter
                if hole_diameter:
                    state["hole_diameter"] = hole_diameter
                state["feedback"] = "Found in image"
                return state

        # 2) Fallback to text extraction
        pin_diameter, hole_diameter = self._extract_from_text(state)
        if pin_diameter:
            state["pin_diameter"] = pin_diameter
        if hole_diameter:
            state["hole_diameter"] = hole_diameter

        if pin_diameter or hole_diameter:
            state["feedback"] = "Found in text"
        else:
            state["feedback"] = "Could not find pin or hole diameter"

        return state

    @staticmethod
    def _norm_mm(num_str: str) -> str:
        # convert "0,64" -> "0.64"
        return num_str.replace(",", ".").strip()

    def _extract_from_images(self, state: Dict[str, Any]) -> Tuple[str, str]:
        logger.info(f"Starting image analysis for {len(state['pdf_images'])} images")

        img_prompt = (
            "You are looking at one page image from a datasheet for a THT component.\n"
            "I need TWO values:\n"
            "1) Pin diameter (diameter of the metal pin/lead)\n"
            "2) Recommended PCB hole/drill diameter\n\n"
            "Return EXACTLY this format (two lines):\n"
            "Pin diameter: <value> mm\n"
            "Hole diameter: <value> mm\n\n"
            "If a value cannot be found, write null for that value.\n"
            "Example:\n"
            "Pin diameter: 0.5 mm\n"
            "Hole diameter: 1.0 mm"
        )

        for idx, image in enumerate(state["pdf_images"], start=1):
            try:
                img_b64 = base64.b64encode(image).decode("utf-8")
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": img_prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}},
                        ],
                    }
                ]

                response = self.llm_vision.invoke(messages)
                raw = (response.content or "").strip()
                logger.info(f"Image {idx} raw response: {raw}")

                pin_diameter = ""
                hole_diameter = ""

                for line in raw.splitlines():
                    low = line.lower()
                    if "pin diameter" in low and "null" not in low:
                        m = self.MM_RE.search(line)
                        if m:
                            pin_diameter = f"{self._norm_mm(m.group(1))} mm"
                    if "hole diameter" in low and "null" not in low:
                        m = self.MM_RE.search(line)
                        if m:
                            hole_diameter = f"{self._norm_mm(m.group(1))} mm"

                if pin_diameter or hole_diameter:
                    return pin_diameter, hole_diameter

            except Exception as e:
                logger.error(f"Image {idx} processing failed: {e}")

        return "", ""

    def _extract_from_text(self, state: Dict[str, Any]) -> Tuple[str, str]:
        text = state.get("pdf_text") or ""
        if not text:
            return "", ""

        # (A) Strong regex first (cheap + reliable if text contains it)
        pin = ""
        hole = ""

        m = self.PIN_CTX_RE.search(text)
        if m:
            pin = f"{self._norm_mm(m.group(1))} mm"

        m = self.HOLE_CTX_RE.search(text)
        if m:
            hole = f"{self._norm_mm(m.group(1))} mm"

        # If we got something, return early
        if pin or hole:
            logger.info(f"Regex extracted pin/hole from text: pin={pin}, hole={hole}")
            return pin, hole

        # (B) LLM text-only extraction (use llm_json)
        txt_prompt = (
            f"From this datasheet TEXT for a THT component manufactured by "
            f"'{state['manufacturer_name']}', part number '{state['manufacturer_part_number']}', "
            f"find TWO values:\n"
            f"1) Pin diameter (diameter of the metal pin/lead)\n"
            f"2) Recommended PCB hole/drill diameter\n\n"
            f"Answer in this exact format:\n"
            f"Pin diameter: <value> mm\n"
            f"Hole diameter: <value> mm\n\n"
            f"If you cannot find either value, write 'null' for that value.\n\n"
            f"Datasheet text:\n{text[:12000]}"
        )

        try:
            raw = (self.llm_json.invoke([{"role": "user", "content": txt_prompt}]).content or "").strip()
            logger.info(f"Text-based raw response: {raw}")

            for line in raw.splitlines():
                low = line.lower()
                if "pin diameter" in low and "null" not in low:
                    m = self.MM_RE.search(line)
                    if m:
                        pin = f"{self._norm_mm(m.group(1))} mm"
                if "hole diameter" in low and "null" not in low:
                    m = self.MM_RE.search(line)
                    if m:
                        hole = f"{self._norm_mm(m.group(1))} mm"

            if pin or hole:
                return pin, hole

        except Exception as e:
            logger.error(f"Text extraction failed: {e}")

        # (C) Final weak sweep: first mm number (better than nothing)
        m = self.MM_RE.search(text)
        if m and not pin:
            pin = f"{self._norm_mm(m.group(1))} mm"
            logger.info(f"Weak fallback extracted pin_diameter: {pin}")

        return pin, hole
