"""
Project management endpoints.
Handles CRUD operations for projects.
"""
from typing import List, Optional, Union
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import get_current_user, require_super_admin
from app.core.logging import get_logger
from app.models.user_model import User
from app.models.enums import UserRole, ProjectStatus, ProjectPriority
from app.schemas.project_schema import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    ProjectListResponse,
    ProjectDropdownResponse,
    ProjectMemberInfo,
)
from app.services.project_service import project_service
from app.services.client_service import client_service
from app.services.user_service import user_service

logger = get_logger(__name__)

router = APIRouter(prefix="/projects", tags=["Projects"])

# Constants for error messages
MSG_PROJECT_NOT_FOUND = "Project not found."
MSG_CLIENT_NOT_FOUND = "Client not found."
MSG_DELIVERY_MANAGER_NOT_FOUND = "Delivery manager not found."
MSG_DELIVERY_MANAGER_INACTIVE = "Cannot assign inactive user as delivery manager."
MSG_PROJECT_MANAGER_NOT_FOUND = "Project manager not found."
MSG_PROJECT_MANAGER_INACTIVE = "Cannot assign inactive user as project manager."
MSG_TECHNICAL_MANAGER_NOT_FOUND = "Technical manager not found."
MSG_TECHNICAL_MANAGER_INACTIVE = "Cannot assign inactive user as technical manager."


# ─────────────────────────────────────────────────────────────────────────────
# Helper Functions
# ─────────────────────────────────────────────────────────────────────────────

def format_project_response(project) -> dict:
    """Format project for response with nested data."""
    # Format members
    members = [
        ProjectMemberInfo(
            id=pm.id,
            user_id=pm.user_id,
            user_email=pm.user.email if pm.user else None,
            user_display_name=pm.user.display_name if pm.user else None,
            role=pm.role.value,
            allocation_type=pm.allocation_type.value,
            substitute_user_id=pm.substitute_user_id,
            substitute_user_name=pm.substitute_user.display_name if pm.substitute_user else None,
            assigned_at=pm.assigned_at
        )
        for pm in project.members if pm.is_active
    ]

    return {
        "id": project.id,
        "name": project.name,
        "code": project.code,
        "description": project.description,
        "client_id": project.client_id,
        "client": {
            "id": project.client.id,
            "name": project.client.name,
            "location": project.client.location
        } if project.client else None,
        "delivery_manager_id": project.delivery_manager_id,
        "delivery_manager": {
            "id": project.delivery_manager.id,
            "email": project.delivery_manager.email,
            "display_name": project.delivery_manager.display_name
        } if project.delivery_manager else None,
        "project_manager_id": project.project_manager_id,
        "project_manager": {
            "id": project.project_manager.id,
            "email": project.project_manager.email,
            "display_name": project.project_manager.display_name
        } if project.project_manager else None,
        "technical_manager_id": project.technical_manager_id,
        "technical_manager": {
            "id": project.technical_manager.id,
            "email": project.technical_manager.email,
            "display_name": project.technical_manager.display_name
        } if project.technical_manager else None,
        "status": project.status.value,
        "priority": project.priority.value,
        "billing_type": project.billing_type.value,
        "start_date": project.start_date,
        "end_date": project.end_date,
        "is_active": project.is_active,
        "members": members,
        "created_by": project.created_by,
        "creator": {
            "id": project.creator.id,
            "email": project.creator.email,
            "display_name": project.creator.display_name
        } if project.creator else None,
        "created_at": project.created_at,
        "updated_at": project.updated_at
    }


def check_project_view_access(current_user: User, project) -> bool:
    """Check if user has permission to view a project."""
    if current_user.user_role in [UserRole.SUPER_ADMIN, UserRole.ADMIN]:
        return True
    # Check if user is a member
    for pm in project.members:
        if pm.is_active and pm.user_id == current_user.id:
            return True
    return False


def check_project_modify_access(current_user: User, project) -> bool:
    """Check if user has permission to modify a project."""
    if current_user.user_role in [UserRole.SUPER_ADMIN, UserRole.ADMIN]:
        return True
    return project.project_manager_id == current_user.id


