import os
import base64
import io
import logging
from typing import List, Dict, Any, Optional

import requests
from fastapi import HTTPException
from PyPDF2 import PdfReader
from pdf2image import convert_from_path
from pdf2image.exceptions import PDFInfoNotInstalledError, PDFPageCountError
import json

from .prompts import STRUCTURED_PROMPT

OLLAMA_API_URL = os.getenv("OLLAMA_API_URL", os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"))
OLLAMA_TIMEOUT_SECONDS = 120.0

logger = logging.getLogger(__name__)

def _extract_pdf_pages(file_path: str) -> List[Dict[str, Any]]:
    reader = PdfReader(file_path)
    pages = []
    for index, page in enumerate(reader.pages, start=1):
        text_content = page.extract_text() or ""
        pages.append(
            {
                "page_number": index,
                "text": text_content.strip(),
            }
        )
    return pages


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value)


def _render_pdf_to_base64_images(file_path: str) -> List[Dict[str, Any]]:
    try:
        images = convert_from_path(file_path, fmt="png")
    except PDFInfoNotInstalledError as exc:
        logger.error("Poppler utilities are missing: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="Poppler utilities (pdfinfo/pdftoppm) are required for PDF conversion. Please install poppler-utils.",
        ) from exc
    except PDFPageCountError as exc:
        logger.error("Unable to determine PDF page count: %s", exc)
        raise HTTPException(
            status_code=400,
            detail="Unable to read PDF pages. The file may be encrypted or corrupted.",
        ) from exc
    except Exception as exc:
        logger.exception("Failed to convert PDF to images.")
        raise HTTPException(status_code=500, detail="Failed to render PDF pages for conversion.") from exc

    base64_pages: List[Dict[str, Any]] = []
    for index, image in enumerate(images, start=1):
        with io.BytesIO() as output:
            image.save(output, format="PNG")
            encoded = base64.b64encode(output.getvalue()).decode("utf-8")
        base64_pages.append(
            {
                "page_number": index,
                "image_base64": encoded,
            }
        )
    return base64_pages


def _call_ollama(prompt: str, model_name: str, *, images: Optional[List[str]] = None) -> Dict[str, Any]:
    if not model_name:
        raise HTTPException(status_code=400, detail="Model name is required for conversion.")

    base_url = OLLAMA_API_URL.rstrip("/")
    url = f"{base_url}/api/generate"
    payload = {
        "model": model_name,
        "prompt": prompt,
        "stream": False,
        "format": "json",
    }
    if images:
        payload["images"] = images
    try:
        response = requests.post(url, json=payload, timeout=OLLAMA_TIMEOUT_SECONDS)
        response.raise_for_status()
    except requests.exceptions.ReadTimeout as exc:
        timeout_display = "no limit" if OLLAMA_TIMEOUT_SECONDS is None else f"{OLLAMA_TIMEOUT_SECONDS:g} seconds"
        logger.error("Ollama request timed out after %s.", timeout_display)
        raise HTTPException(
            status_code=504,
            detail=(
                "Ollama timed out while generating LaTeX. "
                "Consider increasing OLLAMA_TIMEOUT_SECONDS or reducing the PDF size."
            ),
        ) from exc
    except requests.exceptions.RequestException as exc:
        status_code = exc.response.status_code if getattr(exc, "response", None) is not None else None
        body_preview = ""
        if getattr(exc, "response", None) is not None:
            body_preview = exc.response.text[:500]
        logger.error(
            "Failed to call Ollama for LaTeX generation (status=%s): %s",
            status_code,
            body_preview,
        )
        detail = "Failed to generate LaTeX output from Ollama."
        if status_code and 500 <= status_code < 600:
            detail = "Ollama encountered an internal error while generating LaTeX."
        raise HTTPException(
            status_code=503,
            detail=detail,
        ) from exc

    try:
        data = response.json()
    except ValueError as exc:
        logger.error("Ollama returned invalid JSON: %s", response.text[:500])
        raise HTTPException(
            status_code=502,
            detail="Received invalid response from Ollama.",
        ) from exc

    raw_response = data.get("response")
    if raw_response is None:
        logger.error("Ollama response did not include 'response' field: %s", data)
        raise HTTPException(
            status_code=502,
            detail="Ollama returned an empty response while generating structured output.",
        )

    if isinstance(raw_response, dict):
        structured = raw_response
    elif isinstance(raw_response, str):
        try:
            structured = json.loads(raw_response)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=502,
                detail="Ollama response was not valid JSON.",
            ) from exc
    else:
        raise HTTPException(
            status_code=502,
            detail="Ollama returned data in an unexpected format.",
        )

    if not isinstance(structured, dict):
        raise HTTPException(
            status_code=502,
            detail="Ollama JSON output must be an object.",
        )

    return structured
