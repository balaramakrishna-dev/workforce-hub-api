from datetime import datetime, timezone
from typing import Optional, List
from uuid import UUID

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.user_model import User
from app.models.enums import UserRole
from app.schemas.user_schema import UserUpdate
from app.core.logging import get_logger

logger = get_logger(__name__)


class UserService:

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: UUID) -> Optional[User]:
        result = await db.execute(
            select(User)
            .options(selectinload(User.practice))
            .where(User.id == user_id, User.is_deleted == False)  # noqa: E712
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
        result = await db.execute(
            select(User).where(User.email == email, User.is_deleted == False)  # noqa: E712
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _build_user_query(
        include_inactive: bool = False,
        role_filter: Optional[UserRole] = None,
        search: Optional[str] = None
    ):
        """Build base query with filters for users."""
        query = select(User).where(User.is_deleted == False)  # noqa: E712

        if not include_inactive:
            query = query.where(User.is_active == True)  # noqa: E712

        if role_filter:
            query = query.where(User.user_role == role_filter)

        if search:
            search_term = f"%{search}%"
            query = query.where(
                (User.display_name.ilike(search_term)) |
                (User.email.ilike(search_term)) |
                (User.user_principal_name.ilike(search_term)) |
                (User.job_title.ilike(search_term))
            )

        return query

    @staticmethod
    async def get_all_users(
        db: AsyncSession,
        include_inactive: bool = False,
        role_filter: Optional[UserRole] = None,
        search: Optional[str] = None
    ) -> List[User]:
        """Get all users without pagination (for search operations)."""
        logger.info(f"Fetching all users: include_inactive={include_inactive}, role={role_filter}, search={search}")
        query = UserService._build_user_query(include_inactive, role_filter, search)
        query = query.options(selectinload(User.practice)).order_by(User.display_name)
        result = await db.execute(query)
        users = result.scalars().all()
        logger.info(f"Found {len(users)} users")
        return users

    @staticmethod
    async def get_users_paginated(
        db: AsyncSession,
        page: int = 1,
        page_size: int = 10,
        include_inactive: bool = False,
        role_filter: Optional[UserRole] = None,
        search: Optional[str] = None
    ) -> dict:
        """Get users with pagination."""
        logger.info(f"Fetching users paginated: page={page}, page_size={page_size}, "
                   f"include_inactive={include_inactive}, role={role_filter}, search={search}")

        # Build base query
        base_query = UserService._build_user_query(include_inactive, role_filter, search)

        # Get total count
        count_query = select(func.count()).select_from(base_query.subquery())
        total_result = await db.execute(count_query)
        total_count = total_result.scalar()

        # Calculate pagination
        total_pages = (total_count + page_size - 1) // page_size if total_count > 0 else 0
        offset = (page - 1) * page_size

        # Get paginated results
        query = base_query.options(selectinload(User.practice)).order_by(User.display_name).offset(offset).limit(page_size)
        result = await db.execute(query)
        users = result.scalars().all()

        logger.info(f"Found {len(users)} users (page {page}/{total_pages}, total: {total_count})")

        return {
            "users": users,
            "page": page,
            "page_size": page_size,
            "total_count": total_count,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1
        }

    @staticmethod
    async def get_users_by_role(db: AsyncSession, role: UserRole) -> List[User]:
        logger.info(f"Fetching users by role: {role}")
        result = await db.execute(
            select(User)
            .where(User.user_role == role, User.is_active == True, User.is_deleted == False)  # noqa: E712
            .order_by(User.display_name)
        )
        return result.scalars().all()

    @staticmethod
    async def update_user(db: AsyncSession, user_id: UUID, data: UserUpdate) -> Optional[User]:
        logger.info(f"Updating user: id={user_id}")
        user = await UserService.get_user_by_id(db, user_id)
        if not user:
            logger.warning(f"User not found for update: id={user_id}")
            return None

        update_data = data.model_dump(exclude_unset=True)

        for field, value in update_data.items():
            setattr(user, field, value)

        await db.flush()
        await db.refresh(user)
        logger.info(f"User updated successfully: id={user_id}")
        return user

    @staticmethod
    async def update_user_role(db: AsyncSession, user_id: UUID, new_role: UserRole) -> Optional[User]:
        logger.info(f"Updating user role: id={user_id}, new_role={new_role}")
        user = await UserService.get_user_by_id(db, user_id)
        if not user:
            logger.warning(f"User not found for role update: id={user_id}")
            return None

        user.user_role = new_role
        await db.flush()
        await db.refresh(user)
        logger.info(f"User role updated successfully: id={user_id}, role={new_role}")
        return user

    @staticmethod
    async def update_user_status(db: AsyncSession, user_id: UUID, is_active: bool) -> Optional[User]:
        logger.info(f"Updating user status: id={user_id}, is_active={is_active}")
        user = await UserService.get_user_by_id(db, user_id)
        if not user:
            logger.warning(f"User not found for status update: id={user_id}")
            return None

        user.is_active = is_active
        await db.flush()
        await db.refresh(user)
        logger.info(f"User status updated successfully: id={user_id}, is_active={is_active}")
        return user

    @staticmethod
    async def delete_user(db: AsyncSession, user_id: UUID) -> bool:
        logger.info(f"Deleting user (soft delete): id={user_id}")
        result = await db.execute(
            update(User)
            .where(User.id == user_id, User.is_deleted == False)  # noqa: E712
            .values(is_deleted=True, is_active=False, updated_at=datetime.now(timezone.utc))
        )
        await db.flush()
        if result.rowcount > 0:
            logger.info(f"User deleted successfully: id={user_id}")
        else:
            logger.warning(f"Failed to delete user: id={user_id}")
        return result.rowcount > 0

    @staticmethod
    async def get_user_count(db: AsyncSession, include_inactive: bool = False) -> int:
        query = select(func.count(User.id)).where(User.is_deleted == False)  # noqa: E712
        if not include_inactive:
            query = query.where(User.is_active == True)  # noqa: E712
        result = await db.execute(query)
        return result.scalar()

    @staticmethod
    async def get_users_for_dropdown(db: AsyncSession) -> List[User]:
        """Get active users for dropdown selection (e.g., assign practice head)"""
        result = await db.execute(
            select(User)
            .where(User.is_active == True, User.is_deleted == False)  # noqa: E712
            .order_by(User.display_name)
        )
        return result.scalars().all()

    @staticmethod
    async def create_user_with_email_and_role(
        db: AsyncSession,
        email: str,
        role: UserRole
    ) -> User:
        """
        Create a pre-created user with email and role.
        Profile will be synced when user logs in with Microsoft.
        """
        logger.info(f"Creating pre-created user: email={email}, role={role}")

        user = User(
            email=email.lower(),
            user_principal_name=email.lower(),
            display_name=email.split('@')[0],  # Temporary display name from email
            user_role=role,
            is_active=True,
            is_profile_synced=False  # Will be synced on first Microsoft login
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        logger.info(f"Pre-created user created: id={user.id}, email={email}, role={role}")
        return user

    @staticmethod
    async def get_unassigned_users_paginated(
        db: AsyncSession,
        page: int = 1,
        page_size: int = 10,
        search: Optional[str] = None
    ) -> dict:
        """Get users without practice assignment (practice_id is null) with pagination."""
        logger.info(f"Fetching unassigned users: page={page}, page_size={page_size}, search={search}")

        # Build base query for unassigned users
        query = (
            select(User)
            .where(
                User.is_deleted == False,  # noqa: E712
                User.is_active == True,  # noqa: E712
                User.practice_id.is_(None)
            )
        )

        if search:
            search_term = f"%{search}%"
            query = query.where(
                (User.display_name.ilike(search_term)) |
                (User.email.ilike(search_term)) |
                (User.user_principal_name.ilike(search_term)) |
                (User.job_title.ilike(search_term))
            )

        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await db.execute(count_query)
        total_count = total_result.scalar()

        # Calculate pagination
        total_pages = (total_count + page_size - 1) // page_size if total_count > 0 else 0
        offset = (page - 1) * page_size

        # Get paginated results
        query = query.options(selectinload(User.practice)).order_by(User.display_name).offset(offset).limit(page_size)
        result = await db.execute(query)
        users = result.scalars().all()

        logger.info(f"Found {len(users)} unassigned users (page {page}/{total_pages}, total: {total_count})")

        return {
            "users": users,
            "page": page,
            "page_size": page_size,
            "total_count": total_count,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1
        }


user_service = UserService()