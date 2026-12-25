"""
Application management endpoints.
Handles CRUD operations for applications and API key management.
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
from app.schemas.application_schema import (
    ApplicationCreate,
    ApplicationUpdate,
    ApplicationResponse,
    ApplicationWithKeyResponse,
    ApplicationListResponse,
    ApplicationDropdownResponse,
    ApplicationWithKeyAndSetupResponse,
)
from app.services.application_service import application_service

logger = get_logger(__name__)

router = APIRouter(prefix="/applications", tags=["Applications"])


@router.post("", response_model=ApplicationWithKeyAndSetupResponse)
async def create_application(
    data: ApplicationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Create a new application.

    - Returns application with API key (shown only once).
    - If `auto_setup=true` (default), automatically creates default roles and assigns users based on job titles.

    Only super_admin can access.
    """
    logger.info(f"Create application request: name={data.name}, code={data.code}, auto_setup={data.auto_setup}, by={current_user.id}")

    # Check duplicate name
    if await application_service.check_duplicate_name(db, data.name):
        logger.warning(f"Application creation failed: Name '{data.name}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"An application with the name '{data.name}' already exists."}
        )

    # Check duplicate code
    if await application_service.check_duplicate_code(db, data.code):
        logger.warning(f"Application creation failed: Code '{data.code.upper()}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"An application with the code '{data.code.upper()}' already exists."}
        )

    application, api_key, setup_summary = await application_service.create_application_with_setup(db, data, current_user.id)
    logger.info(f"Application created successfully: id={application.id}, code={application.code}")

    response = {
        "id": application.id,
        "name": application.name,
        "code": application.code,
        "sub_heading": application.sub_heading,
        "description": application.description,
        "base_url": application.base_url,
        "api_key": api_key,
        "api_key_prefix": application.api_key_prefix,
        "is_active": application.is_active,
        "created_at": application.created_at,
        "setup_summary": setup_summary
    }

    return response


@router.get("", response_model=List[ApplicationListResponse])
async def list_applications(
    include_inactive: bool = Query(False, description="Include inactive applications"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    List all applications.
    Only super_admin can access.
    """
    logger.debug(f"List applications request: by={current_user.id}, include_inactive={include_inactive}")
    applications = await application_service.get_all_applications(db, include_inactive)
    return applications


@router.get("/dropdown", response_model=List[ApplicationDropdownResponse])
async def get_applications_dropdown(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Get active applications for dropdown selection.
    Only super_admin can access.
    """
    logger.debug(f"Get applications dropdown request: by={current_user.id}")
    applications = await application_service.get_all_applications(db, include_inactive=False)
    return [{"id": app.id, "name": app.name, "code": app.code} for app in applications]


@router.get("/{application_id}", response_model=ApplicationResponse)
async def get_application(
    application_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Get application by ID.
    Only super_admin can access.
    """
    logger.debug(f"Get application request: application_id={application_id}, by={current_user.id}")

    application = await application_service.get_application_by_id(db, application_id)

    if not application:
        logger.warning(f"Application not found: id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    return application


@router.put("/{application_id}", response_model=ApplicationResponse)
async def update_application(
    application_id: UUID,
    data: ApplicationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Update application.
    Only super_admin can access.
    """
    logger.info(f"Update application request: application_id={application_id}, by={current_user.id}")

    application = await application_service.get_application_by_id(db, application_id)

    if not application:
        logger.warning(f"Update failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    # Check duplicate name
    if data.name and await application_service.check_duplicate_name(db, data.name, application_id):
        logger.warning(f"Update failed: Name '{data.name}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"An application with the name '{data.name}' already exists."}
        )

    # Check duplicate code
    if data.code and await application_service.check_duplicate_code(db, data.code, application_id):
        logger.warning(f"Update failed: Code '{data.code.upper()}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"An application with the code '{data.code.upper()}' already exists."}
        )

    updated_application = await application_service.update_application(db, application_id, data, current_user.id)
    logger.info(f"Application updated successfully: id={application_id}")

    return updated_application


@router.delete("/{application_id}")
async def delete_application(
    application_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Delete application (soft delete).
    Only super_admin can access.
    """
    logger.info(f"Delete application request: application_id={application_id}, by={current_user.id}")

    application = await application_service.get_application_by_id(db, application_id)

    if not application:
        logger.warning(f"Delete failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    await application_service.delete_application(db, application_id, current_user.id)
    logger.info(f"Application deleted successfully: id={application_id}")

    return {"message": "Application deleted successfully"}


@router.post("/{application_id}/regenerate-key", response_model=ApplicationWithKeyResponse)
async def regenerate_api_key(
    application_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Regenerate API key for application.
    Returns new API key (shown only once). Old key will stop working immediately.
    Only super_admin can access.
    """
    logger.info(f"Regenerate API key request: application_id={application_id}, by={current_user.id}")

    application = await application_service.get_application_by_id(db, application_id)

    if not application:
        logger.warning(f"Regenerate key failed: Application not found with id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    if not application.is_active:
        logger.warning(f"Regenerate key failed: Application is inactive, id={application_id}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Cannot regenerate API key for inactive application."}
        )

    result = await application_service.regenerate_api_key(db, application_id, current_user.id)
    
    if not result:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"code": 500, "message": "Failed to regenerate API key."}
        )

    updated_application, new_api_key = result
    logger.info(f"API key regenerated successfully: application_id={application_id}")

    return {
        "id": updated_application.id,
        "name": updated_application.name,
        "code": updated_application.code,
        "sub_heading": updated_application.sub_heading,
        "description": updated_application.description,
        "base_url": updated_application.base_url,
        "api_key": new_api_key,
        "api_key_prefix": updated_application.api_key_prefix,
        "is_active": updated_application.is_active,
        "created_at": updated_application.created_at
    }