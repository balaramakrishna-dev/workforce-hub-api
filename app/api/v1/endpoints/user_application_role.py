"""
User Application Role management endpoints.
Handles user role assignments within applications.
"""
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import get_current_user, require_super_admin
from app.core.logging import get_logger
from app.models.user_model import User
from app.schemas.user_application_role_schema import (
    UserApplicationRoleAssign,
    UserApplicationRoleResponse,
    UserApplicationRoleListResponse,
    UserApplicationRoleWithDetails,
    UserApplicationRolePaginatedResponse,
)
from app.services.application_service import application_service
from app.services.application_role_service import application_role_service
from app.services.user_application_role_service import user_application_role_service
from app.services.user_service import user_service

logger = get_logger(__name__)

router = APIRouter(prefix="/applications/{application_id}/users", tags=["User Application Roles"])


@router.post("")
async def assign_user_to_application(
    application_id: UUID,
    data: UserApplicationRoleAssign,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Assign a user to an application with a specific role.
    Only super_admin can access.
    """
    logger.info(f"Assign user request: app_id={application_id}, user_id={data.user_id}, role_id={data.application_role_id}, by={current_user.id}")

    # Check application exists
    application = await application_service.get_application_by_id(db, application_id)
    if not application:
        logger.warning(f"Assign user failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    # Check user exists
    user = await user_service.get_user_by_id(db, data.user_id)
    if not user:
        logger.warning(f"Assign user failed: User not found with id={data.user_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "User not found."}
        )

    # Check role exists and belongs to application
    role = await application_role_service.get_role_by_id(db, data.application_role_id)
    if not role:
        logger.warning(f"Assign user failed: Role not found with id={data.application_role_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Role not found."}
        )

    if role.application_id != application_id:
        logger.warning(f"Assign user failed: Role does not belong to application")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Role does not belong to this application."}
        )

    # Check if user already assigned
    if await user_application_role_service.check_user_already_assigned(db, data.user_id, application_id):
        logger.warning(f"Assign user failed: User already has a role in this application")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "User already has a role in this application. Use update endpoint to change role."}
        )

    assignment = await user_application_role_service.assign_user_role(
        db=db,
        user_id=data.user_id,
        application_id=application_id,
        application_role_id=data.application_role_id,
        assigned_by=current_user.id
    )

    logger.info(f"User assigned successfully: assignment_id={assignment.id}")

    return {
        "message": f"User '{user.display_name}' assigned to application '{application.name}' with role '{role.role_name}'",
        "assignment_id": str(assignment.id),
        "user_id": str(data.user_id),
        "application_id": str(application_id),
        "role_id": str(data.application_role_id),
        "role_name": role.role_name
    }


@router.get("", response_model=UserApplicationRolePaginatedResponse)
async def list_users_in_application(
    application_id: UUID,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search by user name or email"),
    role_id: UUID = Query(None, description="Filter by role ID"),
    include_inactive: bool = Query(False, description="Include inactive assignments"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    List users assigned to an application with pagination, search, and filtering.

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (max 100)
    - **search**: Search by user display name or email (case-insensitive)
    - **role_id**: Filter by specific application role
    - **include_inactive**: Include deactivated assignments

    Only super_admin can access.
    """
    logger.debug(f"List users in application request: app_id={application_id}, page={page}, search={search}, by={current_user.id}")

    # Check application exists
    application = await application_service.get_application_by_id(db, application_id)
    if not application:
        logger.warning(f"List users failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    # Get paginated users
    assignments, total = await user_application_role_service.get_users_in_application(
        db=db,
        application_id=application_id,
        include_inactive=include_inactive,
        search=search,
        role_id=role_id,
        page=page,
        page_size=page_size
    )

    # Build response
    data = []
    for assignment in assignments:
        data.append({
            "id": assignment.id,
            "user_id": assignment.user_id,
            "user_email": assignment.user.email if assignment.user else None,
            "user_display_name": assignment.user.display_name if assignment.user else None,
            "application_id": assignment.application_id,
            "application_name": application.name,
            "role_name": assignment.application_role.role_name if assignment.application_role else None,
            "role_code": assignment.application_role.role_code if assignment.application_role else None,
            "assigned_at": assignment.assigned_at,
            "is_active": assignment.is_active
        })

    # Calculate total pages
    import math
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "data": data
    }


@router.get("/{user_id}", response_model=UserApplicationRoleWithDetails)
async def get_user_role_in_application(
    application_id: UUID,
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Get user's role in a specific application.
    Only super_admin can access.
    """
    logger.debug(f"Get user role request: app_id={application_id}, user_id={user_id}, by={current_user.id}")

    # Check application exists
    application = await application_service.get_application_by_id(db, application_id)
    if not application:
        logger.warning(f"Get user role failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    assignment = await user_application_role_service.get_user_role_in_application(db, user_id, application_id, include_assigner=True)

    if not assignment:
        logger.warning(f"Get user role failed: User has no role in this application")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "User has no role assigned in this application."}
        )

    return {
        "id": assignment.id,
        "user_id": assignment.user_id,
        "user_email": assignment.user.email if assignment.user else None,
        "user_display_name": assignment.user.display_name if assignment.user else None,
        "application_id": assignment.application_id,
        "application_name": application.name,
        "role_id": assignment.application_role_id,
        "role_name": assignment.application_role.role_name if assignment.application_role else None,
        "role_code": assignment.application_role.role_code if assignment.application_role else None,
        "assigned_by_name": assignment.assigner.display_name if assignment.assigner else None,
        "assigned_at": assignment.assigned_at,
        "is_active": assignment.is_active
    }


@router.put("/{user_id}")
async def update_user_role_in_application(
    application_id: UUID,
    user_id: UUID,
    data: UserApplicationRoleAssign,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Update user's role in an application.
    Only super_admin can access.
    """
    logger.info(f"Update user role request: app_id={application_id}, user_id={user_id}, new_role_id={data.application_role_id}, by={current_user.id}")

    # Check application exists
    application = await application_service.get_application_by_id(db, application_id)
    if not application:
        logger.warning(f"Update user role failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    # Check role exists and belongs to application
    role = await application_role_service.get_role_by_id(db, data.application_role_id)
    if not role:
        logger.warning(f"Update user role failed: Role not found with id={data.application_role_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Role not found."}
        )

    if role.application_id != application_id:
        logger.warning(f"Update user role failed: Role does not belong to application")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Role does not belong to this application."}
        )

    # Check user has existing assignment
    existing = await user_application_role_service.get_user_role_in_application(db, user_id, application_id)
    if not existing:
        logger.warning(f"Update user role failed: User has no role in this application")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "User has no role assigned in this application."}
        )

    assignment = await user_application_role_service.update_user_role(
        db=db,
        user_id=user_id,
        application_id=application_id,
        new_role_id=data.application_role_id,
        updated_by=current_user.id
    )

    logger.info(f"User role updated successfully: assignment_id={assignment.id}")

    return {
        "message": f"User role updated to '{role.role_name}'",
        "assignment_id": str(assignment.id),
        "user_id": str(user_id),
        "application_id": str(application_id),
        "new_role_id": str(data.application_role_id),
        "new_role_name": role.role_name
    }


@router.delete("/{user_id}")
async def remove_user_from_application(
    application_id: UUID,
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Remove user from application (deactivate assignment).
    Only super_admin can access.
    """
    logger.info(f"Remove user request: app_id={application_id}, user_id={user_id}, by={current_user.id}")

    # Check application exists
    application = await application_service.get_application_by_id(db, application_id)
    if not application:
        logger.warning(f"Remove user failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    # Check user has existing assignment
    existing = await user_application_role_service.get_user_role_in_application(db, user_id, application_id)
    if not existing:
        logger.warning(f"Remove user failed: User has no role in this application")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "User has no role assigned in this application."}
        )

    await user_application_role_service.remove_user_from_application(db, user_id, application_id)

    logger.info(f"User removed from application successfully: user_id={user_id}, app_id={application_id}")

    return {"message": "User removed from application successfully"}