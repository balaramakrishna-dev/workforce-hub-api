"""
Application management schemas.
Separated into multiple logical groups for better readability.
"""
from datetime import datetime
from typing import Optional, Dict, List
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


# ============================================================================
# APPLICATION SCHEMAS
# ============================================================================

class ApplicationCreate(BaseModel):
    """Schema for creating a new application"""
    name: str = Field(..., min_length=2, max_length=100, description="Application name")
    code: str = Field(..., min_length=2, max_length=50, description="Unique application code")
    sub_heading: Optional[str] = Field(None, max_length=150, description="Application sub heading/tagline")
    description: Optional[str] = Field(None, description="Application description")
    base_url: Optional[str] = Field(None, max_length=255, description="Application base URL")
    auto_setup: bool = Field(True, description="Auto-create default roles and assign users based on job titles")


class ApplicationUpdate(BaseModel):
    """Schema for updating an application"""
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    code: Optional[str] = Field(None, min_length=2, max_length=50)
    sub_heading: Optional[str] = Field(None, max_length=150)
    description: Optional[str] = None
    base_url: Optional[str] = Field(None, max_length=255)
    is_active: Optional[bool] = None


class ApplicationResponse(BaseModel):
    """Full application details (without API key)"""
    id: UUID
    name: str
    code: str
    sub_heading: Optional[str]
    description: Optional[str]
    base_url: Optional[str]
    api_key_prefix: Optional[str]  # First 12 chars for identification only
    api_key_created_at: Optional[datetime]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ApplicationWithKeyResponse(BaseModel):
    """Response when creating app or regenerating key - includes full API key (shown once)"""
    id: UUID
    name: str
    code: str
    sub_heading: Optional[str]
    description: Optional[str]
    base_url: Optional[str]
    api_key: str  # Full API key (only shown once)
    api_key_prefix: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ApplicationListResponse(BaseModel):
    """Lightweight schema for listing applications"""
    id: UUID
    name: str
    code: str
    sub_heading: Optional[str]
    base_url: Optional[str]
    api_key_prefix: Optional[str]  # First 12 chars for identification only
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ApplicationDropdownResponse(BaseModel):
    """Minimal schema for dropdown/select UI elements"""
    id: UUID
    name: str
    code: str

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# SETUP SUMMARY SCHEMAS
# ============================================================================

class ApplicationSetupSummary(BaseModel):
    """Summary of auto-setup operations"""
    roles_created: int
    users_assigned: int
    users_skipped: int
    total_users: int
    by_role: Dict[str, int]


class ApplicationWithKeyAndSetupResponse(BaseModel):
    """Response when creating app with auto-setup - includes API key and setup summary"""
    id: UUID
    name: str
    code: str
    sub_heading: Optional[str]
    description: Optional[str]
    base_url: Optional[str]
    api_key: str  # Full API key (only shown once)
    api_key_prefix: str
    is_active: bool
    created_at: datetime
    setup_summary: Optional[ApplicationSetupSummary] = None

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# TOKEN VERIFICATION SCHEMAS
# ============================================================================

class VerifyUserInfo(BaseModel):
    """User info in verify response"""
    id: UUID
    email: str
    display_name: str
    job_title: Optional[str]


class VerifyRoleInfo(BaseModel):
    """Role info in verify response"""
    role_code: str
    role_name: str


class VerifyCurrentApplication(BaseModel):
    """Current application info with role"""
    code: str
    name: str
    sub_heading: Optional[str]
    description: Optional[str]
    base_url: Optional[str]
    role: VerifyRoleInfo


class VerifyOtherApplication(BaseModel):
    """Other application info with role"""
    code: str
    name: str
    sub_heading: Optional[str]
    description: Optional[str]
    base_url: Optional[str]
    role: VerifyRoleInfo


class VerifyTokenResponse(BaseModel):
    """Response for token verification endpoint"""
    valid: bool
    user: VerifyUserInfo
    current_application: VerifyCurrentApplication
    other_applications: List[VerifyOtherApplication]
