from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, ConfigDict

from app.models.enums import UserRole, InvitationStatus

class AcceptInvitationRequest(BaseModel):
    token: str

class InvitationCreate(BaseModel):
    """Create new invitation"""
    email: EmailStr
    invited_role: UserRole
    practice_id: Optional[UUID] = None


class InvitationResponse(BaseModel):
    """Full invitation response"""
    id: UUID
    email: str
    invited_role: UserRole
    practice_id: Optional[UUID]
    practice_name: Optional[str] = None
    invited_by: UUID
    inviter_name: Optional[str] = None
    status: InvitationStatus
    expires_at: datetime
    accepted_at: Optional[datetime]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvitationListResponse(BaseModel):
    """Invitation list item"""
    id: UUID
    email: str
    invited_role: UserRole
    practice_name: Optional[str] = None
    inviter_name: Optional[str] = None
    status: InvitationStatus
    expires_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RoleUpgradeEmail(BaseModel):
    """Email notification for role upgrade"""
    user_id: UUID
    new_role: UserRole
    practice_id: Optional[UUID] = None