"""
User Application Role service.
Handles user role assignments within applications.
"""
from datetime import datetime, timezone
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import select, update, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.application_model import Application, ApplicationRole, UserApplicationRole
from app.models.user_model import User
from app.core.logging import get_logger

logger = get_logger(__name__)


class UserApplicationRoleService:

    # ─────────────────────────────────────────────────────────────────────────
    # CRUD Operations
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def assign_user_role(
        db: AsyncSession,
        user_id: UUID,
        application_id: UUID,
        application_role_id: UUID,
        assigned_by: UUID
    ) -> UserApplicationRole:
        """Assign a role to user for an application."""
        logger.info(f"Assigning role to user: user_id={user_id}, app_id={application_id}, role_id={application_role_id}")

        assignment = UserApplicationRole(
            user_id=user_id,
            application_id=application_id,
            application_role_id=application_role_id,
            assigned_by=assigned_by,
            assigned_at=datetime.now(timezone.utc),
            is_active=True
        )
        db.add(assignment)
        await db.commit()
        await db.refresh(assignment)

        logger.info(f"Role assigned successfully: id={assignment.id}")
        return assignment

    @staticmethod
    async def get_assignment_by_id(db: AsyncSession, assignment_id: UUID) -> Optional[UserApplicationRole]:
        """Get assignment by ID."""
        result = await db.execute(
            select(UserApplicationRole)
            .options(
                selectinload(UserApplicationRole.user),
                selectinload(UserApplicationRole.application),
                selectinload(UserApplicationRole.application_role),
                selectinload(UserApplicationRole.assigner)
            )
            .where(UserApplicationRole.id == assignment_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_user_role_in_application(
        db: AsyncSession,
        user_id: UUID,
        application_id: UUID,
        include_assigner: bool = False
    ) -> Optional[UserApplicationRole]:
        """Get user's active role assignment in an application."""
        query = (
            select(UserApplicationRole)
            .options(
                selectinload(UserApplicationRole.user),
                selectinload(UserApplicationRole.application),
                selectinload(UserApplicationRole.application_role)
            )
            .where(
                UserApplicationRole.user_id == user_id,
                UserApplicationRole.application_id == application_id,
                UserApplicationRole.is_active == True
            )
        )

        if include_assigner:
            query = query.options(selectinload(UserApplicationRole.assigner))

        result = await db.execute(query)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_users_in_application(
        db: AsyncSession,
        application_id: UUID,
        include_inactive: bool = False,
        search: Optional[str] = None,
        role_id: Optional[UUID] = None,
        page: int = 1,
        page_size: int = 10
    ) -> tuple[Sequence[UserApplicationRole], int]:
        """
        Get user role assignments for an application with pagination, search, and filtering.

        Returns:
            Tuple of (assignments, total_count)
        """
        # Base query
        query = (
            select(UserApplicationRole)
            .options(
                selectinload(UserApplicationRole.user),
                selectinload(UserApplicationRole.application_role),
                selectinload(UserApplicationRole.assigner)
            )
            .where(UserApplicationRole.application_id == application_id)
        )

        # Filter by active status
        if not include_inactive:
            query = query.where(UserApplicationRole.is_active == True)

        # Filter by role
        if role_id:
            query = query.where(UserApplicationRole.application_role_id == role_id)

        # Search by user name or email
        if search:
            search_pattern = f"%{search}%"
            query = query.join(UserApplicationRole.user).where(
                or_(
                    func.lower(User.display_name).like(func.lower(search_pattern)),
                    func.lower(User.email).like(func.lower(search_pattern))
                )
            )

        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await db.execute(count_query)
        total = total_result.scalar()

        # Apply pagination
        offset = (page - 1) * page_size
        query = query.order_by(UserApplicationRole.assigned_at.desc())
        query = query.offset(offset).limit(page_size)

        # Execute query
        result = await db.execute(query)
        assignments = result.scalars().all()

        return assignments, total

    @staticmethod
    async def get_user_applications(
        db: AsyncSession,
        user_id: UUID
    ) -> Sequence[UserApplicationRole]:
        """Get all application role assignments for a user."""
        result = await db.execute(
            select(UserApplicationRole)
            .options(
                selectinload(UserApplicationRole.application),
                selectinload(UserApplicationRole.application_role)
            )
            .where(
                UserApplicationRole.user_id == user_id,
                UserApplicationRole.is_active == True
            )
            .order_by(UserApplicationRole.assigned_at.desc())
        )
        return result.scalars().all()

    @staticmethod
    async def update_user_role(
        db: AsyncSession,
        user_id: UUID,
        application_id: UUID,
        new_role_id: UUID,
        updated_by: UUID
    ) -> Optional[UserApplicationRole]:
        """Update user's role in an application."""
        logger.info(f"Updating user role: user_id={user_id}, app_id={application_id}, new_role_id={new_role_id}")

        assignment = await UserApplicationRoleService.get_user_role_in_application(db, user_id, application_id)
        if not assignment:
            logger.warning(f"Cannot update: No active assignment found for user_id={user_id}, app_id={application_id}")
            return None

        assignment.application_role_id = new_role_id
        assignment.assigned_by = updated_by
        assignment.assigned_at = datetime.now(timezone.utc)
        assignment.updated_at = datetime.now(timezone.utc)

        await db.commit()
        await db.refresh(assignment)

        logger.info(f"User role updated successfully: id={assignment.id}")
        return assignment

    @staticmethod
    async def remove_user_from_application(
        db: AsyncSession,
        user_id: UUID,
        application_id: UUID
    ) -> bool:
        """Remove user's role assignment from application (soft delete)."""
        logger.info(f"Removing user from application: user_id={user_id}, app_id={application_id}")

        result = await db.execute(
            update(UserApplicationRole)
            .where(
                UserApplicationRole.user_id == user_id,
                UserApplicationRole.application_id == application_id,
                UserApplicationRole.is_active == True
            )
            .values(
                is_active=False,
                updated_at=datetime.now(timezone.utc)
            )
        )
        await db.commit()

        if result.rowcount > 0:
            logger.info(f"User removed from application successfully: user_id={user_id}, app_id={application_id}")
        else:
            logger.warning(f"Failed to remove user from application: user_id={user_id}, app_id={application_id}")
        return result.rowcount > 0

    # ─────────────────────────────────────────────────────────────────────────
    # Helper Methods
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def check_user_already_assigned(
        db: AsyncSession,
        user_id: UUID,
        application_id: UUID
    ) -> bool:
        """Check if user already has an active role in application."""
        result = await db.execute(
            select(UserApplicationRole)
            .where(
                UserApplicationRole.user_id == user_id,
                UserApplicationRole.application_id == application_id,
                UserApplicationRole.is_active == True
            )
        )
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def assign_default_role(
        db: AsyncSession,
        user_id: UUID,
        application_id: UUID,
        default_role: ApplicationRole
    ) -> UserApplicationRole:
        """Assign default role to user for an application."""
        logger.info(f"Assigning default role to user: user_id={user_id}, app_id={application_id}, role={default_role.role_code}")

        assignment = UserApplicationRole(
            user_id=user_id,
            application_id=application_id,
            application_role_id=default_role.id,
            assigned_by=None,  # System assigned
            assigned_at=datetime.now(timezone.utc),
            is_active=True
        )
        db.add(assignment)
        await db.commit()
        await db.refresh(assignment)

        logger.info(f"Default role assigned successfully: id={assignment.id}")
        return assignment


user_application_role_service = UserApplicationRoleService()