from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, EmailStr

from app.schemas.user_schema import UserBasicInfo


class PracticeCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=100)
    code: str = Field(..., min_length=2, max_length=50)
    description: Optional[str] = None
    color: str = Field(default="#3B82F6", pattern="^#[0-9a-fA-F]{6}$")
    practice_head_email: EmailStr = Field(..., description="Practice head email (mandatory)")
    practice_users: Optional[List[EmailStr]] = Field(None, description="List of user emails to assign to this practice")


class PracticeUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=3, max_length=100)
    code: Optional[str] = Field(None, min_length=2, max_length=50)
    description: Optional[str] = None
    color: Optional[str] = Field(None, pattern="^#[0-9a-fA-F]{6}$")
    is_active: Optional[bool] = None
    practice_users: Optional[List[EmailStr]] = Field(None, description="List of user emails to assign to this practice")


class PracticeHeadAssign(BaseModel):
    email: EmailStr


class PracticeHeadInfo(BaseModel):
    id: UUID
    email: Optional[str]
    display_name: str
    job_title: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class PracticeResponse(BaseModel):
    id: UUID
    name: str
    code: str
    description: Optional[str]
    color: str
    practice_head_id: Optional[UUID]
    practice_head: Optional[PracticeHeadInfo]
    head_assigned_by: Optional[UUID]
    head_assigner: Optional[UserBasicInfo]
    is_active: bool
    created_by: Optional[UUID]
    creator: Optional[UserBasicInfo]
    updated_by: Optional[UUID]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PracticeListResponse(BaseModel):
    id: UUID
    name: str
    code: str
    description: Optional[str]
    color: str
    practice_head_id: Optional[UUID]
    practice_head: Optional[PracticeHeadInfo]
    head_assigned_by: Optional[UUID]
    head_assigner: Optional[UserBasicInfo]
    is_active: bool
    created_by: Optional[UUID]
    creator: Optional[UserBasicInfo]

    model_config = ConfigDict(from_attributes=True)
