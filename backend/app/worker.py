
import os
import json
import logging
import time
from celery import Celery
from celery.utils.log import get_task_logger
import redis

# It's crucial to import the modules that the task will need at the top level
# where the Celery worker can see them.
from . import crud, models, schemas
from .database import SessionLocal
from .utils import (
    _extract_pdf_pages,
    _render_pdf_to_base64_images,
    _call_ollama,
    _normalize_text,
)
from .prompts import STRUCTURED_PROMPT

logger = get_task_logger(__name__)
logger.setLevel(logging.INFO)

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")

celery_app = Celery(
    "worker",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND
)
celery_app.conf.update(
    task_track_started=True,
)

# Initialize Redis client for Pub/Sub
redis_client = redis.Redis.from_url(CELERY_BROKER_URL)

def publish_status(session_id: str, status_data: dict):
    """Publishes a status update to the session's Redis channel."""
    channel = f"conversion_status_{session_id}"
    message = json.dumps(status_data)
    redis_client.publish(channel, message)
    logger.info(f"Published to {channel}: {message}")


@celery_app.task(name="process_pdf_conversion")
def process_pdf_conversion(session_id: str, file_path: str, model_name: str):
    """
    Celery task to process a PDF file, convert it to LaTeX, and publish status updates.
    """
    logger.info(f"[{session_id}] Starting PDF conversion for: {file_path}")
    db = SessionLocal()
    try:
        # 1. Get total pages to provide progress feedback
        try:
            pages = _extract_pdf_pages(file_path)
            total_pages = len(pages)
            if total_pages == 0:
                raise ValueError("PDF has no pages or text could not be extracted.")
        except Exception as e:
            logger.exception(f"[{session_id}] Failed to read PDF pages.")
            publish_status(session_id, {"status": "error", "detail": "Failed to read PDF file. It may be corrupt or encrypted."})
            crud.update_conversion_session_status(db, session_id, "failed")
            return

        crud.update_conversion_session_pages(db, session_id, total_pages)
        publish_status(session_id, {"status": "processing", "processed": 0, "total": total_pages, "detail": "Rendering PDF pages..."})

        # 2. Render PDF to images
        base64_pages = _render_pdf_to_base64_images(file_path)
        text_lookup = {entry["page_number"]: entry["text"] for entry in pages}

        if not base64_pages:
            raise ValueError("No pages were rendered from the PDF.")

        # 3. Process each page
        start_time = time.time()
        for i, page_data in enumerate(base64_pages):
            page_number = page_data["page_number"]
            image_base64 = page_data["image_base64"]
            raw_text = text_lookup.get(page_number, "")

            page_start_time = time.time()
            publish_status(session_id, {
                "status": "processing",
                "processed": i,
                "total": total_pages,
                "detail": f"Converting page {page_number}..."
            })

            if not image_base64:
                logger.warning(f"[{session_id}] Skipping page {page_number} due to empty image data.")
                continue

            # Call Ollama for conversion
            structured_output = _call_ollama(
                STRUCTURED_PROMPT,
                model_name,
                images=[image_base64],
            )
            structured_output = {
                key: value for key, value in structured_output.items() if value not in (None, "")
            }

            # Normalize and structure the output
            page_title = _normalize_text(structured_output.get("page_title", ""))
            sub_heading = _normalize_text(structured_output.get("sub_heading", ""))
            page_body = _normalize_text(structured_output.get("page_text", ""))
            equations_raw = structured_output.get("equations", {})
            normalized_equations = {}
            if isinstance(equations_raw, dict):
                for key, value in equations_raw.items():
                    if not isinstance(value, dict):
                        continue
                    latex = _normalize_text(value.get("latex", ""))
                    text = _normalize_text(value.get("text", ""))
                    if not latex and not text:
                        continue
                    normalized_equations[str(key)] = {"latex": latex, "text": text}

            page_payload = {
                "page_number": page_number,
                "page_title": page_title,
                "sub_heading": sub_heading,
                "page_text": page_body,
                "equations": normalized_equations,
                "source_text": raw_text,
            }

            # Add page output to the database
            crud.add_page_output(db, session_id=session_id, page_number=page_number, json_output=page_payload)

            # Publish progress
            pages_processed = i + 1
            elapsed_time = time.time() - start_time
            avg_time_per_page = elapsed_time / pages_processed
            estimated_remaining = (total_pages - pages_processed) * avg_time_per_page

            publish_status(session_id, {
                "status": "processing",
                "processed": pages_processed,
                "total": total_pages,
                "detail": f"Page {page_number} converted.",
                "elapsed": round(elapsed_time),
                "eta": round(estimated_remaining),
            })
            logger.info(f"[{session_id}] Finished page {page_number}. Avg time: {avg_time_per_page:.2f}s")

        # 4. Finalize conversion
        crud.update_conversion_session_status(db, session_id, "completed")
        publish_status(session_id, {"status": "completed", "detail": "Conversion successful."})
        logger.info(f"[{session_id}] PDF conversion completed successfully.")

    except Exception as e:
        logger.exception(f"[{session_id}] An error occurred during PDF conversion task.")
        crud.update_conversion_session_status(db, session_id, "failed")
        publish_status(session_id, {"status": "error", "detail": str(e)})

    finally:
        db.close()
        # Clean up the uploaded file
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
                logger.info(f"[{session_id}] Cleaned up temporary file: {file_path}")
            except OSError as e:
                logger.error(f"[{session_id}] Error removing file {file_path}: {e}")

