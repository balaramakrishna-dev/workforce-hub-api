from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, ConfigDict


# ============== Token Schemas ==============

class TokenResponse(BaseModel):
    """Access token response"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int


# ============== User Info Schema ==============

class UserInfo(BaseModel):
    """User information returned with auth responses"""
    id: UUID
    email: Optional[EmailStr] = None
    user_principal_name: str
    display_name: str
    given_name: Optional[str] = None
    surname: Optional[str] = None
    job_title: Optional[str] = None
    user_role: str

    model_config = ConfigDict(from_attributes=True)


# ============== Auth Response Schemas ==============

class LoginResponse(TokenResponse):
    """Login response with tokens and user info"""
    refresh_token: str
    user: UserInfo


# ============== Session Schemas ==============

class SessionResponse(BaseModel):
    """Individual session details"""
    id: UUID
    device_type: Optional[str] = None
    device_name: Optional[str] = None
    browser: Optional[str] = None
    os: Optional[str] = None
    ip_address: Optional[str] = None
    last_active_at: datetime
    created_at: datetime
    is_current: bool = False

    model_config = ConfigDict(from_attributes=True)


class SessionListResponse(BaseModel):
    """List of user sessions"""
    sessions: list[SessionResponse]
    total: int


# ============== Microsoft OAuth Schema ==============

class MicrosoftUserProfile(BaseModel):
    """Microsoft Graph API user profile response"""
    id: str
    mail: Optional[str] = None
    userPrincipalName: str
    displayName: str
    givenName: Optional[str] = None
    surname: Optional[str] = None
    jobTitle: Optional[str] = None
    mobilePhone: Optional[str] = None
    officeLocation: Optional[str] = None
    preferredLanguage: Optional[str] = None
    businessPhones: Optional[list[str]] = None


# ============== Generic Responses ==============

class MessageResponse(BaseModel):
    """Generic message response"""
    message: str
