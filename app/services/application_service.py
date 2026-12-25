"""
Application service.
Handles application CRUD operations and API key management.
"""
import secrets
import hashlib
from datetime import datetime, timezone
from typing import Optional, Sequence, Tuple, Dict, Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.application_model import Application
from app.schemas.application_schema import ApplicationCreate, ApplicationUpdate
from app.core.logging import get_logger
from app.utils.role_setup import setup_application_roles_and_users

logger = get_logger(__name__)


class ApplicationService:

    # ─────────────────────────────────────────────────────────────────────────
    # API Key Helpers
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def generate_api_key() -> Tuple[str, str, str]:
        """
        Generate a new API key.
        Returns: (full_api_key, api_key_hash, api_key_prefix)
        """
        # Generate random key: ppms_live_<32 random chars>
        random_part = secrets.token_urlsafe(32)
        full_api_key = f"ppms_live_{random_part}"

        # Hash for storage
        api_key_hash = hashlib.sha256(full_api_key.encode()).hexdigest()

        # Prefix for identification (first 12 chars)
        api_key_prefix = full_api_key[:12]

        return full_api_key, api_key_hash, api_key_prefix

    @staticmethod
    def hash_api_key(api_key: str) -> str:
        """Hash an API key for comparison."""
        return hashlib.sha256(api_key.encode()).hexdigest()

    @staticmethod
    def verify_api_key(api_key: str, stored_hash: str) -> bool:
        """Verify an API key against stored hash."""
        return hashlib.sha256(api_key.encode()).hexdigest() == stored_hash

    # ─────────────────────────────────────────────────────────────────────────
    # CRUD Operations
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def create_application(
            db: AsyncSession,
            data: ApplicationCreate,
            created_by: UUID
    ) -> Tuple[Application, str]:
        """
        Create a new application with API key.
        Returns: (application, full_api_key)
        """
        logger.info(f"Creating new application: name={data.name}, code={data.code}")

        # Generate API key
        full_api_key, api_key_hash, api_key_prefix = ApplicationService.generate_api_key()

        application = Application(
            name=data.name,
            code=data.code.upper(),
            sub_heading=data.sub_heading,
            description=data.description,
            base_url=data.base_url,
            api_key_hash=api_key_hash,
            api_key_prefix=api_key_prefix,
            api_key_created_at=datetime.now(timezone.utc),
            created_by=created_by
        )
        db.add(application)
        await db.commit()
        await db.refresh(application)

        logger.info(f"Application created successfully: id={application.id}, code={application.code}")
        return application, full_api_key

    @staticmethod
    async def create_application_with_setup(
            db: AsyncSession,
            data: ApplicationCreate,
            created_by: UUID
    ) -> Tuple[Application, str, Optional[Dict[str, Any]]]:
        """
        Create a new application with optional auto-setup of roles and users.
        Returns: (application, full_api_key, setup_summary)
        """
        logger.info(f"Creating new application with setup: name={data.name}, code={data.code}, auto_setup={data.auto_setup}")

        # Generate API key
        full_api_key, api_key_hash, api_key_prefix = ApplicationService.generate_api_key()

        application = Application(
            name=data.name,
            code=data.code.upper(),
            sub_heading=data.sub_heading,
            description=data.description,
            base_url=data.base_url,
            api_key_hash=api_key_hash,
            api_key_prefix=api_key_prefix,
            api_key_created_at=datetime.now(timezone.utc),
            created_by=created_by
        )
        db.add(application)
        await db.flush()  # Get application ID without committing

        setup_summary = None

        # Auto-setup if enabled
        if data.auto_setup:
            logger.info(f"Running auto-setup for application: {application.id}")
            setup_summary = await setup_application_roles_and_users(
                db=db,
                application_id=application.id,
                created_by=created_by
            )
            logger.info(f"Auto-setup complete: roles_created={setup_summary['roles_created']}, users_assigned={setup_summary['users_assigned']}")

        await db.commit()
        await db.refresh(application)

        logger.info(f"Application created successfully: id={application.id}, code={application.code}")
        return application, full_api_key, setup_summary

    @staticmethod
    async def get_application_by_id(db: AsyncSession, application_id: UUID) -> Optional[Application]:
        """Get application by ID."""
        logger.debug(f"Fetching application by id: {application_id}")
        result = await db.execute(
            select(Application)
            .options(selectinload(Application.roles))
            .where(Application.id == application_id, Application.is_deleted == False)
        )
        application = result.scalar_one_or_none()
        if not application:
            logger.warning(f"Application not found: id={application_id}")
        return application

    @staticmethod
    async def get_application_by_code(db: AsyncSession, code: str) -> Optional[Application]:
        """Get application by code."""
        result = await db.execute(
            select(Application)
            .options(selectinload(Application.roles))
            .where(Application.code == code.upper(), Application.is_deleted == False)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_application_by_api_key(db: AsyncSession, api_key: str) -> Optional[Application]:
        """Get application by API key."""
        api_key_hash = ApplicationService.hash_api_key(api_key)
        result = await db.execute(
            select(Application)
            .options(selectinload(Application.roles))
            .where(
                Application.api_key_hash == api_key_hash,
                Application.is_active == True,
                Application.is_deleted == False
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_all_applications(
            db: AsyncSession,
            include_inactive: bool = False
    ) -> Sequence[Application]:
        """Get all applications."""
        query = (
            select(Application)
            .where(Application.is_deleted == False)
        )

        if not include_inactive:
            query = query.where(Application.is_active == True)

        query = query.order_by(Application.name)
        result = await db.execute(query)
        return result.scalars().all()

    @staticmethod
    async def update_application(
            db: AsyncSession,
            application_id: UUID,
            data: ApplicationUpdate,
            updated_by: UUID
    ) -> Optional[Application]:
        """Update application."""
        logger.info(f"Updating application: id={application_id}")

        application = await ApplicationService.get_application_by_id(db, application_id)
        if not application:
            logger.warning(f"Cannot update application: Application not found with id={application_id}")
            return None

        update_data = data.model_dump(exclude_unset=True)

        if "code" in update_data and update_data["code"]:
            update_data["code"] = update_data["code"].upper()

        for field, value in update_data.items():
            setattr(application, field, value)

        application.updated_by = updated_by
        await db.commit()
        await db.refresh(application)

        logger.info(f"Application updated successfully: id={application_id}, name={application.name}")
        return application

    @staticmethod
    async def delete_application(db: AsyncSession, application_id: UUID, deleted_by: UUID) -> bool:
        """Soft delete application."""
        logger.info(f"Deleting application: id={application_id}")
        result = await db.execute(
            update(Application)
            .where(Application.id == application_id, Application.is_deleted == False)
            .values(
                is_deleted=True,
                is_active=False,
                updated_by=deleted_by,
                updated_at=datetime.now(timezone.utc)
            )
        )
        await db.commit()

        if result.rowcount > 0:
            logger.info(f"Application deleted successfully: id={application_id}")
        else:
            logger.warning(f"Failed to delete application: id={application_id}")
        return result.rowcount > 0

    @staticmethod
    async def regenerate_api_key(
            db: AsyncSession,
            application_id: UUID,
            updated_by: UUID
    ) -> Optional[Tuple[Application, str]]:
        """
        Regenerate API key for application.
        Returns: (application, new_full_api_key)
        """
        logger.info(f"Regenerating API key for application: id={application_id}")

        application = await ApplicationService.get_application_by_id(db, application_id)
        if not application:
            logger.warning(f"Cannot regenerate API key: Application not found with id={application_id}")
            return None

        # Generate new API key
        full_api_key, api_key_hash, api_key_prefix = ApplicationService.generate_api_key()

        application.api_key_hash = api_key_hash
        application.api_key_prefix = api_key_prefix
        application.api_key_created_at = datetime.now(timezone.utc)
        application.updated_by = updated_by

        await db.commit()
        await db.refresh(application)

        logger.info(f"API key regenerated successfully: id={application_id}")
        return application, full_api_key

    # ─────────────────────────────────────────────────────────────────────────
    # Validation Helpers
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def check_duplicate_name(
            db: AsyncSession,
            name: str,
            exclude_id: Optional[UUID] = None
    ) -> bool:
        """Check if application name already exists."""
        query = select(Application).where(
            Application.name == name,
            Application.is_deleted == False
        )
        if exclude_id:
            query = query.where(Application.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def check_duplicate_code(
            db: AsyncSession,
            code: str,
            exclude_id: Optional[UUID] = None
    ) -> bool:
        """Check if application code already exists."""
        query = select(Application).where(
            Application.code == code.upper(),
            Application.is_deleted == False
        )
        if exclude_id:
            query = query.where(Application.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none() is not None


application_service = ApplicationService()