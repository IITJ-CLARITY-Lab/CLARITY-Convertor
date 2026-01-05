import os
import uuid
import textwrap
import json
import base64
import io
import logging
from typing import List, Dict, Any, Optional
import asyncio

import requests
from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Form, Request, WebSocket, WebSocketDisconnect
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from datetime import timedelta
from fastapi.middleware.cors import CORSMiddleware
from PyPDF2 import PdfReader

from sqlalchemy import text
from pdf2image import convert_from_path
from pdf2image.exceptions import PDFInfoNotInstalledError, PDFPageCountError
from urllib.parse import urljoin

from .database import get_db, engine, SessionLocal
from . import crud, schemas, auth, models
from .worker import process_pdf_conversion
from .websockets import manager, websocket_listener
from .prompts import STRUCTURED_PROMPT
from .utils import _extract_pdf_pages, _render_pdf_to_base64_images, _call_ollama, _normalize_text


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
                chunk = await file.read(1024 * 1024) # Read in 1MB chunks
                if not chunk:
                    break
                buffer.write(chunk)
    except Exception as e:
        logger.exception("Failed to save uploaded file.")
        raise HTTPException(status_code=500, detail=f"Failed to save file: {e}")
    finally:
        await file.close()

    # Create a session record in the database
    session = crud.create_conversion_session(
        db,
        user=current_user,
        original_pdf_filename=file.filename,
        status="queued",
        model_name=model_name,
    )
    
    # Start the background task
    process_pdf_conversion.delay(str(session.id), file_path, model_name)
    logger.info(f"Queued conversion task {session.id} for file {file_path}")

    websocket_base_override = os.getenv("WS_BASE_URL")
    if websocket_base_override:
        ws_base = websocket_base_override.rstrip("/") + "/"
    else:
        base_url = request.base_url
        ws_scheme = "wss" if base_url.scheme == "https" else "ws"
        ws_base = str(base_url.replace(scheme=ws_scheme))
    ws_url = urljoin(ws_base, f"ws/status/{session.id}")

    return {
        "message": "File upload successful, conversion has started.",
        "session_id": session.id,
        "model_name": model_name,
        "ws_url": ws_url,
    }

@app.websocket("/ws/status/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await manager.connect(websocket)
    listener_task = None
    try:
        listener_task = asyncio.create_task(websocket_listener(websocket, session_id))
        while True:
            # This loop is to keep the connection alive and check for client disconnects
            await websocket.receive_text()
    except WebSocketDisconnect:
        logger.info(f"Client disconnected from session {session_id}")
    except Exception as e:
        logger.error(f"An error occurred in the websocket endpoint for session {session_id}: {e}")
    finally:
        if listener_task:
            listener_task.cancel()
            try:
                await listener_task
            except asyncio.CancelledError:
                logger.info(f"WebSocket listener task for session {session_id} cancelled.")
        manager.disconnect(websocket)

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
