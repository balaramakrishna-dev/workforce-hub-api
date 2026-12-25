"""
Shared role setup utilities.
Contains default roles configuration and job title to role mapping.
Used by both application creation (auto-setup) and seed endpoint (manual setup).
"""
from datetime import datetime, timezone
from typing import Optional, Dict, List, Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.application_model import ApplicationRole, UserApplicationRole
from app.models.user_model import User
from app.core.logging import get_logger

logger = get_logger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Default Roles Configuration
# ─────────────────────────────────────────────────────────────────────────────

DEFAULT_APPLICATION_ROLES = [
    {
        "role_name": "Super Admin",
        "role_code": "SUPER_ADMIN",
        "description": "Full system access with all administrative privileges",
        "is_default": False
    },
    {
        "role_name": "Admin",
        "role_code": "ADMIN",
        "description": "Administrative access with management capabilities",
        "is_default": False
    },
    {
        "role_name": "Technical Manager",
        "role_code": "TECHNICAL_MANAGER",
        "description": "Technical management and oversight responsibilities",
        "is_default": False
    },
    {
        "role_name": "Technical Lead",
        "role_code": "TECHNICAL_LEAD",
        "description": "Team leadership and technical guidance",
        "is_default": False
    },
    {
        "role_name": "Employee",
        "role_code": "EMPLOYEE",
        "description": "Standard employee access",
        "is_default": True
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# Job Title to Role Mapping
# ─────────────────────────────────────────────────────────────────────────────

def get_role_code_for_job_title(job_title: Optional[str]) -> str:
    """
    Map job title to role code.
    Returns role_code based on job title pattern matching.

    Role codes:
    - SUPER_ADMIN: Vice President, Director
    - ADMIN: Delivery Head
    - TECHNICAL_MANAGER: Architects, Technical Managers
    - TECHNICAL_LEAD: Technical Leads, Lead Consultants
    - EMPLOYEE: Default for all others
    """
    if not job_title:
        return "EMPLOYEE"

    job_title_lower = job_title.lower().strip()

    # SUPER_ADMIN level - Vice President, Director
    if any(pattern in job_title_lower for pattern in ["vice president", "director"]):
        return "SUPER_ADMIN"

    # ADMIN level - Delivery Head
    if "delivery head" in job_title_lower:
        return "ADMIN"

    # TECHNICAL_MANAGER level - Architects, Technical Managers
    if any(pattern in job_title_lower for pattern in [
        "enterprise architect",
        "senior architect",
        "architect",
        "senior technical manager",
        "technical manager"
    ]):
        return "TECHNICAL_MANAGER"

    # TECHNICAL_LEAD level - Technical Leads, Lead Consultants
    if any(pattern in job_title_lower for pattern in [
        "technical lead",
        "lead programmer analyst",
        "senior lead consultant"
    ]):
        return "TECHNICAL_LEAD"

    # Default - Employee
    return "EMPLOYEE"


# ─────────────────────────────────────────────────────────────────────────────
# Create Default Roles
# ─────────────────────────────────────────────────────────────────────────────

async def create_default_roles(
    db: AsyncSession,
    application_id: UUID,
    created_by: Optional[UUID] = None
) -> List[ApplicationRole]:
    """
    Create default roles for an application.

    Args:
        db: Database session
        application_id: Application ID to create roles for
        created_by: User ID who created the roles (optional)

    Returns:
        List of created ApplicationRole objects
    """
    logger.info(f"Creating default roles for application: {application_id}")

    created_roles = []

    for role_config in DEFAULT_APPLICATION_ROLES:
        role = ApplicationRole(
            application_id=application_id,
            role_name=role_config["role_name"],
            role_code=role_config["role_code"],
            description=role_config["description"],
            is_default=role_config["is_default"],
            is_active=True,
            created_by=created_by
        )
        db.add(role)
        created_roles.append(role)
        logger.debug(f"Created role: {role_config['role_code']}")

    await db.flush()  # Flush to get IDs without committing

    logger.info(f"Created {len(created_roles)} default roles for application: {application_id}")
    return created_roles


# ─────────────────────────────────────────────────────────────────────────────
# Assign Users to Application
# ─────────────────────────────────────────────────────────────────────────────

async def assign_users_by_job_title(
    db: AsyncSession,
    application_id: UUID,
    roles: List[ApplicationRole],
    assigned_by: Optional[UUID] = None
) -> Dict[str, Any]:
    """
    Assign all active users to an application based on their job titles.

    Args:
        db: Database session
        application_id: Application ID to assign users to
        roles: List of ApplicationRole objects for this application
        assigned_by: User ID who is assigning (optional, None for system)

    Returns:
        Dictionary with assignment summary
    """
    logger.info(f"Assigning users to application: {application_id}")

    # Create role code to role mapping
    role_map = {role.role_code: role for role in roles}

    # Get default role as fallback
    default_role = next((r for r in roles if r.is_default), None)
    if not default_role:
        default_role = role_map.get("EMPLOYEE")
    if not default_role and roles:
        default_role = roles[0]

    # Get all active users
    result = await db.execute(
        select(User)
        .where(User.is_active == True, User.is_deleted == False)
        .order_by(User.display_name)
    )
    users = result.scalars().all()

    if not users:
        logger.warning("No active users found to assign")
        return {
            "total_users": 0,
            "assigned": 0,
            "skipped": 0,
            "by_role": {}
        }

    logger.info(f"Found {len(users)} active users")

    # Get existing assignments for this application
    result = await db.execute(
        select(UserApplicationRole.user_id)
        .where(
            UserApplicationRole.application_id == application_id,
            UserApplicationRole.is_active == True
        )
    )
    existing_user_ids = set(row[0] for row in result.fetchall())
    logger.info(f"Found {len(existing_user_ids)} users already assigned")

    # Track assignments
    assigned_count = 0
    skipped_count = 0
    by_role: Dict[str, int] = {}

    for user in users:
        # Skip if already assigned
        if user.id in existing_user_ids:
            skipped_count += 1
            continue

        # Get role code based on job title
        role_code = get_role_code_for_job_title(user.job_title)

        # Find role in application (fallback to default)
        role = role_map.get(role_code, default_role)

        if not role:
            logger.warning(f"No role found for user {user.email}, skipping")
            skipped_count += 1
            continue

        # Create assignment
        assignment = UserApplicationRole(
            user_id=user.id,
            application_id=application_id,
            application_role_id=role.id,
            assigned_by=assigned_by,
            assigned_at=datetime.now(timezone.utc),
            is_active=True
        )
        db.add(assignment)

        # Track counts
        assigned_count += 1
        by_role[role.role_code] = by_role.get(role.role_code, 0) + 1

    await db.flush()  # Flush to persist without committing

    logger.info(f"Assignment complete: assigned={assigned_count}, skipped={skipped_count}")

    return {
        "total_users": len(users),
        "assigned": assigned_count,
        "skipped": skipped_count,
        "by_role": by_role
    }


# ─────────────────────────────────────────────────────────────────────────────
# Full Application Setup
# ─────────────────────────────────────────────────────────────────────────────

async def setup_application_roles_and_users(
    db: AsyncSession,
    application_id: UUID,
    created_by: Optional[UUID] = None
) -> Dict[str, Any]:
    """
    Complete setup: create default roles and assign all users.

    Args:
        db: Database session
        application_id: Application ID to setup
        created_by: User ID who initiated the setup

    Returns:
        Dictionary with complete setup summary
    """
    logger.info(f"Starting full application setup: {application_id}")

    # Step 1: Create default roles
    roles = await create_default_roles(db, application_id, created_by)

    # Step 2: Assign users based on job titles
    assignment_summary = await assign_users_by_job_title(
        db=db,
        application_id=application_id,
        roles=roles,
        assigned_by=created_by
    )

    logger.info(f"Full application setup complete: {application_id}")

    return {
        "roles_created": len(roles),
        "users_assigned": assignment_summary["assigned"],
        "users_skipped": assignment_summary["skipped"],
        "total_users": assignment_summary["total_users"],
        "by_role": assignment_summary["by_role"]
    }
