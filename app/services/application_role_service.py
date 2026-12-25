"""
Application Role service.
Handles CRUD operations for application roles.
"""
from datetime import datetime, timezone
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.application_model import Application, ApplicationRole
from app.schemas.application_role_schema import ApplicationRoleCreate, ApplicationRoleUpdate
from app.core.logging import get_logger

logger = get_logger(__name__)


class ApplicationRoleService:

    # ─────────────────────────────────────────────────────────────────────────
    # CRUD Operations
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def create_role(
        db: AsyncSession,
        application_id: UUID,
        data: ApplicationRoleCreate,
        created_by: UUID
    ) -> Optional[ApplicationRole]:
        """Create a new role for application."""
        logger.info(f"Creating role for application: app_id={application_id}, role_name={data.role_name}")

        # If this role is default, unset other default roles
        if data.is_default:
            await ApplicationRoleService.unset_default_role(db, application_id)

        role = ApplicationRole(
            application_id=application_id,
            role_name=data.role_name,
            role_code=data.role_code.upper(),
            description=data.description,
            is_default=data.is_default,
            created_by=created_by
        )
        db.add(role)
        await db.commit()
        await db.refresh(role)

        logger.info(f"Role created successfully: id={role.id}, role_code={role.role_code}")
        return role

    @staticmethod
    async def get_role_by_id(db: AsyncSession, role_id: UUID) -> Optional[ApplicationRole]:
        """Get role by ID."""
        logger.debug(f"Fetching role by id: {role_id}")
        result = await db.execute(
            select(ApplicationRole)
            .options(selectinload(ApplicationRole.application))
            .where(ApplicationRole.id == role_id, ApplicationRole.is_deleted == False)
        )
        role = result.scalar_one_or_none()
        if not role:
            logger.warning(f"Role not found: id={role_id}")
        return role

    @staticmethod
    async def get_role_by_code(
        db: AsyncSession,
        application_id: UUID,
        role_code: str
    ) -> Optional[ApplicationRole]:
        """Get role by application ID and role code."""
        result = await db.execute(
            select(ApplicationRole)
            .where(
                ApplicationRole.application_id == application_id,
                ApplicationRole.role_code == role_code.upper(),
                ApplicationRole.is_deleted == False
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_roles_by_application(
        db: AsyncSession,
        application_id: UUID,
        include_inactive: bool = False
    ) -> Sequence[ApplicationRole]:
        """Get all roles for an application."""
        query = (
            select(ApplicationRole)
            .where(
                ApplicationRole.application_id == application_id,
                ApplicationRole.is_deleted == False
            )
        )

        if not include_inactive:
            query = query.where(ApplicationRole.is_active == True)

        query = query.order_by(ApplicationRole.role_name)
        result = await db.execute(query)
        return result.scalars().all()

    @staticmethod
    async def get_default_role(db: AsyncSession, application_id: UUID) -> Optional[ApplicationRole]:
        """Get default role for an application."""
        result = await db.execute(
            select(ApplicationRole)
            .where(
                ApplicationRole.application_id == application_id,
                ApplicationRole.is_default == True,
                ApplicationRole.is_active == True,
                ApplicationRole.is_deleted == False
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def update_role(
        db: AsyncSession,
        role_id: UUID,
        data: ApplicationRoleUpdate,
        updated_by: UUID
    ) -> Optional[ApplicationRole]:
        """Update role."""
        logger.info(f"Updating role: id={role_id}")

        role = await ApplicationRoleService.get_role_by_id(db, role_id)
        if not role:
            logger.warning(f"Cannot update role: Role not found with id={role_id}")
            return None

        update_data = data.model_dump(exclude_unset=True)

        # If setting this role as default, unset other default roles
        if update_data.get("is_default") == True:
            await ApplicationRoleService.unset_default_role(db, role.application_id)

        if "role_code" in update_data and update_data["role_code"]:
            update_data["role_code"] = update_data["role_code"].upper()

        for field, value in update_data.items():
            setattr(role, field, value)

        role.updated_by = updated_by
        await db.commit()
        await db.refresh(role)

        logger.info(f"Role updated successfully: id={role_id}, role_code={role.role_code}")
        return role

    @staticmethod
    async def delete_role(db: AsyncSession, role_id: UUID, deleted_by: UUID) -> bool:
        """Soft delete role."""
        logger.info(f"Deleting role: id={role_id}")
        result = await db.execute(
            update(ApplicationRole)
            .where(ApplicationRole.id == role_id, ApplicationRole.is_deleted == False)
            .values(
                is_deleted=True,
                is_active=False,
                is_default=False,
                updated_by=deleted_by,
                updated_at=datetime.now(timezone.utc)
            )
        )
        await db.commit()

        if result.rowcount > 0:
            logger.info(f"Role deleted successfully: id={role_id}")
        else:
            logger.warning(f"Failed to delete role: id={role_id}")
        return result.rowcount > 0

    # ─────────────────────────────────────────────────────────────────────────
    # Helper Methods
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def unset_default_role(db: AsyncSession, application_id: UUID) -> None:
        """Unset default flag for all roles in an application."""
        await db.execute(
            update(ApplicationRole)
            .where(
                ApplicationRole.application_id == application_id,
                ApplicationRole.is_default == True
            )
            .values(is_default=False)
        )
        await db.commit()

    @staticmethod
    async def check_duplicate_code(
        db: AsyncSession,
        application_id: UUID,
        role_code: str,
        exclude_id: Optional[UUID] = None
    ) -> bool:
        """Check if role code already exists for application."""
        query = select(ApplicationRole).where(
            ApplicationRole.application_id == application_id,
            ApplicationRole.role_code == role_code.upper(),
            ApplicationRole.is_deleted == False
        )
        if exclude_id:
            query = query.where(ApplicationRole.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def check_duplicate_name(
        db: AsyncSession,
        application_id: UUID,
        role_name: str,
        exclude_id: Optional[UUID] = None
    ) -> bool:
        """Check if role name already exists for application."""
        query = select(ApplicationRole).where(
            ApplicationRole.application_id == application_id,
            ApplicationRole.role_name == role_name,
            ApplicationRole.is_deleted == False
        )
        if exclude_id:
            query = query.where(ApplicationRole.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none() is not None


application_role_service = ApplicationRoleService()