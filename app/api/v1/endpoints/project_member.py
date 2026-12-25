"""
Project Member management endpoints.
Handles adding/removing members from projects.
"""
from typing import List, Union
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import get_current_user, require_super_admin
from app.core.logging import get_logger
from app.models.user_model import User
from app.models.enums import UserRole, ProjectMemberRole, MemberAllocationType
from app.schemas.project_member_schema import (
    ProjectMemberAdd,
    ProjectMemberBulkAdd,
    ProjectMemberUpdate,
    ProjectMemberResponse,
    ProjectMemberListResponse,
    ProjectMemberHistoryResponse,
    ProjectMemberHistoryListResponse,
)
from app.services.project_service import project_service
from app.services.project_member_service import project_member_service
from app.services.user_service import user_service

logger = get_logger(__name__)

router = APIRouter(prefix="/projects/{project_id}/members", tags=["Project Members"])

# Constants for error messages
MSG_PROJECT_NOT_FOUND = "Project not found."
MSG_MEMBER_NOT_FOUND = "Member not found in this project."
MSG_NO_PERMISSION_ADD = "You don't have permission to add members to this project."
MSG_NO_PERMISSION_UPDATE = "You don't have permission to update members in this project."
MSG_NO_PERMISSION_REMOVE = "You don't have permission to remove members from this project."

def format_project_member_response(pm) -> dict:
    """Format project member for response."""
    return {
        "id": pm.id,
        "project_id": pm.project_id,
        "user_id": pm.user_id,
        "user_email": pm.user.email if pm.user else None,
        "user_display_name": pm.user.display_name if pm.user else None,
        "user_job_title": pm.user.job_title if pm.user else None,
        "role": pm.role.value,
        "allocation_type": pm.allocation_type.value,
        "substitute_user_id": pm.substitute_user_id,
        "substitute_user_name": pm.substitute_user.display_name if pm.substitute_user else None,
        "assigned_by": pm.assigned_by,
        "assigned_by_name": pm.assigner.display_name if pm.assigner else None,
        "assigned_at": pm.assigned_at,
        "start_date": pm.start_date,
        "end_date": pm.end_date,
        "is_active": pm.is_active
    }


def format_history_response(h) -> dict:
    """Format member history entry for response."""
    return {
        "id": h.id,
        "project_id": h.project_id,
        "user_id": h.user_id,
        "user_display_name": h.user.display_name if h.user else None,
        "action": h.action.value,
        "old_role": h.old_role,
        "new_role": h.new_role,
        "old_allocation_type": h.old_allocation_type,
        "new_allocation_type": h.new_allocation_type,
        "start_date": h.start_date,
        "end_date": h.end_date,
        "performed_by": h.performed_by,
        "performed_by_name": h.performer.display_name if h.performer else None,
        "performed_at": h.performed_at,
        "notes": h.notes
    }


def check_project_modify_access(current_user: User, project) -> bool:
    """Check if user has permission to modify project members."""
    if current_user.user_role in [UserRole.SUPER_ADMIN, UserRole.ADMIN]:
        return True
    return project.project_manager_id == current_user.id


def validate_role(role: str) -> str | None:
    """Validate role value. Returns error message or None if valid."""
    try:
        ProjectMemberRole(role)
        return None
    except ValueError:
        return f"Invalid role. Valid values: {[r.value for r in ProjectMemberRole]}"


def validate_allocation_type(allocation_type: str) -> str | None:
    """Validate allocation_type value. Returns error message or None if valid."""
    try:
        MemberAllocationType(allocation_type)
        return None
    except ValueError:
        return f"Invalid allocation_type. Valid values: {[a.value for a in MemberAllocationType]}"


async def validate_substitute_user(db: AsyncSession, substitute_user_id: UUID) -> str | None:
    """Validate substitute user exists and is active. Returns error message or None if valid."""
    substitute = await user_service.get_user_by_id(db, substitute_user_id)
    if not substitute:
        return "Substitute user not found."
    if not substitute.is_active:
        return "Substitute user is inactive."
    return None


async def validate_member_data(db: AsyncSession, member_data, index: int) -> str | None:
    """Validate a single member data entry. Returns error message or None if valid."""
    user = await user_service.get_user_by_id(db, member_data.user_id)
    if not user:
        return f"Member {index}: User not found"
    if not user.is_active:
        return f"Member {index}: User '{user.display_name}' is inactive"

    role_error = validate_role(member_data.role)
    if role_error:
        return f"Member {index}: {role_error}"

    alloc_error = validate_allocation_type(member_data.allocation_type)
    if alloc_error:
        return f"Member {index}: {alloc_error}"

    # Validate substitute_user_id for contract_buffer
    if member_data.allocation_type == "contract_buffer":
        if not member_data.substitute_user_id:
            return f"Member {index}: substitute_user_id is required for contract_buffer allocation"
        sub_error = await validate_substitute_user(db, member_data.substitute_user_id)
        if sub_error:
            return f"Member {index}: {sub_error}"
    return None


