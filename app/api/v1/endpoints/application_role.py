"""
Application Role management endpoints.
Handles CRUD operations for roles within applications.
"""
from typing import List, Union
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query, Body
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import get_current_user, require_super_admin
from app.core.logging import get_logger
from app.models.user_model import User
from app.schemas.application_role_schema import (
    ApplicationRoleCreate,
    ApplicationRoleUpdate,
    ApplicationRoleResponse,
    ApplicationRoleListResponse,
    ApplicationRoleDropdownResponse,
    ApplicationRoleBatchCreateResponse,
)
from app.services.application_service import application_service
from app.services.application_role_service import application_role_service

logger = get_logger(__name__)

router = APIRouter(prefix="/applications/{application_id}/roles", tags=["Application Roles"])


@router.post("", response_model=Union[ApplicationRoleResponse, ApplicationRoleBatchCreateResponse])
async def create_role(
    application_id: UUID,
    data: Union[ApplicationRoleCreate, List[ApplicationRoleCreate]] = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Create role(s) for application.
    Accepts either a single role or a list of roles.
    Only super_admin can access.
    """
    # Check application exists first
    application = await application_service.get_application_by_id(db, application_id)
    if not application:
        logger.warning(f"Create role failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    # Handle single role creation
    if isinstance(data, ApplicationRoleCreate):
        logger.info(f"Create single role request: app_id={application_id}, role_name={data.role_name}, by={current_user.id}")

        # Check duplicate role code
        if await application_role_service.check_duplicate_code(db, application_id, data.role_code):
            logger.warning(f"Create role failed: Role code '{data.role_code.upper()}' already exists")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": f"A role with the code '{data.role_code.upper()}' already exists for this application."}
            )

        # Check duplicate role name
        if await application_role_service.check_duplicate_name(db, application_id, data.role_name):
            logger.warning(f"Create role failed: Role name '{data.role_name}' already exists")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": f"A role with the name '{data.role_name}' already exists for this application."}
            )

        role = await application_role_service.create_role(db, application_id, data, current_user.id)
        logger.info(f"Role created successfully: id={role.id}, role_code={role.role_code}")

        return role

    # Handle batch role creation
    else:
        logger.info(f"Create batch roles request: app_id={application_id}, count={len(data)}, by={current_user.id}")

        created_roles = []
        failed_roles = []

        for role_data in data:
            try:
                # Check duplicate role code
                if await application_role_service.check_duplicate_code(db, application_id, role_data.role_code):
                    logger.warning(f"Batch create: Role code '{role_data.role_code.upper()}' already exists")
                    failed_roles.append({
                        "role_name": role_data.role_name,
                        "role_code": role_data.role_code,
                        "reason": f"Role code '{role_data.role_code.upper()}' already exists"
                    })
                    continue

                # Check duplicate role name
                if await application_role_service.check_duplicate_name(db, application_id, role_data.role_name):
                    logger.warning(f"Batch create: Role name '{role_data.role_name}' already exists")
                    failed_roles.append({
                        "role_name": role_data.role_name,
                        "role_code": role_data.role_code,
                        "reason": f"Role name '{role_data.role_name}' already exists"
                    })
                    continue

                role = await application_role_service.create_role(db, application_id, role_data, current_user.id)
                created_roles.append(role)
                logger.info(f"Batch create: Role created successfully: id={role.id}, role_code={role.role_code}")

            except Exception as e:
                logger.error(f"Batch create: Failed to create role '{role_data.role_name}': {str(e)}")
                failed_roles.append({
                    "role_name": role_data.role_name,
                    "role_code": role_data.role_code,
                    "reason": f"Internal error: {str(e)}"
                })

        logger.info(f"Batch create completed: {len(created_roles)} created, {len(failed_roles)} failed")

        return {
            "success": True,
            "created_count": len(created_roles),
            "failed_count": len(failed_roles),
            "created_roles": created_roles,
            "failed_roles": failed_roles if failed_roles else None
        }


@router.get("", response_model=List[ApplicationRoleListResponse])
async def list_roles(
    application_id: UUID,
    include_inactive: bool = Query(False, description="Include inactive roles"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    List all roles for application.
    Only super_admin can access.
    """
    logger.debug(f"List roles request: app_id={application_id}, by={current_user.id}")

    # Check application exists
    application = await application_service.get_application_by_id(db, application_id)
    if not application:
        logger.warning(f"List roles failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    roles = await application_role_service.get_roles_by_application(db, application_id, include_inactive)
    return roles


@router.get("/dropdown", response_model=List[ApplicationRoleDropdownResponse])
async def get_roles_dropdown(
    application_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Get active roles for dropdown selection.
    Only super_admin can access.
    """
    logger.debug(f"Get roles dropdown request: app_id={application_id}, by={current_user.id}")

    # Check application exists
    application = await application_service.get_application_by_id(db, application_id)
    if not application:
        logger.warning(f"Get roles dropdown failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    roles = await application_role_service.get_roles_by_application(db, application_id, include_inactive=False)
    return roles


@router.get("/{role_id}", response_model=ApplicationRoleResponse)
async def get_role(
    application_id: UUID,
    role_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Get role by ID.
    Only super_admin can access.
    """
    logger.debug(f"Get role request: app_id={application_id}, role_id={role_id}, by={current_user.id}")

    role = await application_role_service.get_role_by_id(db, role_id)

    if not role:
        logger.warning(f"Role not found: id={role_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Role not found."}
        )

    # Verify role belongs to application
    if role.application_id != application_id:
        logger.warning(f"Role does not belong to application: role_id={role_id}, app_id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Role not found in this application."}
        )

    return role


@router.put("/{role_id}", response_model=ApplicationRoleResponse)
async def update_role(
    application_id: UUID,
    role_id: UUID,
    data: ApplicationRoleUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Update role.
    Only super_admin can access.
    """
    logger.info(f"Update role request: app_id={application_id}, role_id={role_id}, by={current_user.id}")

    role = await application_role_service.get_role_by_id(db, role_id)

    if not role:
        logger.warning(f"Update failed: Role not found with id={role_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Role not found."}
        )

    # Verify role belongs to application
    if role.application_id != application_id:
        logger.warning(f"Role does not belong to application: role_id={role_id}, app_id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Role not found in this application."}
        )

    # Check duplicate role code
    if data.role_code and await application_role_service.check_duplicate_code(db, application_id, data.role_code, role_id):
        logger.warning(f"Update failed: Role code '{data.role_code.upper()}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"A role with the code '{data.role_code.upper()}' already exists for this application."}
        )

    # Check duplicate role name
    if data.role_name and await application_role_service.check_duplicate_name(db, application_id, data.role_name, role_id):
        logger.warning(f"Update failed: Role name '{data.role_name}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"A role with the name '{data.role_name}' already exists for this application."}
        )

    updated_role = await application_role_service.update_role(db, role_id, data, current_user.id)
    logger.info(f"Role updated successfully: id={role_id}")

    return updated_role


@router.delete("/{role_id}")
async def delete_role(
    application_id: UUID,
    role_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Delete role (soft delete).
    Only super_admin can access.
    """
    logger.info(f"Delete role request: app_id={application_id}, role_id={role_id}, by={current_user.id}")

    role = await application_role_service.get_role_by_id(db, role_id)

    if not role:
        logger.warning(f"Delete failed: Role not found with id={role_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Role not found."}
        )

    # Verify role belongs to application
    if role.application_id != application_id:
        logger.warning(f"Role does not belong to application: role_id={role_id}, app_id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Role not found in this application."}
        )

    await application_role_service.delete_role(db, role_id, current_user.id)
    logger.info(f"Role deleted successfully: id={role_id}")

    return {"message": "Role deleted successfully"}