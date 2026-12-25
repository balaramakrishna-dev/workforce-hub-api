"""
Project schemas.
Schemas for project CRUD operations.
"""
from datetime import datetime, date
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, model_validator


# ============================================================================
# BASE SCHEMAS (Reusable)
# ============================================================================

class UserBasicInfo(BaseModel):
    """Basic user info for nested responses"""
    id: UUID
    email: Optional[str]
    display_name: str

    model_config = ConfigDict(from_attributes=True)


class ClientBasicInfo(BaseModel):
    """Basic client info for nested responses"""
    id: UUID
    name: str
    location: Optional[str]

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# PROJECT SCHEMAS
# ============================================================================

class ProjectCreate(BaseModel):
    """Schema for creating a new project"""
    name: str = Field(..., min_length=2, max_length=150, description="Project name")
    code: str = Field(..., min_length=2, max_length=50, description="Unique project code (e.g., NWT-ENG-001)")
    description: Optional[str] = Field(None, description="Project description")
    client_id: Optional[UUID] = Field(None, description="Client ID (optional)")
    delivery_manager_id: UUID = Field(..., description="Delivery manager user ID")
    project_manager_id: Optional[UUID] = Field(None, description="Project manager user ID")
    technical_manager_id: Optional[UUID] = Field(None, description="Technical manager user ID")
    status: Optional[str] = Field("active", description="Project status")
    priority: Optional[str] = Field("medium", description="Project priority")
    billing_type: Optional[str] = Field("billable", description="Project billing type")
    start_date: Optional[date] = Field(None, description="Project start date")
    end_date: Optional[date] = Field(None, description="Project end date")

    @model_validator(mode='after')
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError('end_date must be after start_date')
        return self


class ProjectUpdate(BaseModel):
    """Schema for updating a project"""
    name: Optional[str] = Field(None, min_length=2, max_length=150)
    code: Optional[str] = Field(None, min_length=2, max_length=50)
    description: Optional[str] = None
    client_id: Optional[UUID] = None
    delivery_manager_id: Optional[UUID] = None
    project_manager_id: Optional[UUID] = None
    technical_manager_id: Optional[UUID] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    billing_type: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_active: Optional[bool] = None

    @model_validator(mode='after')
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError('end_date must be after start_date')
        return self


class ProjectMemberInfo(BaseModel):
    """Member info within project response"""
    id: UUID
    user_id: UUID
    user_email: Optional[str]
    user_display_name: str
    role: str
    allocation_type: str
    substitute_user_id: Optional[UUID] = None
    substitute_user_name: Optional[str] = None
    assigned_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProjectResponse(BaseModel):
    """Full project details response"""
    id: UUID
    name: str
    code: str
    description: Optional[str]
    client_id: Optional[UUID]
    client: Optional[ClientBasicInfo]
    delivery_manager_id: Optional[UUID]
    delivery_manager: Optional[UserBasicInfo]
    project_manager_id: Optional[UUID]
    project_manager: Optional[UserBasicInfo]
    technical_manager_id: Optional[UUID]
    technical_manager: Optional[UserBasicInfo]
    status: str
    priority: str
    billing_type: str
    start_date: Optional[date]
    end_date: Optional[date]
    is_active: bool
    members: List[ProjectMemberInfo] = []
    created_by: Optional[UUID]
    creator: Optional[UserBasicInfo]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProjectListResponse(BaseModel):
    """Lightweight schema for listing projects"""
    id: UUID
    name: str
    code: str
    client_name: Optional[str]
    delivery_manager_name: Optional[str]
    project_manager_name: Optional[str]
    technical_manager_name: Optional[str]
    status: str
    priority: str
    billing_type: str
    start_date: Optional[date]
    end_date: Optional[date]
    member_count: int = 0
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProjectDropdownResponse(BaseModel):
    """Minimal schema for dropdown/select UI elements"""
    id: UUID
    name: str
    code: str

    model_config = ConfigDict(from_attributes=True)