async def get_already_added_user_names(db: AsyncSession, user_ids: List[UUID]) -> List[str]:
    """Get display names for a list of user IDs."""
    names = []
    for uid in user_ids:
        user = await user_service.get_user_by_id(db, uid)
        if user:
            names.append(user.display_name)
    return names


@router.post("", status_code=status.HTTP_201_CREATED)
async def add_members_to_project(
    project_id: UUID,
    data: ProjectMemberBulkAdd,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Add member(s) to a project.
    Supports single member or bulk add.

    Single member:
    {
      "user_id": "uuid",
      "role": "project_member"
    }

    Multiple members:
    {
      "members": [
        {"user_id": "uuid1", "role": "project_lead"},
        {"user_id": "uuid2", "role": "project_member"}
      ]
    }

    Access: SUPER_ADMIN, ADMIN, Project Manager
    """
    logger.info(f"Add members to project request: project_id={project_id}, count={len(data.members)}, by={current_user.id}")

    # Get project
    project = await project_service.get_project_by_id(db, project_id)
    if not project:
        logger.warning(f"Add members failed: Project not found with id={project_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_PROJECT_NOT_FOUND}
        )

    # Check access
    if not check_project_modify_access(current_user, project):
        logger.warning(f"Add members denied: User {current_user.id} has no permission")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": MSG_NO_PERMISSION_ADD}
        )

    user_ids = [m.user_id for m in data.members]

    # Check for duplicate user_ids in request
    if len(user_ids) != len(set(user_ids)):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Duplicate user IDs in request."}
        )

    # Check which users already exist as members
    already_added = await project_member_service.check_members_already_added(db, project_id, user_ids)
    if already_added:
        already_added_users = await get_already_added_user_names(db, already_added)
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"Users already members of this project: {', '.join(already_added_users)}"}
        )

    # Validate each member
    errors = []
    for i, member_data in enumerate(data.members):
        error = await validate_member_data(db, member_data, i + 1)
        if error:
            errors.append(error)

    if errors:
        logger.warning(f"Add members failed: Validation errors - {errors}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Validation failed", "errors": errors}
        )

    # Add all members
    added_members = await project_member_service.add_members_bulk(
        db=db,
        project_id=project_id,
        members=data.members,
        assigned_by=current_user.id
    )

    logger.info(f"Members added to project successfully: count={len(added_members)}")

    result = [format_project_member_response(m) for m in added_members]

    # Return single object if single member, list if multiple
    if len(result) == 1:
        return result[0]
    return result


@router.get("", response_model=List[ProjectMemberListResponse])
async def list_project_members(
    project_id: UUID,
    include_inactive: bool = Query(False, description="Include inactive members"),
    role: str = Query(None, description="Filter by role"),
    allocation_type: str = Query(None, description="Filter by allocation type"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    List all members of a project.
    """
    logger.debug(f"List project members request: project_id={project_id}, by={current_user.id}")

    # Check project exists
    project = await project_service.get_project_by_id(db, project_id)
    if not project:
        logger.warning(f"List members failed: Project not found with id={project_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_PROJECT_NOT_FOUND}
        )

    # Validate role filter
    if role:
        role_error = validate_role(role)
        if role_error:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": role_error}
            )

    # Validate allocation_type filter
    if allocation_type:
        alloc_error = validate_allocation_type(allocation_type)
        if alloc_error:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": alloc_error}
            )

    members = await project_member_service.get_members_by_project(db, project_id, include_inactive, role, allocation_type)

    return [
        {
            "id": pm.id,
            "user_id": pm.user_id,
            "user_email": pm.user.email if pm.user else None,
            "user_display_name": pm.user.display_name if pm.user else None,
            "user_job_title": pm.user.job_title if pm.user else None,
            "role": pm.role.value,
            "allocation_type": pm.allocation_type.value,
            "substitute_user_id": pm.substitute_user_id,
            "substitute_user_name": pm.substitute_user.display_name if pm.substitute_user else None,
            "assigned_at": pm.assigned_at,
            "start_date": pm.start_date,
            "end_date": pm.end_date,
            "is_active": pm.is_active
        }
        for pm in members
    ]