def validate_status(status_value: str) -> bool:
    """Validate project status value."""
    try:
        ProjectStatus(status_value)
        return True
    except ValueError:
        return False


def validate_priority(priority_value: str) -> bool:
    """Validate project priority value."""
    try:
        ProjectPriority(priority_value)
        return True
    except ValueError:
        return False


async def validate_project_manager(db: AsyncSession, user_id: UUID) -> tuple[bool, str | None]:
    """Validate project manager exists and is active. Returns (is_valid, error_message)."""
    pm = await user_service.get_user_by_id(db, user_id)
    if not pm:
        return False, MSG_PROJECT_MANAGER_NOT_FOUND
    if not pm.is_active:
        return False, MSG_PROJECT_MANAGER_INACTIVE
    return True, None


async def validate_delivery_manager(db: AsyncSession, user_id: UUID) -> tuple[bool, str | None]:
    """Validate delivery manager exists and is active. Returns (is_valid, error_message)."""
    dm = await user_service.get_user_by_id(db, user_id)
    if not dm:
        return False, MSG_DELIVERY_MANAGER_NOT_FOUND
    if not dm.is_active:
        return False, MSG_DELIVERY_MANAGER_INACTIVE
    return True, None


async def validate_technical_manager(db: AsyncSession, user_id: UUID) -> tuple[bool, str | None]:
    """Validate technical manager exists and is active. Returns (is_valid, error_message)."""
    tm = await user_service.get_user_by_id(db, user_id)
    if not tm:
        return False, MSG_TECHNICAL_MANAGER_NOT_FOUND
    if not tm.is_active:
        return False, MSG_TECHNICAL_MANAGER_INACTIVE
    return True, None


async def validate_client(db: AsyncSession, client_id: UUID) -> tuple[bool, str | None]:
    """Validate client exists. Returns (is_valid, error_message)."""
    client = await client_service.get_client_by_id(db, client_id)
    if not client:
        return False, MSG_CLIENT_NOT_FOUND
    return True, None


async def validate_create_project_data(db: AsyncSession, data: ProjectCreate) -> tuple[str | None, int]:
    """Validate project creation data. Returns (error_message, status_code) or (None, 0) if valid."""
    # Validate delivery manager
    is_valid, error = await validate_delivery_manager(db, data.delivery_manager_id)
    if not is_valid:
        return error, status.HTTP_404_NOT_FOUND if "not found" in error.lower() else status.HTTP_400_BAD_REQUEST

    # Validate client if provided
    if data.client_id:
        is_valid, error = await validate_client(db, data.client_id)
        if not is_valid:
            return error, status.HTTP_404_NOT_FOUND

    # Validate project manager if provided
    if data.project_manager_id:
        is_valid, error = await validate_project_manager(db, data.project_manager_id)
        if not is_valid:
            return error, status.HTTP_404_NOT_FOUND if "not found" in error.lower() else status.HTTP_400_BAD_REQUEST

    # Validate technical manager if provided
    if data.technical_manager_id:
        is_valid, error = await validate_technical_manager(db, data.technical_manager_id)
        if not is_valid:
            return error, status.HTTP_404_NOT_FOUND if "not found" in error.lower() else status.HTTP_400_BAD_REQUEST

    # Check duplicate name
    if await project_service.check_duplicate_name(db, data.name):
        return f"A project with the name '{data.name}' already exists.", status.HTTP_400_BAD_REQUEST

    # Check duplicate code
    if await project_service.check_duplicate_code(db, data.code):
        return f"A project with the code '{data.code.upper()}' already exists.", status.HTTP_400_BAD_REQUEST

    # Validate status
    if data.status and not validate_status(data.status):
        return f"Invalid status. Valid values: {[s.value for s in ProjectStatus]}", status.HTTP_400_BAD_REQUEST

    # Validate priority
    if data.priority and not validate_priority(data.priority):
        return f"Invalid priority. Valid values: {[p.value for p in ProjectPriority]}", status.HTTP_400_BAD_REQUEST

    return None, 0


