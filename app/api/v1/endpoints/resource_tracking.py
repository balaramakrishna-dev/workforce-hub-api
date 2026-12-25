"""
Resource Tracking endpoints.
Provides analytics data for resource tracking and allocation.
"""
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import get_current_user
from app.core.logging import get_logger
from app.models.user_model import User
from app.models.enums import UserRole, MemberAllocationType
from app.schemas.resource_tracking_schema import ResourceTrackingResponse
from app.services.resource_tracking_service import resource_tracking_service

logger = get_logger(__name__)

router = APIRouter(prefix="/resource-tracking", tags=["Resource Tracking"])


@router.get("", response_model=ResourceTrackingResponse)
async def get_resource_tracking(
    practice_id: Optional[UUID] = Query(None, description="Filter by practice"),
    allocation_type: Optional[str] = Query(None, description="Filter by allocation type (billable, buffer, contract_buffer)"),
    project_id: Optional[UUID] = Query(None, description="Filter by project"),
    is_active: Optional[bool] = Query(None, description="Filter by user active status"),
    search: Optional[str] = Query(None, description="Search by name or email"),
    include_unassigned: bool = Query(True, description="Include users not assigned to any project"),
    page: int = Query(1, ge=1, description="Page number (starts from 1)"),
    page_size: int = Query(20, ge=1, le=100, description="Number of items per page (max 100)"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get resource tracking data.

    Returns all users with their project allocations, including:
    - User details (name, email, job_title, practice)
    - Project allocations with role and allocation type
    - For contract_buffer, includes substitute user's name
    - Summary counts (billable, buffer, contract_buffer)

    Includes users not assigned to any projects when include_unassigned=True.

    Access: SUPER_ADMIN, ADMIN
    """
    logger.debug(f"Resource tracking request by user {current_user.id}")

    # Validate allocation_type if provided
    if allocation_type:
        valid_types = [t.value for t in MemberAllocationType]
        if allocation_type not in valid_types:
            from fastapi.responses import JSONResponse
            from fastapi import status
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "code": 400,
                    "message": f"Invalid allocation_type. Valid values: {valid_types}"
                }
            )

    # Check access - only admins can view resource tracking
    if current_user.user_role not in [UserRole.SUPER_ADMIN, UserRole.ADMIN]:
        from fastapi.responses import JSONResponse
        from fastapi import status
        logger.warning(f"Resource tracking denied for user {current_user.id}")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "code": 403,
                "message": "You don't have permission to view resource tracking data."
            }
        )

    result = await resource_tracking_service.get_resource_tracking(
        db=db,
        practice_id=practice_id,
        allocation_type=allocation_type,
        project_id=project_id,
        is_active=is_active,
        search=search,
        include_unassigned=include_unassigned,
        page=page,
        page_size=page_size
    )

    logger.debug(f"Resource tracking returned {result.total} resources")
    return result
