import uuid

from sqlalchemy import (
    Column,
    Boolean,
    Integer,
    String,
    DateTime,
    ForeignKey,
    JSON,
)
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import relationship

from .database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="user") # Using String for now, will use Enum later
    is_active = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_login = Column(DateTime(timezone=True), nullable=True)

    conversion_sessions = relationship(
        "ConversionSession",
        back_populates="user",
        cascade="all, delete-orphan",
    )


class ConversionSession(Base):
    __tablename__ = "conversion_sessions"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    original_pdf_filename = Column(String, nullable=False)
    status = Column(String, nullable=False, default="completed")
    total_pages = Column(Integer, nullable=True)
    model_name = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="conversion_sessions")
    page_outputs = relationship(
        "PageOutput",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="PageOutput.page_number",
    )


class PageOutput(Base):
    __tablename__ = "page_outputs"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(PG_UUID(as_uuid=True), ForeignKey("conversion_sessions.id"), nullable=False)
    page_number = Column(Integer, nullable=False)
    json_output = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    session = relationship("ConversionSession", back_populates="page_outputs")
