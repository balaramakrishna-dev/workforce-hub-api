from datetime import datetime, timezone
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.user_model import User, UserSession
from app.models.enums import UserRole, SessionStatus
from app.schemas.auth_schema import MicrosoftUserProfile
from app.core.security import create_access_token, create_refresh_token, hash_token
from app.core.constants import SessionRevokeReason
from app.core.logging import get_logger

logger = get_logger(__name__)


class AuthService:
    """Service class for authentication and session management"""

    @staticmethod
    async def get_user_by_microsoft_id_include_deleted(db: AsyncSession, microsoft_id: str) -> Optional[User]:
        """Get user by Microsoft ID including deleted users."""
        result = await db.execute(
            select(User).where(User.microsoft_id == microsoft_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def create_user_with_role(db: AsyncSession, profile: MicrosoftUserProfile, role: UserRole) -> User:
        """Create new user with specific role from invitation."""
        user = User(
            microsoft_id=profile.id,
            email=profile.mail,
            user_principal_name=profile.userPrincipalName,
            display_name=profile.displayName,
            given_name=profile.givenName,
            surname=profile.surname,
            job_title=profile.jobTitle,
            mobile_phone=profile.mobilePhone,
            office_location=profile.officeLocation,
            preferred_language=profile.preferredLanguage,
            user_role=role,
            is_active=True,
            profile_synced_at=datetime.now(timezone.utc)
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user

    @staticmethod
    async def get_user_by_microsoft_id(db: AsyncSession, microsoft_id: str) -> Optional[User]:
        """Get user by Microsoft ID"""
        logger.debug(f"Looking up user by Microsoft ID: {microsoft_id[:8]}...")
        result = await db.execute(
            select(User).where(
                User.microsoft_id == microsoft_id,
                User.is_deleted == False  # noqa: E712
            )
        )
        user = result.scalar_one_or_none()
        if user:
            logger.debug(f"User found: id={user.id}, email={user.email}")
        else:
            logger.debug(f"No user found with Microsoft ID: {microsoft_id[:8]}...")
        return user

    @staticmethod
    async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
        """Get user by email (case-insensitive)"""
        logger.debug(f"Looking up user by email: {email}")
        result = await db.execute(
            select(User).where(
                User.email == email.lower(),
                User.is_deleted == False  # noqa: E712
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def sync_microsoft_profile(
        db: AsyncSession,
        user: User,
        profile: MicrosoftUserProfile
    ) -> User:
        """
        Sync Microsoft profile data to a pre-created user.
        Used when a pre-created user logs in for the first time.
        """
        logger.info(f"Syncing Microsoft profile for pre-created user: user_id={user.id}")

        business_phone = None
        if profile.businessPhones:
            business_phone = profile.businessPhones[0] if profile.businessPhones else None

        user.microsoft_id = profile.id
        user.email = profile.mail or user.email
        user.user_principal_name = profile.userPrincipalName
        user.display_name = profile.displayName
        user.given_name = profile.givenName
        user.surname = profile.surname
        user.job_title = profile.jobTitle
        user.mobile_phone = profile.mobilePhone
        user.office_location = profile.officeLocation
        user.preferred_language = profile.preferredLanguage
        user.business_phone = business_phone
        user.profile_synced_at = datetime.now(timezone.utc)
        user.is_profile_synced = True

        await db.flush()
        await db.refresh(user)
        logger.info(f"Microsoft profile synced for user: user_id={user.id}, microsoft_id={profile.id}")
        return user

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: UUID) -> Optional[User]:
        """Get user by ID"""
        logger.debug(f"Looking up user by ID: {user_id}")
        result = await db.execute(
            select(User)
            .options(selectinload(User.practice))
            .where(
                User.id == user_id,
                User.is_deleted == False  # noqa: E712
            )
        )
        user = result.scalar_one_or_none()
        if not user:
            logger.warning(f"User not found: id={user_id}")
        return user

    @staticmethod
    async def create_user_from_microsoft_profile(
        db: AsyncSession,
        profile: MicrosoftUserProfile
    ) -> User:
        """Create a new user from Microsoft profile data"""
        logger.info(f"Creating new user from Microsoft profile: email={profile.mail}")
        # Handle businessPhones - take first phone or None
        business_phone = None
        if profile.businessPhones:
            business_phone = profile.businessPhones[0] if profile.businessPhones else None

        user = User(
            microsoft_id=profile.id,
            email=profile.mail,
            user_principal_name=profile.userPrincipalName,
            display_name=profile.displayName,
            given_name=profile.givenName,
            surname=profile.surname,
            job_title=profile.jobTitle,
            mobile_phone=profile.mobilePhone,
            office_location=profile.officeLocation,
            preferred_language=profile.preferredLanguage,
            business_phone=business_phone,
            user_role=UserRole.EMPLOYEE,
            is_active=True,
            profile_synced_at=datetime.now(timezone.utc)
        )
        db.add(user)
        await db.flush()
        await db.refresh(user)
        logger.info(f"User created successfully: id={user.id}, email={user.email}")
        return user

    @staticmethod
    async def update_user_profile_from_microsoft(
        db: AsyncSession,
        user: User,
        profile: MicrosoftUserProfile
    ) -> User:
        """Update user profile from Microsoft data"""
        logger.info(f"Updating user profile from Microsoft: user_id={user.id}")
        business_phone = None
        if profile.businessPhones:
            business_phone = profile.businessPhones[0] if profile.businessPhones else None

        user.email = profile.mail
        user.display_name = profile.displayName
        user.given_name = profile.givenName
        user.surname = profile.surname
        user.job_title = profile.jobTitle
        user.mobile_phone = profile.mobilePhone
        user.office_location = profile.officeLocation
        user.preferred_language = profile.preferredLanguage
        user.business_phone = business_phone
        user.profile_synced_at = datetime.now(timezone.utc)

        await db.flush()
        await db.refresh(user)
        logger.info(f"User profile updated successfully: user_id={user.id}")
        return user

    @staticmethod
    async def update_user_login(db: AsyncSession, user: User) -> User:
        """Update a user's last login timestamp and increment login count"""
        logger.info(f"User login: user_id={user.id}, email={user.email}, login_count={user.login_count + 1}")
        user.last_login_at = datetime.now(timezone.utc)
        user.login_count += 1
        await db.flush()
        await db.refresh(user)
        return user

    @staticmethod
    async def create_session(
        db: AsyncSession,
        user: User,
        device_type: Optional[str] = None,
        device_name: Optional[str] = None,
        browser: Optional[str] = None,
        os: Optional[str] = None,
        ip_address: Optional[str] = None
    ) -> tuple[str, str]:
        """
        Create a new session for the user.
        Returns (access_token, refresh_token)
        """
        logger.info(f"Creating session for user: user_id={user.id}, ip={ip_address}")
        access_token = create_access_token(
            user_id=str(user.id),
            email=user.email or user.user_principal_name,
            role=user.user_role.value
        )

        refresh_token, refresh_token_hash, expires_at = create_refresh_token(str(user.id))

        session = UserSession(
            user_id=user.id,
            refresh_token_hash=refresh_token_hash,
            status=SessionStatus.ACTIVE,
            expires_at=expires_at,
            device_type=device_type,
            device_name=device_name,
            browser=browser,
            os=os,
            ip_address=ip_address
        )
        db.add(session)
        await db.flush()
        logger.info(f"Session created successfully: user_id={user.id}, session_id={session.id}")

        return access_token, refresh_token

    @staticmethod
    async def refresh_session(
        db: AsyncSession,
        refresh_token: str
    ) -> Optional[tuple[str, str, User]]:
        """
        Refresh a session using a refresh token.
        Returns (new_access_token, new_refresh_token, user) or None if invalid
        """
        logger.debug("Attempting to refresh session")
        token_hash = hash_token(refresh_token)

        result = await db.execute(
            select(UserSession).where(
                UserSession.refresh_token_hash == token_hash,
                UserSession.status == SessionStatus.ACTIVE,
                UserSession.expires_at > datetime.now(timezone.utc)
            )
        )
        session = result.scalar_one_or_none()

        if not session:
            logger.warning("Session refresh failed: Invalid or expired refresh token")
            return None

        user = await AuthService.get_user_by_id(db, session.user_id)
        if not user or not user.is_active:
            logger.warning(f"Session refresh failed: User not found or inactive, user_id={session.user_id}")
            return None

        # Revoke old session
        session.status = SessionStatus.REVOKED
        session.revoked_at = datetime.now(timezone.utc)
        session.revoked_reason = SessionRevokeReason.TOKEN_REFRESH

        # Create new session with same device info
        access_token, new_refresh_token = await AuthService.create_session(
            db=db,
            user=user,
            device_type=session.device_type,
            device_name=session.device_name,
            browser=session.browser,
            os=session.os,
            ip_address=session.ip_address
        )

        logger.info(f"Session refreshed successfully: user_id={user.id}")
        return access_token, new_refresh_token, user

    @staticmethod
    async def get_session_by_token_hash(
        db: AsyncSession,
        token_hash: str
    ) -> Optional[UserSession]:
        """Get active session by refresh token hash"""
        result = await db.execute(
            select(UserSession).where(
                UserSession.refresh_token_hash == token_hash,
                UserSession.status == SessionStatus.ACTIVE
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def revoke_session(
        db: AsyncSession,
        session_id: UUID,
        reason: str = SessionRevokeReason.USER_LOGOUT
    ) -> bool:
        """Revoke a specific session"""
        logger.info(f"Revoking session: session_id={session_id}, reason={reason}")
        result = await db.execute(
            update(UserSession)
            .where(
                UserSession.id == session_id,
                UserSession.status == SessionStatus.ACTIVE
            )
            .values(
                status=SessionStatus.REVOKED,
                revoked_at=datetime.now(timezone.utc),
                revoked_reason=reason
            )
        )
        await db.flush()
        if result.rowcount > 0:
            logger.info(f"Session revoked successfully: session_id={session_id}")
        else:
            logger.warning(f"Failed to revoke session: session_id={session_id}")
        return result.rowcount > 0

    @staticmethod
    async def revoke_all_user_sessions(
        db: AsyncSession,
        user_id: UUID,
        reason: str = SessionRevokeReason.LOGOUT_ALL
    ) -> int:
        """Revoke all active sessions for a user"""
        logger.info(f"Revoking all sessions for user: user_id={user_id}, reason={reason}")
        result = await db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.status == SessionStatus.ACTIVE
            )
            .values(
                status=SessionStatus.REVOKED,
                revoked_at=datetime.now(timezone.utc),
                revoked_reason=reason
            )
        )
        await db.flush()
        logger.info(f"All sessions revoked: user_id={user_id}, count={result.rowcount}")
        return result.rowcount

    @staticmethod
    async def get_user_sessions(
        db: AsyncSession,
        user_id: UUID
    ) -> Sequence[UserSession]:
        """Get all active sessions for a user"""
        logger.debug(f"Fetching active sessions for user: user_id={user_id}")
        result = await db.execute(
            select(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.status == SessionStatus.ACTIVE
            )
            .order_by(UserSession.last_active_at.desc())
        )
        sessions = result.scalars().all()
        logger.debug(f"Found {len(sessions)} active sessions for user: user_id={user_id}")
        return sessions

    @staticmethod
    async def update_session_activity(
        db: AsyncSession,
        session_id: UUID
    ) -> None:
        """Update the last activity timestamp for a session"""
        await db.execute(
            update(UserSession)
            .where(UserSession.id == session_id)
            .values(last_active_at=datetime.now(timezone.utc))
        )
        await db.flush()


auth_service = AuthService()
