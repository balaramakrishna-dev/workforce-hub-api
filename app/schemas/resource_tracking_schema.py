"""
Resource Tracking schemas.
Schemas for resource tracking analytics.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class ClientProjectInfo(BaseModel):
    """Simple client-project pair for quick reference"""
    client_name: Optional[str]
    project_name: str

    model_config = ConfigDict(from_attributes=True)


class ProjectAllocation(BaseModel):
    """Individual project allocation for a user"""
    project_id: UUID
    project_name: str
    project_code: str
    role: str
    allocation_type: str  # billable, buffer, contract_buffer
    substitute_user_id: Optional[UUID] = None
    substitute_user_name: Optional[str] = None
    assigned_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ResourceInfo(BaseModel):
    """Resource (user) with their project allocations"""
    user_id: UUID
    display_name: str
    email: Optional[str]
    practice_id: Optional[UUID]
    practice_code: Optional[str]
    is_active: bool
    client_projects: List[ClientProjectInfo] = []
    allocations: List[ProjectAllocation] = []
    total_allocations: int = 0
    billable_count: int = 0
    buffer_count: int = 0
    contract_buffer_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class ResourceTrackingResponse(BaseModel):
    """Response for resource tracking endpoint with pagination"""
    resources: List[ResourceInfo]
    total: int
    page: int = 1
    page_size: int = 20
    total_pages: int = 1
    has_next: bool = False
    has_previous: bool = False
    filters_applied: dict = {}

    model_config = ConfigDict(from_attributes=True)


class ResourceTrackingFilters(BaseModel):
    """Filters for resource tracking query"""
    practice_id: Optional[UUID] = Field(None, description="Filter by practice")
    allocation_type: Optional[str] = Field(None, description="Filter by allocation type (billable, buffer, contract_buffer)")
    project_id: Optional[UUID] = Field(None, description="Filter by project")
    is_active: Optional[bool] = Field(None, description="Filter by user active status")
    search: Optional[str] = Field(None, description="Search by name or email")
    include_unassigned: bool = Field(True, description="Include users not assigned to any project")
