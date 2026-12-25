from datetime import datetime, timezone
from typing import Optional, Sequence, List
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.practice_model import Practice
from app.models.user_model import User
from app.models.enums import UserRole
from app.schemas.practice_schema import PracticeCreate, PracticeUpdate
from app.core.logging import get_logger

logger = get_logger(__name__)


class PracticeService:

    @staticmethod
    async def create_practice(
        db: AsyncSession,
        data: PracticeCreate,
        practice_head_id: UUID,
        created_by: UUID
    ) -> Practice:
        logger.info(f"Creating new practice: name={data.name}, code={data.code}, head={practice_head_id}")
        practice = Practice(
            name=data.name,
            code=data.code.upper(),
            description=data.description,
            color=data.color,
            practice_head_id=practice_head_id,
            head_assigned_by=created_by,
            created_by=created_by
        )
        db.add(practice)
        await db.flush()
        await db.refresh(practice)
        # Load relationships
        practice = await PracticeService.get_practice_by_id(db, practice.id)
        logger.info(f"Practice created successfully: id={practice.id}, name={practice.name}, head={practice_head_id}")
        return practice

    @staticmethod
    async def get_practice_by_id(db: AsyncSession, practice_id: UUID) -> Optional[Practice]:
        logger.debug(f"Fetching practice by id: {practice_id}")
        result = await db.execute(
            select(Practice)
            .options(
                selectinload(Practice.practice_head),
                selectinload(Practice.head_assigner),
                selectinload(Practice.creator),
            )
            .where(Practice.id == practice_id, Practice.is_deleted == False)  # noqa: E712
        )
        practice = result.scalar_one_or_none()
        if not practice:
            logger.warning(f"Practice not found: id={practice_id}")
        return practice

    @staticmethod
    async def get_practice_by_code(db: AsyncSession, code: str) -> Optional[Practice]:
        result = await db.execute(
            select(Practice)
            .where(Practice.code == code.upper(), Practice.is_deleted == False)  # noqa: E712
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_practice_by_name(db: AsyncSession, name: str) -> Optional[Practice]:
        result = await db.execute(
            select(Practice)
            .where(Practice.name == name, Practice.is_deleted == False)  # noqa: E712
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_all_practices(db: AsyncSession, include_inactive: bool = False) -> Sequence[Practice]:
        query = (
            select(Practice)
            .options(
                selectinload(Practice.practice_head),
                selectinload(Practice.head_assigner),
                selectinload(Practice.creator),
            )
            .where(Practice.is_deleted == False)  # noqa: E712
        )
        if not include_inactive:
            query = query.where(Practice.is_active == True)  # noqa: E712
        query = query.order_by(Practice.name)
        result = await db.execute(query)
        return result.scalars().all()

    @staticmethod
    async def get_practices_by_head(db: AsyncSession, user_id: UUID) -> Sequence[Practice]:
        result = await db.execute(
            select(Practice)
            .options(
                selectinload(Practice.practice_head),
                selectinload(Practice.head_assigner),
                selectinload(Practice.creator),
            )
            .where(
                Practice.practice_head_id == user_id,
                Practice.is_deleted == False,  # noqa: E712
                Practice.is_active == True  # noqa: E712
            )
            .order_by(Practice.name)
        )
        return result.scalars().all()

    @staticmethod
    async def update_practice(
        db: AsyncSession,
        practice_id: UUID,
        data: PracticeUpdate,
        updated_by: UUID
    ) -> Optional[Practice]:
        logger.info(f"Updating practice: id={practice_id}")
        practice = await PracticeService.get_practice_by_id(db, practice_id)
        if not practice:
            logger.warning(f"Cannot update practice: Practice not found with id={practice_id}")
            return None

        update_data = data.model_dump(exclude_unset=True)
        # Remove practice_users from update_data as it's not a Practice model field
        update_data.pop("practice_users", None)

        if "code" in update_data and update_data["code"]:
            update_data["code"] = update_data["code"].upper()

        for field, value in update_data.items():
            setattr(practice, field, value)

        practice.updated_by = updated_by
        await db.flush()
        await db.refresh(practice)
        # Reload with relationships
        practice = await PracticeService.get_practice_by_id(db, practice_id)
        logger.info(f"Practice updated successfully: id={practice_id}, name={practice.name}")
        return practice

    @staticmethod
    async def delete_practice(db: AsyncSession, practice_id: UUID, deleted_by: UUID) -> bool:
        logger.info(f"Deleting practice: id={practice_id}")
        result = await db.execute(
            update(Practice)
            .where(Practice.id == practice_id, Practice.is_deleted == False)  # noqa: E712
            .values(
                is_deleted=True,
                updated_by=deleted_by,
                updated_at=datetime.now(timezone.utc)
            )
        )
        await db.flush()
        if result.rowcount > 0:
            logger.info(f"Practice deleted successfully: id={practice_id}")
        else:
            logger.warning(f"Failed to delete practice: id={practice_id}")
        return result.rowcount > 0

    @staticmethod
    async def assign_practice_head(
        db: AsyncSession,
        practice_id: UUID,
        user_id: UUID,
        assigned_by: UUID
    ) -> Optional[Practice]:
        logger.info(f"Assigning practice head: practice_id={practice_id}, user_id={user_id}, assigned_by={assigned_by}")
        practice = await PracticeService.get_practice_by_id(db, practice_id)
        if not practice:
            logger.warning(f"Cannot assign practice head: Practice not found with id={practice_id}")
            return None

        practice.practice_head_id = user_id
        practice.head_assigned_by = assigned_by
        practice.updated_by = assigned_by
        await db.flush()
        await db.refresh(practice)
        # Reload with relationships
        practice = await PracticeService.get_practice_by_id(db, practice_id)
        logger.info(f"Practice head assigned successfully: practice_id={practice_id}, user_id={user_id}")
        return practice

    @staticmethod
    async def remove_practice_head(db: AsyncSession, practice_id: UUID, updated_by: UUID) -> Optional[Practice]:
        logger.info(f"Removing practice head: practice_id={practice_id}")
        practice = await PracticeService.get_practice_by_id(db, practice_id)
        if not practice:
            logger.warning(f"Cannot remove practice head: Practice not found with id={practice_id}")
            return None

        practice.practice_head_id = None
        practice.head_assigned_by = None
        practice.updated_by = updated_by
        await db.flush()
        await db.refresh(practice)
        # Reload with relationships
        practice = await PracticeService.get_practice_by_id(db, practice_id)
        logger.info(f"Practice head removed successfully: practice_id={practice_id}")
        return practice

    @staticmethod
    async def update_user_role_to_practice_head(db: AsyncSession, user_id: UUID) -> bool:
        logger.info(f"Updating user role to practice head: user_id={user_id}")
        result = await db.execute(
            update(User)
            .where(User.id == user_id, User.is_deleted == False)  # noqa: E712
            .values(user_role=UserRole.PRACTICE_HEAD)
        )
        await db.flush()
        if result.rowcount > 0:
            logger.info(f"User role updated to practice head: user_id={user_id}")
        return result.rowcount > 0

    @staticmethod
    async def check_duplicate_name(db: AsyncSession, name: str, exclude_id: Optional[UUID] = None) -> bool:
        """Check if practice name already exists among active (non-deleted) records."""
        query = select(Practice).where(Practice.name == name, Practice.is_deleted == False)  # noqa: E712
        if exclude_id:
            query = query.where(Practice.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def check_duplicate_code(db: AsyncSession, code: str, exclude_id: Optional[UUID] = None) -> bool:
        """Check if practice code already exists among active (non-deleted) records."""
        query = select(Practice).where(Practice.code == code.upper(), Practice.is_deleted == False)  # noqa: E712
        if exclude_id:
            query = query.where(Practice.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def assign_users_to_practice(
        db: AsyncSession,
        practice_id: UUID,
        user_emails: List[str]
    ) -> int:
        """Assign multiple users to a practice by their emails."""
        logger.info(f"Assigning users to practice: practice_id={practice_id}, emails={user_emails}")

        if not user_emails:
            return 0

        # Normalize emails to lowercase for case-insensitive matching
        normalized_emails = [str(email).lower() for email in user_emails]
        logger.debug(f"Normalized emails: {normalized_emails}")

        # Update users with matching emails (case-insensitive using func.lower)
        from sqlalchemy import func as sql_func
        result = await db.execute(
            update(User)
            .where(
                sql_func.lower(User.email).in_(normalized_emails),
                User.is_deleted == False  # noqa: E712
            )
            .values(practice_id=practice_id)
        )
        await db.flush()

        logger.info(f"Users assigned to practice: practice_id={practice_id}, count={result.rowcount}")
        return result.rowcount

    @staticmethod
    async def clear_practice_users(db: AsyncSession, practice_id: UUID) -> int:
        """Clear practice_id for all users in a practice (set to null)."""
        logger.info(f"Clearing practice users: practice_id={practice_id}")

        result = await db.execute(
            update(User)
            .where(
                User.practice_id == practice_id,
                User.is_deleted == False  # noqa: E712
            )
            .values(practice_id=None)
        )
        await db.flush()

        logger.info(f"Practice users cleared: practice_id={practice_id}, count={result.rowcount}")
        return result.rowcount


practice_service = PracticeService()
