from pydantic import BaseModel, EmailStr
from typing import Optional, List, Dict, Any
import datetime
import uuid

class UserBase(BaseModel):
    username: str
    email: EmailStr

class UserCreate(UserBase):
    password: str

class UserInDBBase(UserBase):
    id: Optional[uuid.UUID] = None
    is_active: bool = False
    role: str = "user"
    created_at: Optional[datetime.datetime] = None
    last_login: Optional[datetime.datetime] = None

    class Config:
        from_attributes = True

class User(UserInDBBase):
    pass

class UserLogin(BaseModel):
    username: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None
    role: Optional[str] = None # Add role to TokenData

class UserUpdateActiveStatus(BaseModel):
    is_active: bool


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class Message(BaseModel):
    message: str


class ConversionCreatedResponse(Message):
    session_id: uuid.UUID
    model_name: Optional[str] = None
    ws_url: Optional[str] = None


class UserAdminUpdate(BaseModel):
    email: Optional[EmailStr] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None


class PageOutput(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    page_number: int
    json_output: Dict[str, Any]
    created_at: datetime.datetime

    class Config:
        from_attributes = True


class ConversionSessionBase(BaseModel):
    id: uuid.UUID
    original_pdf_filename: str
    status: str
    total_pages: Optional[int] = None
    model_name: Optional[str] = None
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None

    class Config:
        from_attributes = True


class ConversionSession(ConversionSessionBase):
    pass


class ConversionSessionDetail(ConversionSessionBase):
    page_outputs: List[PageOutput]
