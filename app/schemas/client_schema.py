from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class ClientCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    location: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None


class ClientUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=150)
    location: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class UserBasicInfo(BaseModel):
    id: UUID
    display_name: str

    model_config = ConfigDict(from_attributes=True)


class ClientResponse(BaseModel):
    id: UUID
    name: str
    location: Optional[str]
    description: Optional[str]
    is_active: bool
    created_by: Optional[UUID]
    creator: Optional[UserBasicInfo]
    updated_by: Optional[UUID]
    updater: Optional[UserBasicInfo]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ClientListResponse(BaseModel):
    id: UUID
    name: str
    location: Optional[str]
    is_active: bool
    created_by_name: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ClientDropdownResponse(BaseModel):
    id: UUID
    name: str
    location: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class ClientPaginatedResponse(BaseModel):
    clients: list[ClientListResponse]
    page: int
    page_size: int
    total_count: int
    total_pages: int
    has_next: bool
    has_previous: bool