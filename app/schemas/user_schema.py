from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, EmailStr, ConfigDict, Field

from app.models.enums import UserRole


class UserProfileMixin(BaseModel):
    """Common profile fields shared across schemas"""
    given_name: Optional[str] = None
    surname: Optional[str] = None
    job_title: Optional[str] = None
    mobile_phone: Optional[str] = None
    office_location: Optional[str] = None
    preferred_language: Optional[str] = None
    avatar_url: Optional[str] = None


class TimestampMixin(BaseModel):
    """Timestamp fields for responses"""
    created_at: datetime
    updated_at: datetime


class UserCreate(UserProfileMixin):
    """Schema for creating a new user"""
    microsoft_id: str
    email: Optional[EmailStr] = None
    user_principal_name: str
    display_name: str
    business_phone: Optional[str] = None
    user_role: UserRole = UserRole.EMPLOYEE


class UserUpdate(UserProfileMixin):
    """Schema for updating user profile"""
    display_name: Optional[str] = None


class UserRoleUpdate(BaseModel):
    """Schema for updating user role"""
    user_role: UserRole


class UserStatusUpdate(BaseModel):
    """Schema for updating user active status"""
    is_active: bool


class UserBaseResponse(BaseModel):
    """Base response with common user fields"""
    id: UUID
    email: Optional[EmailStr]
    user_principal_name: str
    display_name: str
    user_role: UserRole
    is_active: bool = True

    model_config = ConfigDict(from_attributes=True)


class UserListResponse(UserBaseResponse):
    """Lightweight user response for list views"""
    job_title: Optional[str] = None
    avatar_url: Optional[str] = None
    practice_code: Optional[str] = None
    last_login_at: Optional[datetime] = None


class UserResponse(UserBaseResponse, UserProfileMixin, TimestampMixin):
    """Full user response with all details"""
    microsoft_id: Optional[str] = None
    business_phone: Optional[str] = None
    practice_code: Optional[str] = None
    profile_synced_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None
    login_count: int = 0


class UserBasicInfo(BaseModel):
    """Minimal user info for dropdowns and references"""
    id: UUID
    email: Optional[str]
    display_name: str
    job_title: Optional[str] = None
    avatar_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class UserPaginatedResponse(BaseModel):
    """Paginated response for user list"""
    users: List[UserListResponse] = Field(..., description="List of users for current page")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    total_count: int = Field(..., description="Total number of users")
    total_pages: int = Field(..., description="Total number of pages")
    has_next: bool = Field(..., description="Whether there is a next page")
    has_previous: bool = Field(..., description="Whether there is a previous page")