def format_project_list_response(project) -> dict:
    """Format project for list response."""
    # Count active members
    member_count = sum(1 for m in project.members if m.is_active)

    return {
        "id": project.id,
        "name": project.name,
        "code": project.code,
        "client_name": project.client.name if project.client else None,
        "delivery_manager_name": project.delivery_manager.display_name if project.delivery_manager else None,
        "project_manager_name": project.project_manager.display_name if project.project_manager else None,
        "technical_manager_name": project.technical_manager.display_name if project.technical_manager else None,
        "status": project.status.value,
        "priority": project.priority.value,
        "billing_type": project.billing_type.value,
        "start_date": project.start_date,
        "end_date": project.end_date,
        "member_count": member_count,
        "is_active": project.is_active,
        "created_at": project.created_at
    }


async def validate_update_project_data(
    db: AsyncSession,
    data: ProjectUpdate,
    project_id: UUID
) -> tuple[str | None, int]:
    """Validate project update data. Returns (error_message, status_code) or (None, 0) if valid."""
    # Validate client if provided
    if data.client_id:
        is_valid, error = await validate_client(db, data.client_id)
        if not is_valid:
            return error, status.HTTP_404_NOT_FOUND

    # Validate delivery manager if provided
    if data.delivery_manager_id:
        is_valid, error = await validate_delivery_manager(db, data.delivery_manager_id)
        if not is_valid:
            return error, status.HTTP_404_NOT_FOUND if "not found" in error.lower() else status.HTTP_400_BAD_REQUEST

    # Validate project manager if provided
    if data.project_manager_id:
        is_valid, error = await validate_project_manager(db, data.project_manager_id)
        if not is_valid:
            return error, status.HTTP_404_NOT_FOUND if "not found" in error.lower() else status.HTTP_400_BAD_REQUEST

    # Validate technical manager if provided
    if data.technical_manager_id:
        is_valid, error = await validate_technical_manager(db, data.technical_manager_id)
        if not is_valid:
            return error, status.HTTP_404_NOT_FOUND if "not found" in error.lower() else status.HTTP_400_BAD_REQUEST

    # Check duplicate name
    if data.name and await project_service.check_duplicate_name(db, data.name, project_id):
        return f"A project with the name '{data.name}' already exists.", status.HTTP_400_BAD_REQUEST

    # Check duplicate code
    if data.code and await project_service.check_duplicate_code(db, data.code, project_id):
        return f"A project with the code '{data.code.upper()}' already exists.", status.HTTP_400_BAD_REQUEST

    # Validate status
    if data.status and not validate_status(data.status):
        return f"Invalid status. Valid values: {[s.value for s in ProjectStatus]}", status.HTTP_400_BAD_REQUEST

    # Validate priority
    if data.priority and not validate_priority(data.priority):
        return f"Invalid priority. Valid values: {[p.value for p in ProjectPriority]}", status.HTTP_400_BAD_REQUEST

    return None, 0


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.post("", status_code=status.HTTP_201_CREATED, response_model=ProjectResponse)
async def create_project(
    data: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Create a new project.

    Access: SUPER_ADMIN, ADMIN, PRACTICE_HEAD (for their practice)
    """
    logger.info(f"Create project request: name={data.name}, code={data.code}, by={current_user.id}")

    # Check access
    if current_user.user_role not in [UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.PRACTICE_HEAD]:
        logger.warning(f"Create project denied: User {current_user.id} has insufficient permissions")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "You don't have permission to create projects."}
        )

    # Validate all project data
    error_msg, error_status = await validate_create_project_data(db, data)
    if error_msg:
        logger.warning(f"Create project failed: {error_msg}")
        return JSONResponse(
            status_code=error_status,
            content={"code": error_status, "message": error_msg}
        )

    project = await project_service.create_project(
        db=db,
        data=data,
        created_by=current_user.id
    )

    logger.info(f"Project created successfully: id={project.id}, code={project.code}")
    return format_project_response(project)


@router.get("", response_model=List[ProjectListResponse])
async def list_projects(
    include_inactive: bool = Query(False, description="Include inactive projects"),
    include_archived: bool = Query(False, description="Include archived projects"),
    status: Optional[str] = Query(None, description="Filter by status"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    client_id: Optional[UUID] = Query(None, description="Filter by client"),
    delivery_manager_id: Optional[UUID] = Query(None, description="Filter by delivery manager"),
    search: Optional[str] = Query(None, description="Search by name, code, or description"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    List projects.

    Access:
    - SUPER_ADMIN, ADMIN: All projects
    - Others: Projects they are a member of
    """
    logger.debug(f"List projects request: by={current_user.id}, role={current_user.user_role}")

    # Validate status filter
    if status:
        try:
            ProjectStatus(status)
        except ValueError:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": f"Invalid status. Valid values: {[s.value for s in ProjectStatus]}"}
            )

    # Validate priority filter
    if priority:
        try:
            ProjectPriority(priority)
        except ValueError:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": f"Invalid priority. Valid values: {[p.value for p in ProjectPriority]}"}
            )

    # Get projects based on user role
    if current_user.user_role in [UserRole.SUPER_ADMIN, UserRole.ADMIN]:
        projects = await project_service.get_all_projects(
            db=db,
            include_inactive=include_inactive,
            include_archived=include_archived,
            status=status,
            priority=priority,
            client_id=client_id,
            delivery_manager_id=delivery_manager_id,
            search=search
        )
    else:
        projects = await project_service.get_projects_by_user(
            db=db,
            user_id=current_user.id,
            include_inactive=include_inactive
        )

    return [format_project_list_response(project) for project in projects]


