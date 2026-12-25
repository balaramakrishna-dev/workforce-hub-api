"""
Application Role schemas.
Schemas for managing roles within applications.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


# ============================================================================
# APPLICATION ROLE SCHEMAS
# ============================================================================

class ApplicationRoleCreate(BaseModel):
    """Schema for creating a new application role"""
    role_name: str = Field(..., min_length=2, max_length=100, description="Role display name")
    role_code: str = Field(..., min_length=2, max_length=50, description="Unique role code (e.g., ADMIN)")
    description: Optional[str] = Field(None, description="Role description")
    is_default: bool = Field(False, description="Whether this is the default role for new users")


class ApplicationRoleUpdate(BaseModel):
    """Schema for updating an application role"""
    role_name: Optional[str] = Field(None, min_length=2, max_length=100)
    role_code: Optional[str] = Field(None, min_length=2, max_length=50)
    description: Optional[str] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None


class ApplicationRoleResponse(BaseModel):
    """Full application role details"""
    id: UUID
    application_id: UUID
    role_name: str
    role_code: str
    description: Optional[str]
    is_default: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ApplicationRoleListResponse(BaseModel):
    """Lightweight schema for listing application roles"""
    id: UUID
    role_name: str
    role_code: str
    is_default: bool
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ApplicationRoleDropdownResponse(BaseModel):
    """Minimal schema for dropdown/select UI elements"""
    id: UUID
    role_name: str
    role_code: str

    model_config = ConfigDict(from_attributes=True)


class ApplicationRoleFailedItem(BaseModel):
    """Schema for failed role creation in batch"""
    role_name: str
    role_code: str
    reason: str


class ApplicationRoleBatchCreateResponse(BaseModel):
    """Response schema for batch role creation"""
    success: bool
    created_count: int
    failed_count: int
    created_roles: List[ApplicationRoleResponse]
    failed_roles: Optional[List[ApplicationRoleFailedItem]] = None
