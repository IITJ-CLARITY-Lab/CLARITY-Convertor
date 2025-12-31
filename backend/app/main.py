import os
import uuid
import textwrap
import json
import base64
import io
import logging
from typing import List, Dict, Any, Optional

import requests
from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Form, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from datetime import timedelta
from fastapi.middleware.cors import CORSMiddleware
from PyPDF2 import PdfReader

from sqlalchemy import text
from pdf2image import convert_from_path
from pdf2image.exceptions import PDFInfoNotInstalledError, PDFPageCountError

from .database import get_db, engine, SessionLocal
from . import crud, schemas, auth, models

OLLAMA_API_URL = os.getenv("OLLAMA_API_URL", os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"))

logger = logging.getLogger(__name__)


def _parse_timeout(raw_value: Optional[str], default_value: float) -> Optional[float]:
    try:
        parsed = float(raw_value) if raw_value is not None else default_value
    except (TypeError, ValueError):
        logger.warning("Invalid OLLAMA_TIMEOUT_SECONDS value '%s', defaulting to %.0f seconds.", raw_value, default_value)
        return default_value
    if parsed <= 0:
        logger.info("OLLAMA_TIMEOUT_SECONDS ≤ 0 detected; disabling Ollama request timeout.")
        return None
    return parsed


OLLAMA_TIMEOUT_SECONDS = _parse_timeout(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"), 120.0)

app = FastAPI()

# Configure CORS
origins = [
    "http://localhost:3000",  # Allow requests from your frontend
    "http://localhost",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def on_startup():
    models.Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE conversion_sessions ADD COLUMN IF NOT EXISTS model_name VARCHAR(255);"))
    db = SessionLocal()
    try:
        crud.create_initial_admin_user(db)
    finally:
        db.close()

@app.get("/")
async def root(db: Session = Depends(get_db)):
    return {"message": "CLARITY Convertor Backend is running!"}

@app.post("/register", response_model=schemas.User)
def register_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    db_user = crud.get_user_by_email(db, email=user.email)
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    db_user = crud.get_user_by_username(db, username=user.username)
    if db_user:
        raise HTTPException(status_code=400, detail="Username already taken")
    new_user = crud.create_user(db=db, user=user)
    return new_user

@app.post("/token", response_model=schemas.Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = crud.get_user_by_username(db, username=form_data.username)
    if not user or not crud.verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is pending activation"
        )
    crud.update_user_last_login(db, user)
    access_token_expires = timedelta(minutes=auth.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = auth.create_access_token(
        data={"sub": user.username, "role": user.role}, expires_delta=access_token_expires # Include role
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/users/me/", response_model=schemas.User)
async def read_users_me(current_user: schemas.User = Depends(auth.get_current_user)):
    return current_user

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


def _convert_pdf_to_latex(file_path: str, model_name: str) -> List[Dict[str, Any]]:
    pages = _extract_pdf_pages(file_path)
    results: List[Dict[str, Any]] = []
    base64_pages = _render_pdf_to_base64_images(file_path)
    text_lookup = {entry["page_number"]: entry["text"] for entry in pages}

    if not base64_pages:
        raise HTTPException(status_code=500, detail="No pages were rendered from the PDF.")

    for page_data in base64_pages:
        page_number = page_data["page_number"]
        image_base64 = page_data["image_base64"]
        raw_text = text_lookup.get(page_number, "")

        if not image_base64:
            logger.warning("Skipping page %s due to empty image data.", page_number)
            continue

        structured_output = _call_ollama(
            STRUCTURED_PROMPT,
            model_name,
            images=[image_base64],
        )
        structured_output = {
            key: value for key, value in structured_output.items() if value not in (None, "")
        }

        page_title = _normalize_text(structured_output.get("page_title", ""))
        sub_heading = _normalize_text(structured_output.get("sub_heading", ""))
        page_body = _normalize_text(structured_output.get("page_text", ""))
        equations_raw = structured_output.get("equations", {})
        normalized_equations: Dict[str, Dict[str, str]] = {}
        if isinstance(equations_raw, dict):
            for key, value in equations_raw.items():
                if not isinstance(value, dict):
                    continue
                latex = _normalize_text(value.get("latex", ""))
                text = _normalize_text(value.get("text", ""))
                if not latex and not text:
                    continue
                normalized_equations[str(key)] = {"latex": latex, "text": text}

        results.append(
            {
                "page_number": page_number,
                "page_title": page_title,
                "sub_heading": sub_heading,
                "page_text": page_body,
                "equations": normalized_equations,
                "source_text": raw_text,
            }
        )
    return results

@app.post("/upload-pdf/", response_model=schemas.ConversionCreatedResponse)
async def upload_pdf(
    request: Request,
    file: UploadFile = File(...),
    model_name: str = Form(...),
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed.")

    temp_dir = os.path.abspath("./uploads")
    os.makedirs(temp_dir, exist_ok=True)

    unique_filename = f"{uuid.uuid4()}_{file.filename}"
    file_path = os.path.join(temp_dir, unique_filename)
    try:
        with open(file_path, "wb") as buffer:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                buffer.write(chunk)
    finally:
        await file.close()

    # TODO: Integrate virus scanning and Celery task queuing here
    try:
        page_payloads = _convert_pdf_to_latex(file_path, model_name)
        status_label = "completed"
    except Exception as exc:  # pragma: no cover - safeguard future processing changes
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=500, detail="Failed to process PDF file.") from exc

    session = crud.create_conversion_session(
        db,
        user=current_user,
        original_pdf_filename=file.filename,
        status=status_label,
        total_pages=len(page_payloads),
        model_name=model_name,
    )

    for payload in page_payloads:
        crud.add_page_output(
            db,
            session=session,
            page_number=payload["page_number"],
            json_output=payload,
        )

    return {
        "message": f"File '{file.filename}' converted successfully.",
        "session_id": session.id,
        "model_name": model_name,
    }


@app.get("/ollama/models", response_model=List[str])
async def list_ollama_models(
    current_user: models.User = Depends(auth.get_current_user),
):
    base_url = OLLAMA_API_URL.rstrip("/")
    tags_url = f"{base_url}/api/tags"

    try:
        response = requests.get(tags_url, timeout=5)
        response.raise_for_status()
    except requests.exceptions.ConnectionError as exc:
        detail = "Could not connect to Ollama API. Ensure OLLAMA_API_URL is reachable."
        raise HTTPException(status_code=503, detail=detail) from exc
    except requests.exceptions.Timeout as exc:
        raise HTTPException(status_code=503, detail="Ollama API request timed out.") from exc
    except requests.exceptions.HTTPError as exc:
        detail = exc.response.text or exc.response.reason
        raise HTTPException(status_code=503, detail=detail) from exc
    except requests.exceptions.RequestException as exc:
        raise HTTPException(status_code=503, detail="Unexpected error contacting Ollama API.") from exc

    payload = response.json()
    models_payload = payload.get("models") if isinstance(payload, dict) else []

    names = []
    if isinstance(models_payload, list):
        for item in models_payload:
            if isinstance(item, dict):
                name = item.get("name") or item.get("model")
                if name:
                    names.append(name)
            elif isinstance(item, str):
                names.append(item)

    unique_names = sorted({name for name in names if name})
    return unique_names


@app.put("/users/change-password", response_model=schemas.Message)
async def change_password(
    payload: schemas.ChangePasswordRequest,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    if not crud.verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    crud.change_user_password(db, current_user, payload.new_password)
    return {"message": "Password updated successfully."}


@app.get("/conversions", response_model=List[schemas.ConversionSession])
async def list_conversions(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    sessions = crud.get_user_conversion_sessions(db, current_user.id)
    return [
        schemas.ConversionSession(
            id=session.id,
            original_pdf_filename=session.original_pdf_filename,
            status=session.status,
            total_pages=session.total_pages,
            model_name=session.model_name,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )
        for session in sessions
    ]


@app.get("/conversions/{session_id}", response_model=schemas.ConversionSessionDetail)
async def get_conversion_detail(
    session_id: uuid.UUID,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    session = crud.get_conversion_session(db, session_id, current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Conversion session not found")
    page_outputs = [
        schemas.PageOutput(
            id=output.id,
            session_id=output.session_id,
            page_number=output.page_number,
            json_output=output.json_output,
            created_at=output.created_at,
        )
        for output in session.page_outputs
    ]
    return schemas.ConversionSessionDetail(
        id=session.id,
        original_pdf_filename=session.original_pdf_filename,
        status=session.status,
        total_pages=session.total_pages,
        model_name=session.model_name,
        created_at=session.created_at,
        updated_at=session.updated_at,
        page_outputs=page_outputs,
    )


@app.delete("/conversions/{session_id}", response_model=schemas.Message)
async def delete_conversion(
    session_id: uuid.UUID,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    session = crud.get_conversion_session(db, session_id, current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Conversion session not found")
    crud.delete_conversion_session(db, session)
    return {"message": "Conversion deleted."}

# Admin Endpoints
@app.get("/admin/users", response_model=List[schemas.User])
async def get_all_users(current_user: schemas.User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to access admin resources")
    users = (
        db.query(models.User)
        .order_by(models.User.created_at.asc(), models.User.username.asc())
        .all()
    )
    return users

@app.put("/admin/users/{user_id}/activate", response_model=schemas.User)
async def toggle_user_active_status(
    user_id: str,
    is_active: schemas.UserUpdateActiveStatus,
    current_user: schemas.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to access admin resources")

    try:
        target_id = uuid.UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid user id") from exc

    db_user = crud.admin_update_user(
        db,
        target_id,
        is_active=is_active.is_active,
    )
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user


@app.put("/admin/users/{user_id}", response_model=schemas.User)
async def admin_update_user(
    user_id: str,
    updates: schemas.UserAdminUpdate,
    current_user: schemas.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to access admin resources")

    try:
        target_id = uuid.UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid user id") from exc

    if target_id == current_user.id:
        disallowed_fields = []
        if updates.role is not None and updates.role != current_user.role:
            disallowed_fields.append("role")
        if updates.is_active is not None and updates.is_active != current_user.is_active:
            disallowed_fields.append("is_active")
        if disallowed_fields:
            raise HTTPException(
                status_code=400,
                detail="You cannot modify your own {}.".format(
                    " and ".join(disallowed_fields)
                ),
            )

    try:
        db_user = crud.admin_update_user(
            db,
            target_id,
            email=updates.email,
            role=updates.role,
            is_active=updates.is_active,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user


@app.delete("/admin/users/{user_id}", response_model=schemas.Message)
async def admin_delete_user(
    user_id: str,
    current_user: schemas.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to access admin resources")

    try:
        target_id = uuid.UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid user id") from exc

    if target_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account.")

    deleted = crud.admin_delete_user(db, target_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deleted."}
STRUCTURED_PROMPT = textwrap.dedent(
    """
    You are an expert slide analyzer and a meticulous LaTeX formatter. Your task is to analyze the provided image of a presentation slide and extract its content into a strictly defined JSON structure.

    **CRITICAL INSTRUCTIONS FOR JSON STRUCTURE AND LATEX GENERATION:**
    1.  **JSON Output Only:** The entire output MUST be a single, valid JSON object. Do not include any explanations, comments, or surrounding text.
    2.  **Strict Top-Level Keys:** The JSON object MUST contain ONLY the following top-level keys:
        *   "page_title": (string) The main title of the slide in LaTeX.
        *   "sub_heading": (string, optional) Any sub-headings on the slide in LaTeX. If none, omit this key.
        *   "page_text": (string, optional) All general body text, including bullet points and numbered lists, formatted in LaTeX. If none, omit this key.
        *   "equations": (object, optional) An object containing all mathematical equations, strictly using mathematical terminology (be it code, pseudocode or actual equations). If none, omit this key.
    3.  **"equations" Object Structure:** If the "equations" key is present, its value MUST be an object where keys are sequential numbers (e.g., "1", "2", "3") corresponding to distinct equations, pseudo-code blocks, or algorithms on the slide. Each numbered key's value MUST be an object with two keys:
        *   "latex": The complete, syntactically correct LaTeX representation of the equation/pseudo-code, including all necessary environments (e.g., \\begin{equation}).
        *   "text": The exact plain text representation of the equation/pseudo-code, with NO LaTeX commands or special characters.
    4.  **LaTeX Formatting Rules:**
        *   No \\begin{code} or similar environments.
        *   Bullet Points: If present, format them within "page_text" using \\begin{itemize} and \\item. Each bullet point should be treated as a separate paragraph.
        *   Numbered Lists: If present, format them within "page_text" using \\begin{enumerate} and \\item, ensuring the numbering is 1, 2, 3, etc.
        *   Ensure all backslashes are present and correct.
        *   Extract Exact Text: Accurately extract the exact text content as it appears on the slide for all LaTeX values.
    5.  **Omit Empty Keys:** If a top-level key (e.g., "sub_heading", "page_text", "equations") has no content, it MUST be omitted from the JSON output.

    Example Output Structure:
    {
      "page_title": "\\section*{Slide Title}",
      "page_text": "\\begin{itemize}\\item First item.\\item Second item.\\end{itemize}\\par This is some body text.\\par\\begin{enumerate}\\item First numbered item.\\item Second numbered item.\\end{enumerate}",
      "equations": {
        "1": {
          "latex": "\\begin{equation} y = mx + c \\end{equation}",
          "text": "y = mx + c"
        }
      }
    }
    """
).strip()