@router.get("/history", response_model=ProjectMemberHistoryListResponse)
async def get_member_history(
    project_id: UUID,
    user_id: UUID = Query(None, description="Filter by user ID"),
    action: str = Query(None, description="Filter by action type"),
    limit: int = Query(50, ge=1, le=100, description="Number of records to return"),
    offset: int = Query(0, ge=0, description="Number of records to skip"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get member history for a project.

    Access: All authenticated users
    """
    logger.debug(f"Get member history request: project_id={project_id}, by={current_user.id}")

    # Check project exists
    project = await project_service.get_project_by_id(db, project_id)
    if not project:
        logger.warning(f"Get history failed: Project not found with id={project_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_PROJECT_NOT_FOUND}
        )

    history, total = await project_member_service.get_member_history(
        db=db,
        project_id=project_id,
        user_id=user_id,
        action=action,
        limit=limit,
        offset=offset
    )

    return {
        "history": [format_history_response(h) for h in history],
        "total": total
    }


@router.get("/{user_id}")
async def get_project_member(
    project_id: UUID,
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get a specific member's details in a project.
    """
    logger.debug(f"Get project member request: project_id={project_id}, user_id={user_id}, by={current_user.id}")

    # Check project exists
    project = await project_service.get_project_by_id(db, project_id)
    if not project:
        logger.warning(f"Get member failed: Project not found with id={project_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_PROJECT_NOT_FOUND}
        )

    member = await project_member_service.get_project_member(db, project_id, user_id)
    if not member:
        logger.warning("Get member failed: Member not found")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_MEMBER_NOT_FOUND}
        )

    return format_project_member_response(member)


async def validate_update_data(db: AsyncSession, data: ProjectMemberUpdate) -> tuple[str | None, int]:
    """Validate update data. Returns (error_message, status_code) or (None, 0) if valid."""
    # Validate role if provided
    if data.role:
        role_error = validate_role(data.role)
        if role_error:
            return role_error, status.HTTP_400_BAD_REQUEST

    # Validate allocation_type if provided
    if data.allocation_type:
        alloc_error = validate_allocation_type(data.allocation_type)
        if alloc_error:
            return alloc_error, status.HTTP_400_BAD_REQUEST
        # Validate substitute_user_id for contract_buffer
        if data.allocation_type == "contract_buffer" and not data.substitute_user_id:
            return "substitute_user_id is required for contract_buffer allocation", status.HTTP_400_BAD_REQUEST

    # Validate substitute_user_id if provided
    if data.substitute_user_id:
        sub_error = await validate_substitute_user(db, data.substitute_user_id)
        if sub_error:
            return sub_error, status.HTTP_400_BAD_REQUEST

    return None, 0


@router.put("/{user_id}")
async def update_member(
    project_id: UUID,
    user_id: UUID,
    data: ProjectMemberUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update a member's role and/or allocation in a project.

    Access: SUPER_ADMIN, ADMIN, Project Manager
    """
    logger.info(f"Update member request: project_id={project_id}, user_id={user_id}, by={current_user.id}")

    # Get project
    project = await project_service.get_project_by_id(db, project_id)
    if not project:
        logger.warning(f"Update member failed: Project not found with id={project_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_PROJECT_NOT_FOUND}
        )

    # Check access
    if not check_project_modify_access(current_user, project):
        logger.warning(f"Update member denied: User {current_user.id} has no permission")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": MSG_NO_PERMISSION_UPDATE}
        )

    # Check member exists
    member = await project_member_service.get_project_member(db, project_id, user_id)
    if not member:
        logger.warning("Update member failed: Member not found")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_MEMBER_NOT_FOUND}
        )

    # Validate update data
    error_msg, error_status = await validate_update_data(db, data)
    if error_msg:
        return JSONResponse(
            status_code=error_status,
            content={"code": error_status, "message": error_msg}
        )

    updated_member = await project_member_service.update_member(
        db=db,
        project_id=project_id,
        user_id=user_id,
        updated_by=current_user.id,
        new_role=data.role,
        new_allocation_type=data.allocation_type,
        new_substitute_user_id=data.substitute_user_id
    )

    logger.info("Member updated successfully")
    return format_project_member_response(updated_member)


@router.delete("/{user_id}")
async def remove_member_from_project(
    project_id: UUID,
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Remove a member from a project.

    Access: SUPER_ADMIN, ADMIN, Project Manager
    """
    logger.info(f"Remove member request: project_id={project_id}, user_id={user_id}, by={current_user.id}")

    # Get project
    project = await project_service.get_project_by_id(db, project_id)
    if not project:
        logger.warning(f"Remove member failed: Project not found with id={project_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_PROJECT_NOT_FOUND}
        )

    # Check access
    if not check_project_modify_access(current_user, project):
        logger.warning(f"Remove member denied: User {current_user.id} has no permission")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": MSG_NO_PERMISSION_REMOVE}
        )

    # Check member exists
    member = await project_member_service.get_project_member(db, project_id, user_id)
    if not member:
        logger.warning("Remove member failed: Member not found")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": MSG_MEMBER_NOT_FOUND}
        )

    # If removing someone who holds a manager role, clear that field on the project
    fields_to_clear = []
    if project.project_manager_id == user_id:
        project.project_manager_id = None
        fields_to_clear.append("project_manager_id")
    if project.technical_manager_id == user_id:
        project.technical_manager_id = None
        fields_to_clear.append("technical_manager_id")

    if fields_to_clear:
        logger.info(f"Clearing manager fields on project: {fields_to_clear}")
        await db.commit()

    await project_member_service.remove_member_from_project(db, project_id, user_id, removed_by=current_user.id)

    logger.info("Member removed from project successfully")
    return {"message": "Member removed from project successfully"}