from datetime import datetime, timezone
import uuid
from typing import List, Optional

from sqlalchemy.orm import Session
from passlib.context import CryptContext

from . import models, schemas

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def get_password_hash(password):
    return pwd_context.hash(password)

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_user_by_email(db: Session, email: str):
    return db.query(models.User).filter(models.User.email == email).first()

def get_user_by_username(db: Session, username: str):
    return db.query(models.User).filter(models.User.username == username).first()

def create_user(db: Session, user: schemas.UserCreate):
    hashed_password = get_password_hash(user.password)
    db_user = models.User(
        username=user.username,
        email=user.email,
        password_hash=hashed_password,
        is_active=False,
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def create_initial_admin_user(db: Session):
    admin_username = "lakshay"
    admin_email = "lakshay@example.com"  # Using a placeholder email
    admin_password = "1312"

    db_admin = get_user_by_username(db, username=admin_username)
    if not db_admin:
        hashed_password = get_password_hash(admin_password)
        db_admin = models.User(
            username=admin_username,
            email=admin_email,
            password_hash=hashed_password,
            is_active=True,
            role="admin"
        )
        db.add(db_admin)
        db.commit()
        db.refresh(db_admin)
        print(f"Admin user '{admin_username}' created.")
    else:
        updated = False
        if not verify_password(admin_password, db_admin.password_hash):
            db_admin.password_hash = get_password_hash(admin_password)
            updated = True
        if not db_admin.is_active:
            db_admin.is_active = True
            updated = True
        if db_admin.role != "admin":
            db_admin.role = "admin"
            updated = True
        if db_admin.email != admin_email:
            db_admin.email = admin_email
            updated = True
        if updated:
            db.add(db_admin)
            db.commit()
            db.refresh(db_admin)
            print(f"Admin user '{admin_username}' updated.")
        else:
            print(f"Admin user '{admin_username}' already exists.")


def update_user_last_login(db: Session, user: models.User) -> models.User:
    user.last_login = datetime.now(timezone.utc)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def change_user_password(db: Session, user: models.User, new_password: str) -> models.User:
    user.password_hash = get_password_hash(new_password)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def admin_update_user(
    db: Session,
    user_id: uuid.UUID,
    *,
    email: Optional[str] = None,
    role: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> models.User:
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        return None
    if email is not None:
        user.email = email
    if role is not None:
        if role not in {"user", "admin"}:
            raise ValueError("Invalid role value")
        user.role = role
    if is_active is not None:
        user.is_active = is_active
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def admin_delete_user(db: Session, user_id: uuid.UUID) -> bool:
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        return False
    db.delete(user)
    db.commit()
    return True


def create_conversion_session(
    db: Session,
    *,
    user: models.User,
    original_pdf_filename: str,
    status: str,
    total_pages: Optional[int] = None,
    model_name: Optional[str] = None,
) -> models.ConversionSession:
    session = models.ConversionSession(
        user_id=user.id,
        original_pdf_filename=original_pdf_filename,
        status=status,
        total_pages=total_pages,
        model_name=model_name,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def add_page_output(
    db: Session,
    *,
    session_id: uuid.UUID,
    page_number: int,
    json_output: dict,
) -> models.PageOutput:
    page_output = models.PageOutput(
        session_id=session_id,
        page_number=page_number,
        json_output=json_output,
    )
    db.add(page_output)
    db.commit()
    db.refresh(page_output)
    return page_output


def update_conversion_session_status(db: Session, session_id: uuid.UUID, status: str) -> Optional[models.ConversionSession]:
    session = db.query(models.ConversionSession).filter(models.ConversionSession.id == session_id).first()
    if session:
        session.status = status
        db.commit()
        db.refresh(session)
    return session


def update_conversion_session_pages(db: Session, session_id: uuid.UUID, total_pages: int) -> Optional[models.ConversionSession]:
    session = db.query(models.ConversionSession).filter(models.ConversionSession.id == session_id).first()
    if session:
        session.total_pages = total_pages
        db.commit()
        db.refresh(session)
    return session



def get_user_conversion_sessions(db: Session, user_id: uuid.UUID) -> List[models.ConversionSession]:
    return (
        db.query(models.ConversionSession)
        .filter(models.ConversionSession.user_id == user_id)
        .order_by(models.ConversionSession.created_at.desc())
        .all()
    )


def get_conversion_session(db: Session, session_id: uuid.UUID, user_id: uuid.UUID) -> Optional[models.ConversionSession]:
    return (
        db.query(models.ConversionSession)
        .filter(
            models.ConversionSession.id == session_id,
            models.ConversionSession.user_id == user_id,
        )
        .first()
    )


def delete_conversion_session(db: Session, session: models.ConversionSession) -> None:
    db.delete(session)
    db.commit()
