from datetime import datetime, timezone
from typing import List, Optional, Set

from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_model import User
from app.models.enums import UserRole
from app.core.logging import get_logger

logger = get_logger(__name__)


class OrganizationService:
    """Service class for syncing organization users from Microsoft Graph API to database."""

    @staticmethod
    def _convert_business_phones(phones: Optional[List[str]]) -> Optional[str]:
        """Convert business phones array to comma-separated string."""
        if not phones:
            return None
        return ",".join(phones)

    @staticmethod
    def _is_valid_user(user_data: dict) -> bool:
        """Check if user data is valid (has required fields and jobTitle is not null)."""
        job_title = user_data.get("jobTitle")
        if job_title is None:
            return False

        # Must have either email or userPrincipalName
        if not user_data.get("mail") and not user_data.get("userPrincipalName"):
            return False

        # Must have displayName
        if not user_data.get("displayName"):
            return False

        return True

    @staticmethod
    def _extract_user_fields(user_data: dict) -> dict:
        """Extract and map user fields from API response to database fields."""
        return {
            "microsoft_id": user_data.get("id"),
            "email": user_data.get("mail"),
            "user_principal_name": user_data.get("userPrincipalName"),
            "display_name": user_data.get("displayName"),
            "given_name": user_data.get("givenName"),
            "surname": user_data.get("surname"),
            "job_title": user_data.get("jobTitle"),
            "mobile_phone": user_data.get("mobilePhone"),
            "office_location": user_data.get("officeLocation"),
            "preferred_language": user_data.get("preferredLanguage"),
            "business_phone": OrganizationService._convert_business_phones(user_data.get("businessPhones")),
            "avatar_url": user_data.get("photoUrl"),
        }

    @staticmethod
    def _update_user_fields(user: User, fields: dict) -> bool:
        """Update user fields only if the new value is not empty. Returns True if any field was updated."""
        updated = False
        for field_name, new_value in fields.items():
            if new_value is not None and new_value != "":
                current_value = getattr(user, field_name, None)
                if current_value != new_value:
                    setattr(user, field_name, new_value)
                    updated = True
        return updated

    async def sync_organization_users(
        self,
        db: AsyncSession,
        users_data: List[dict]
    ) -> dict:
        """
        Sync organization users from Microsoft Graph API to database.

        Logic:
        - Skip users with null jobTitle
        - New user: Insert with EMPLOYEE role
        - Existing user: Update profile fields (skip empty values)
        - User in DB but not in API: Mark as inactive
        - Deleted user reappearing in API: Reactivate them

        Args:
            db: Database session
            users_data: List of user data from Microsoft Graph API

        Returns:
            Dictionary with sync statistics
        """
        logger.info(f"Starting organization sync: {len(users_data)} users from API")

        stats = {
            "total_from_api": len(users_data),
            "skipped_invalid": 0,
            "created": 0,
            "updated": 0,
            "reactivated": 0,
            "deactivated": 0
        }

        # Filter valid users and collect their microsoft_ids
        valid_users_data = []
        api_microsoft_ids: Set[str] = set()

        for user_data in users_data:
            if not self._is_valid_user(user_data):
                stats["skipped_invalid"] += 1
                logger.debug(f"Skipping invalid user: {user_data.get('displayName')} (jobTitle is null or missing required fields)")
                continue
            valid_users_data.append(user_data)
            api_microsoft_ids.add(user_data.get("id"))

        logger.info(f"Valid users to process: {len(valid_users_data)}, skipped: {stats['skipped_invalid']}")

        # Get all existing users from database (including deleted)
        result = await db.execute(select(User))
        all_db_users = result.scalars().all()

        # Create lookup maps
        db_users_by_microsoft_id = {u.microsoft_id: u for u in all_db_users if u.microsoft_id}
        db_users_by_email = {u.email.lower(): u for u in all_db_users if u.email}

        processed_user_ids: Set[str] = set()

        # Process each valid user from API
        for user_data in valid_users_data:
            microsoft_id = user_data.get("id")
            email = user_data.get("mail")
            fields = self._extract_user_fields(user_data)

            # Try to find existing user by microsoft_id or email
            existing_user = db_users_by_microsoft_id.get(microsoft_id)
            if not existing_user and email:
                existing_user = db_users_by_email.get(email.lower())

            if existing_user:
                processed_user_ids.add(str(existing_user.id))

                # Check if user was deleted - reactivate
                if existing_user.is_deleted:
                    existing_user.is_deleted = False
                    existing_user.is_active = True
                    stats["reactivated"] += 1
                    logger.info(f"Reactivated user: {existing_user.email}")

                # Check if user was inactive - reactivate
                elif not existing_user.is_active:
                    existing_user.is_active = True
                    stats["reactivated"] += 1
                    logger.info(f"Reactivated inactive user: {existing_user.email}")

                # Update user fields
                if self._update_user_fields(existing_user, fields):
                    existing_user.profile_synced_at = datetime.now(timezone.utc)
                    existing_user.is_profile_synced = True
                    stats["updated"] += 1
                    logger.debug(f"Updated user: {existing_user.email}")

            else:
                # Create new user
                new_user = User(
                    microsoft_id=fields["microsoft_id"],
                    email=fields["email"],
                    user_principal_name=fields["user_principal_name"],
                    display_name=fields["display_name"],
                    given_name=fields["given_name"],
                    surname=fields["surname"],
                    job_title=fields["job_title"],
                    mobile_phone=fields["mobile_phone"],
                    office_location=fields["office_location"],
                    preferred_language=fields["preferred_language"],
                    business_phone=fields["business_phone"],
                    avatar_url=fields["avatar_url"],
                    user_role=UserRole.EMPLOYEE,
                    is_active=True,
                    is_deleted=False,
                    profile_synced_at=datetime.now(timezone.utc),
                    is_profile_synced=True
                )
                db.add(new_user)
                stats["created"] += 1
                logger.info(f"Created new user: {fields['email']}")

        # Deactivate users in DB but not in API response
        for db_user in all_db_users:
            if db_user.microsoft_id and db_user.microsoft_id not in api_microsoft_ids:
                if db_user.is_active and not db_user.is_deleted:
                    db_user.is_active = False
                    stats["deactivated"] += 1
                    logger.info(f"Deactivated user not in org: {db_user.email}")

        await db.commit()

        logger.info(f"Organization sync completed: created={stats['created']}, updated={stats['updated']}, "
                   f"reactivated={stats['reactivated']}, deactivated={stats['deactivated']}")

        return stats


organization_service = OrganizationService()
