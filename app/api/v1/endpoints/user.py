from typing import List, Optional, Tuple
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import get_current_user, require_super_admin, get_user_or_api_key
from app.models.user_model import User
from app.models.application_model import Application
from app.models.enums import UserRole
from app.schemas.user_schema import (
    UserResponse,
    UserListResponse,
    UserPaginatedResponse,
    UserUpdate,
    UserRoleUpdate,
    UserStatusUpdate,
)
from app.services.user_service import user_service
from app.core.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/users", tags=["Users"])


def _map_user_to_list_response(user: User) -> dict:
    """Map user model to list response with practice_code."""
    return {
        "id": user.id,
        "email": user.email,
        "user_principal_name": user.user_principal_name,
        "display_name": user.display_name,
        "user_role": user.user_role,
        "is_active": user.is_active,
        "job_title": user.job_title,
        "avatar_url": user.avatar_url,
        "practice_code": user.practice.code if user.practice else None,
        "last_login_at": user.last_login_at,
    }


def _map_user_to_response(user: User) -> dict:
    """Map user model to full response with practice_code."""
    return {
        "id": user.id,
        "email": user.email,
        "user_principal_name": user.user_principal_name,
        "display_name": user.display_name,
        "user_role": user.user_role,
        "is_active": user.is_active,
        "microsoft_id": user.microsoft_id,
        "given_name": user.given_name,
        "surname": user.surname,
        "job_title": user.job_title,
        "mobile_phone": user.mobile_phone,
        "office_location": user.office_location,
        "preferred_language": user.preferred_language,
        "avatar_url": user.avatar_url,
        "business_phone": user.business_phone,
        "practice_code": user.practice.code if user.practice else None,
        "profile_synced_at": user.profile_synced_at,
        "last_login_at": user.last_login_at,
        "login_count": user.login_count,
        "created_at": user.created_at,
        "updated_at": user.updated_at,
    }


@router.get("", response_model=List[UserListResponse])
async def list_users(
        include_inactive: bool = Query(False, description="Include inactive users"),
        role: Optional[UserRole] = Query(None, description="Filter by role"),
        search: Optional[str] = Query(None, description="Search by name or email"),
        db: AsyncSession = Depends(get_db),
        auth: Tuple[Optional[User], Optional[Application]] = Depends(get_user_or_api_key)
):
    """
    List all users without pagination.

    Access: super_admin (JWT) or external applications (X-API-Key)
    """
    user, application = auth

    # For JWT auth, require super_admin role
    if user and user.user_role != UserRole.SUPER_ADMIN:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "Insufficient permissions. Only super_admin can access."}
        )

    requester_id = user.id if user else f"app:{application.code}"
    logger.info(f"List users request: by={requester_id}, include_inactive={include_inactive}, role={role}")
    users = await user_service.get_all_users(db, include_inactive, role, search)
    return [_map_user_to_list_response(u) for u in users]


@router.get("/paginated", response_model=UserPaginatedResponse)
async def list_users_paginated(
        page: int = Query(1, ge=1, description="Page number"),
        page_size: int = Query(10, ge=1, le=100, description="Items per page (default 10, max 100)"),
        include_inactive: bool = Query(False, description="Include inactive users"),
        role: Optional[UserRole] = Query(None, description="Filter by role"),
        search: Optional[str] = Query(None, description="Search by name or email"),
        db: AsyncSession = Depends(get_db),
        auth: Tuple[Optional[User], Optional[Application]] = Depends(get_user_or_api_key)
):
    """
    List users with pagination.

    Access: super_admin (JWT) or external applications (X-API-Key)

    Returns paginated list with metadata:
    - users: List of users for current page
    - page: Current page number
    - page_size: Items per page
    - total_count: Total number of users
    - total_pages: Total number of pages
    - has_next: Whether there is a next page
    - has_previous: Whether there is a previous page
    """
    user, application = auth

    # For JWT auth, require super_admin role
    if user and user.user_role != UserRole.SUPER_ADMIN:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "Insufficient permissions. Only super_admin can access."}
        )

    requester_id = user.id if user else f"app:{application.code}"
    logger.info(f"List users paginated request: by={requester_id}, page={page}, page_size={page_size}")
    result = await user_service.get_users_paginated(
        db,
        page=page,
        page_size=page_size,
        include_inactive=include_inactive,
        role_filter=role,
        search=search
    )
    result["users"] = [_map_user_to_list_response(u) for u in result["users"]]
    return result


@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
        current_user: User = Depends(get_current_user)
):
    """Get current logged-in user profile."""
    logger.info(f"Get current user profile: user_id={current_user.id}")
    return _map_user_to_response(current_user)


