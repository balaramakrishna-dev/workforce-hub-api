"""
User Application Role schemas.
Schemas for managing user assignments to application roles.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


# ============================================================================
# USER APPLICATION ROLE SCHEMAS
# ============================================================================

class UserApplicationRoleAssign(BaseModel):
    """Schema for assigning a user to an application role"""
    user_id: UUID = Field(..., description="User ID to assign")
    application_role_id: UUID = Field(..., description="Application role ID to assign")


class UserApplicationRoleResponse(BaseModel):
    """Full user application role assignment details"""
    id: UUID
    user_id: UUID
    application_id: UUID
    application_role_id: UUID
    assigned_by: Optional[UUID]
    assigned_at: datetime
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserApplicationRoleListResponse(BaseModel):
    """Lightweight schema for listing user application role assignments"""
    id: UUID
    user_id: UUID
    user_email: Optional[str]
    user_display_name: Optional[str]
    application_id: UUID
    application_name: Optional[str]
    role_name: str
    role_code: str
    assigned_at: datetime
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class UserApplicationRoleWithDetails(BaseModel):
    """User application role with nested user and role details"""
    id: UUID
    user_id: UUID
    user_email: str
    user_display_name: str
    application_id: UUID
    application_name: str
    role_id: UUID
    role_name: str
    role_code: str
    assigned_by_name: Optional[str]
    assigned_at: datetime
    is_active: bool

    model_config = ConfigDict(from_attributes=True)

class UserApplicationRoleUpdate(BaseModel):
    """Schema for updating user's application role"""
    application_role_id: UUID = Field(..., description="New application role ID")


class UserApplicationRolePaginatedResponse(BaseModel):
    """Paginated response for user application role listings"""
    total: int
    page: int
    page_size: int
    total_pages: int
    data: List[UserApplicationRoleListResponse]