@router.get("/dropdown", response_model=List[ProjectDropdownResponse])
async def get_projects_dropdown(
    delivery_manager_id: Optional[UUID] = Query(None, description="Filter by delivery manager"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get active projects for dropdown selection.
    """
    logger.debug(f"Get projects dropdown request: by={current_user.id}")

    if delivery_manager_id:
        projects = await project_service.get_all_projects(
            db, include_inactive=False, delivery_manager_id=delivery_manager_id
        )
    else:
        projects = await project_service.get_all_projects(db, include_inactive=False)

    return [{"id": p.id, "name": p.name, "code": p.code} for p in projects]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get project by ID.
    
    Access:
    - SUPER_ADMIN, ADMIN: Any project
    - PRACTICE_HEAD: Projects in their practice
    - Others: Projects they are a member of
    """
    logger.debug(f"Get project request: project_id={project_id}, by={current_user.id}")

    project = await project_service.get_project_by_id(db, project_id)

    if not project:
        logger.warning(f"Project not found: id={project_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_PROJECT_NOT_FOUND}
        )

    # Check access
    if not check_project_view_access(current_user, project):
        logger.warning(f"Get project denied: User {current_user.id} has no access to project {project_id}")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "You don't have access to this project."}
        )

    return format_project_response(project)


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: UUID,
    data: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update project.
    
    Access: SUPER_ADMIN, ADMIN, Project Manager
    """
    logger.info(f"Update project request: project_id={project_id}, by={current_user.id}")

    project = await project_service.get_project_by_id(db, project_id)

    if not project:
        logger.warning(f"Update failed: Project not found with id={project_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_PROJECT_NOT_FOUND}
        )

    # Check access
    if not check_project_modify_access(current_user, project):
        logger.warning(f"Update project denied: User {current_user.id} has no permission")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "You don't have permission to update this project."}
        )

    # Validate update data
    error_msg, error_status = await validate_update_project_data(db, data, project_id)
    if error_msg:
        logger.warning(f"Update failed: {error_msg}")
        return JSONResponse(
            status_code=error_status,
            content={"code": error_status, "message": error_msg}
        )

    updated_project = await project_service.update_project(db, project_id, data, current_user.id)
    logger.info(f"Project updated successfully: id={project_id}")

    return format_project_response(updated_project)


@router.delete("/{project_id}")
async def delete_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Delete project (soft delete).
    
    Access: SUPER_ADMIN only
    """
    logger.info(f"Delete project request: project_id={project_id}, by={current_user.id}")

    project = await project_service.get_project_by_id(db, project_id)

    if not project:
        logger.warning(f"Delete failed: Project not found with id={project_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_PROJECT_NOT_FOUND}
        )

    await project_service.delete_project(db, project_id, current_user.id)
    logger.info(f"Project deleted successfully: id={project_id}")

    return {"message": "Project deleted successfully"}