@router.get("/unassigned", response_model=UserPaginatedResponse)
async def list_unassigned_users(
        page: int = Query(1, ge=1, description="Page number"),
        page_size: int = Query(10, ge=1, le=100, description="Items per page (default 10, max 100)"),
        search: Optional[str] = Query(None, description="Search by name or email"),
        db: AsyncSession = Depends(get_db),
        auth: Tuple[Optional[User], Optional[Application]] = Depends(get_user_or_api_key)
):
    """
    List users without practice assignment (practice_id is null).

    Access: super_admin (JWT) or external applications (X-API-Key)

    Returns paginated list with metadata:
    - users: List of unassigned users for current page
    - page: Current page number
    - page_size: Items per page
    - total_count: Total number of unassigned users
    - total_pages: Total number of pages
    - has_next: Whether there is a next page
    - has_previous: Whether there is a previous page
    """
    user, application = auth

    # For JWT auth, require super_admin role
    if user and user.user_role != UserRole.SUPER_ADMIN:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "Insufficient permissions. Only super_admin can access."}
        )

    requester_id = user.id if user else f"app:{application.code}"
    logger.info(f"List unassigned users request: by={requester_id}, page={page}, page_size={page_size}, search={search}")
    result = await user_service.get_unassigned_users_paginated(
        db,
        page=page,
        page_size=page_size,
        search=search
    )
    result["users"] = [_map_user_to_list_response(u) for u in result["users"]]
    return result


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
        user_id: UUID,
        db: AsyncSession = Depends(get_db),
        auth: Tuple[Optional[User], Optional[Application]] = Depends(get_user_or_api_key)
):
    """
    Get user by ID.

    Access: super_admin (JWT) or external applications (X-API-Key)
    """
    current_user, application = auth

    # For JWT auth, require super_admin role
    if current_user and current_user.user_role != UserRole.SUPER_ADMIN:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "Insufficient permissions. Only super_admin can access."}
        )

    requester_id = current_user.id if current_user else f"app:{application.code}"
    logger.info(f"Get user request: user_id={user_id}, by={requester_id}")
    user = await user_service.get_user_by_id(db, user_id)

    if not user:
        logger.warning(f"User not found: id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "The user you're looking for was not found."}
        )

    return _map_user_to_response(user)


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
        user_id: UUID,
        data: UserUpdate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(require_super_admin)
):
    """Update user profile. Only super_admin can access."""
    logger.info(f"Update user request: user_id={user_id}, by={current_user.id}")
    user = await user_service.get_user_by_id(db, user_id)

    if not user:
        logger.warning(f"User not found for update: id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "The user you're trying to update was not found."}
        )

    updated_user = await user_service.update_user(db, user_id, data)
    logger.info(f"User updated successfully: id={user_id}")
    return _map_user_to_response(updated_user)


@router.put("/{user_id}/role")
async def update_user_role(
        user_id: UUID,
        data: UserRoleUpdate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(require_super_admin)
):
    """Change user role. Only super_admin can access."""
    logger.info(f"Update user role request: user_id={user_id}, new_role={data.user_role}, by={current_user.id}")
    user = await user_service.get_user_by_id(db, user_id)

    if not user:
        logger.warning(f"User not found for role update: id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "The user you're trying to update was not found."}
        )

    # Prevent changing own role
    if user_id == current_user.id:
        logger.warning(f"User attempted to change own role: id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "You cannot change your own role."}
        )

    old_role = user.user_role
    new_role = data.user_role

    # Check if role is actually changing
    if old_role == new_role:
        logger.warning(f"User already has this role: id={user_id}, role={old_role}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "User already has this role."}
        )

    # Update role
    await user_service.update_user_role(db, user_id, new_role)
    logger.info(f"User role updated: id={user_id}, old_role={old_role}, new_role={new_role}")

    return {
        "message": f"User role updated from {old_role.value} to {new_role.value}",
        "user_id": str(user_id),
        "old_role": old_role.value,
        "new_role": new_role.value
    }


@router.put("/{user_id}/status")
async def update_user_status(
        user_id: UUID,
        data: UserStatusUpdate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(require_super_admin)
):
    """Activate or deactivate user. Only super_admin can access."""
    logger.info(f"Update user status request: user_id={user_id}, is_active={data.is_active}, by={current_user.id}")
    user = await user_service.get_user_by_id(db, user_id)

    if not user:
        logger.warning(f"User not found for status update: id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "The user you're trying to update was not found."}
        )

    # Prevent deactivating self
    if user_id == current_user.id and not data.is_active:
        logger.warning(f"User attempted to deactivate self: id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "You cannot deactivate yourself."}
        )

    await user_service.update_user_status(db, user_id, data.is_active)

    status_text = "activated" if data.is_active else "deactivated"
    logger.info(f"User {status_text}: id={user_id}")

    return {
        "message": f"User {status_text} successfully",
        "user_id": str(user_id),
        "is_active": data.is_active
    }


@router.delete("/{user_id}")
async def delete_user(
        user_id: UUID,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(require_super_admin)
):
    """Delete user (soft delete). Only super_admin can access."""
    logger.info(f"Delete user request: user_id={user_id}, by={current_user.id}")
    user = await user_service.get_user_by_id(db, user_id)

    if not user:
        logger.warning(f"User not found for delete: id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "The user you're trying to delete was not found."}
        )

    # Prevent deleting self
    if user_id == current_user.id:
        logger.warning(f"User attempted to delete self: id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "You cannot delete yourself."}
        )

    await user_service.delete_user(db, user_id)
    logger.info(f"User deleted successfully: id={user_id}")

    return {"message": "User deleted successfully"}