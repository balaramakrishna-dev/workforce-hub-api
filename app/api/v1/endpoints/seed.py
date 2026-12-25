"""
Seed endpoint for bulk assigning application roles based on job title.
No authentication required - use for initial setup only.
"""
from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.logging import get_logger
from app.models.user_model import User
from app.models.application_model import Application, ApplicationRole, UserApplicationRole
from app.utils.role_setup import get_role_code_for_job_title

logger = get_logger(__name__)

router = APIRouter(prefix="/seed", tags=["Seed"])


class SeedAssignRolesRequest(BaseModel):
    application_id: UUID


class UserRoleAssignment(BaseModel):
    user_id: UUID
    email: Optional[str]
    display_name: str
    job_title: Optional[str]
    assigned_role_code: str
    assigned_role_name: str
    status: str  # "assigned", "skipped", "error"
    message: Optional[str] = None


@router.post("/assign-roles")
async def seed_assign_roles(
    data: SeedAssignRolesRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Assign application roles to all users based on their job title.
    No authentication required.
    
    This endpoint:
    1. Gets all active users
    2. Maps each user's job_title to a role_code
    3. Finds the matching role in application_roles
    4. Creates entry in user_application_roles (skips if already exists)
    """
    logger.info(f"Seed assign roles request: application_id={data.application_id}")

    # ─────────────────────────────────────────────────────────────────────────
    # Validate Application
    # ─────────────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(Application)
        .where(Application.id == data.application_id, Application.is_deleted == False)
    )
    application = result.scalar_one_or_none()

    if not application:
        logger.warning(f"Seed failed: Application not found with id={data.application_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Get Application Roles
    # ─────────────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(ApplicationRole)
        .where(
            ApplicationRole.application_id == data.application_id,
            ApplicationRole.is_active == True,
            ApplicationRole.is_deleted == False
        )
    )
    app_roles = result.scalars().all()

    if not app_roles:
        logger.warning(f"Seed failed: No roles found for application")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "No roles configured for this application."}
        )

    # Create role code to role mapping
    role_map = {role.role_code: role for role in app_roles}
    logger.info(f"Available roles: {list(role_map.keys())}")

    # Get default role as fallback
    default_role = next((r for r in app_roles if r.is_default), None)
    if not default_role:
        default_role = next((r for r in app_roles if r.role_code == "EMPLOYEE"), None)
    if not default_role:
        default_role = app_roles[0]  # Use first role as last resort

    # ─────────────────────────────────────────────────────────────────────────
    # Get All Active Users
    # ─────────────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(User)
        .where(User.is_active == True, User.is_deleted == False)
        .order_by(User.display_name)
    )
    users = result.scalars().all()

    if not users:
        logger.warning("Seed failed: No active users found")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "No active users found."}
        )

    logger.info(f"Found {len(users)} active users")

    # ─────────────────────────────────────────────────────────────────────────
    # Get Existing Assignments
    # ─────────────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(UserApplicationRole.user_id)
        .where(
            UserApplicationRole.application_id == data.application_id,
            UserApplicationRole.is_active == True
        )
    )
    existing_user_ids = set(row[0] for row in result.fetchall())
    logger.info(f"Found {len(existing_user_ids)} users already assigned")

    # ─────────────────────────────────────────────────────────────────────────
    # Assign Roles
    # ─────────────────────────────────────────────────────────────────────────
    assignments = []
    assigned_count = 0
    skipped_count = 0

    for user in users:
        # Check if already assigned
        if user.id in existing_user_ids:
            assignments.append({
                "user_id": str(user.id),
                "email": user.email,
                "display_name": user.display_name,
                "job_title": user.job_title,
                "assigned_role_code": None,
                "assigned_role_name": None,
                "status": "skipped",
                "message": "Already has role in this application"
            })
            skipped_count += 1
            continue

        # Get role code based on job title
        role_code = get_role_code_for_job_title(user.job_title)

        # Find role in application
        role = role_map.get(role_code)
        if not role:
            # Use default role if mapped role not found
            role = default_role
            logger.debug(f"Role '{role_code}' not found, using default '{role.role_code}' for user {user.email}")

        # Create assignment
        assignment = UserApplicationRole(
            user_id=user.id,
            application_id=data.application_id,
            application_role_id=role.id,
            assigned_by=None,  # System assigned
            is_active=True
        )
        db.add(assignment)

        assignments.append({
            "user_id": str(user.id),
            "email": user.email,
            "display_name": user.display_name,
            "job_title": user.job_title,
            "assigned_role_code": role.role_code,
            "assigned_role_name": role.role_name,
            "status": "assigned",
            "message": f"Mapped from job title: {user.job_title or 'None'}"
        })
        assigned_count += 1

    await db.commit()

    logger.info(f"Seed completed: assigned={assigned_count}, skipped={skipped_count}")

    return {
        "message": f"Role assignment completed for application '{application.name}'",
        "application_id": str(data.application_id),
        "application_name": application.name,
        "summary": {
            "total_users": len(users),
            "assigned": assigned_count,
            "skipped": skipped_count
        },
        "assignments": assignments
    }


@router.get("/users-preview/{application_id}")
async def preview_user_role_assignments(
    application_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """
    Preview what roles would be assigned to users without actually assigning.
    No authentication required.
    """
    logger.info(f"Preview user role assignments: application_id={application_id}")

    # ─────────────────────────────────────────────────────────────────────────
    # Validate Application
    # ─────────────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(Application)
        .where(Application.id == application_id, Application.is_deleted == False)
    )
    application = result.scalar_one_or_none()

    if not application:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Application not found."}
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Get Application Roles
    # ─────────────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(ApplicationRole)
        .where(
            ApplicationRole.application_id == application_id,
            ApplicationRole.is_active == True,
            ApplicationRole.is_deleted == False
        )
    )
    app_roles = result.scalars().all()

    role_map = {role.role_code: role for role in app_roles}

    # Get default role
    default_role = next((r for r in app_roles if r.is_default), None)
    if not default_role:
        default_role = next((r for r in app_roles if r.role_code == "EMPLOYEE"), None)
    if not default_role and app_roles:
        default_role = app_roles[0]

    # ─────────────────────────────────────────────────────────────────────────
    # Get All Active Users
    # ─────────────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(User)
        .where(User.is_active == True, User.is_deleted == False)
        .order_by(User.display_name)
    )
    users = result.scalars().all()

    # ─────────────────────────────────────────────────────────────────────────
    # Get Existing Assignments
    # ─────────────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(UserApplicationRole.user_id)
        .where(
            UserApplicationRole.application_id == application_id,
            UserApplicationRole.is_active == True
        )
    )
    existing_user_ids = set(row[0] for row in result.fetchall())

    # ─────────────────────────────────────────────────────────────────────────
    # Preview Assignments
    # ─────────────────────────────────────────────────────────────────────────
    preview = []
    role_summary = {}

    for user in users:
        already_assigned = user.id in existing_user_ids

        role_code = get_role_code_for_job_title(user.job_title)
        role = role_map.get(role_code, default_role)

        if role:
            role_name = role.role_name
            final_role_code = role.role_code
        else:
            role_name = "No Role"
            final_role_code = "NONE"

        preview.append({
            "user_id": str(user.id),
            "email": user.email,
            "display_name": user.display_name,
            "job_title": user.job_title,
            "mapped_role_code": role_code,
            "final_role_code": final_role_code,
            "final_role_name": role_name,
            "already_assigned": already_assigned
        })

        # Count by role
        if not already_assigned:
            role_summary[final_role_code] = role_summary.get(final_role_code, 0) + 1

    return {
        "application_id": str(application_id),
        "application_name": application.name,
        "available_roles": [{"role_code": r.role_code, "role_name": r.role_name} for r in app_roles],
        "summary": {
            "total_users": len(users),
            "already_assigned": len(existing_user_ids),
            "to_be_assigned": len(users) - len(existing_user_ids),
            "by_role": role_summary
        },
        "users": preview
    }