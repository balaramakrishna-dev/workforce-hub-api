"""
Project Member schemas.
Schemas for managing members within projects.
"""
from datetime import datetime, date
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, model_validator


# ============================================================================
# PROJECT MEMBER SCHEMAS
# ============================================================================

class ProjectMemberAdd(BaseModel):
    """Schema for adding a single member to a project"""
    user_id: UUID = Field(..., description="User ID to add")
    role: str = Field("project_member", description="Member role in project")
    allocation_type: str = Field("billable", description="Member allocation type")
    substitute_user_id: Optional[UUID] = Field(None, description="Substitute user ID (required for contract_buffer)")


class ProjectMemberBulkAdd(BaseModel):
    """Schema for adding multiple members to a project"""
    members: List[ProjectMemberAdd] = Field(..., min_length=1, max_length=50, description="List of members to add")

    @model_validator(mode='before')
    @classmethod
    def handle_single_or_list(cls, data):
        """Allow single member object or list of members"""
        if isinstance(data, dict):
            if 'members' in data:
                return data
            if 'user_id' in data:
                return {'members': [data]}
        return data


class ProjectMemberUpdate(BaseModel):
    """Schema for updating a member's role and/or allocation"""
    role: Optional[str] = Field(None, description="New role for member")
    allocation_type: Optional[str] = Field(None, description="New allocation type")
    substitute_user_id: Optional[UUID] = Field(None, description="Substitute user ID (for contract_buffer)")


class ProjectMemberResponse(BaseModel):
    """Full project member response"""
    id: UUID
    project_id: UUID
    user_id: UUID
    user_email: Optional[str]
    user_display_name: str
    user_job_title: Optional[str]
    role: str
    allocation_type: str
    substitute_user_id: Optional[UUID]
    substitute_user_name: Optional[str]
    assigned_by: Optional[UUID]
    assigned_by_name: Optional[str]
    assigned_at: datetime
    start_date: date
    end_date: Optional[date] = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class ProjectMemberListResponse(BaseModel):
    """Lightweight schema for listing project members"""
    id: UUID
    user_id: UUID
    user_email: Optional[str]
    user_display_name: str
    user_job_title: Optional[str]
    role: str
    allocation_type: str
    substitute_user_id: Optional[UUID]
    substitute_user_name: Optional[str]
    assigned_at: datetime
    start_date: date
    end_date: Optional[date] = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# PROJECT MEMBER HISTORY SCHEMAS
# ============================================================================

class ProjectMemberHistoryResponse(BaseModel):
    """Project member history entry response"""
    id: UUID
    project_id: UUID
    user_id: UUID
    user_display_name: str
    action: str
    old_role: Optional[str]
    new_role: Optional[str]
    old_allocation_type: Optional[str]
    new_allocation_type: Optional[str]
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    performed_by: Optional[UUID]
    performed_by_name: Optional[str]
    performed_at: datetime
    notes: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class ProjectMemberHistoryListResponse(BaseModel):
    """List of member history entries"""
    history: List[ProjectMemberHistoryResponse]
    total: int

    model_config = ConfigDict(from_attributes=True)