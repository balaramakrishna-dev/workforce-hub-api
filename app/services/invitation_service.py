from datetime import datetime, timezone, timedelta
from typing import Optional, List
from uuid import UUID
import secrets

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.invitation_model import Invitation
from app.models.user_model import User
from app.models.practice_model import Practice
from app.models.enums import UserRole, InvitationStatus
from app.schemas.invitation_schema import InvitationCreate
from app.services.email_service import email_service


class InvitationService:

    @staticmethod
    def generate_token() -> str:
        """Generate unique invitation token."""
        return secrets.token_urlsafe(32)

    @staticmethod
    async def create_invitation(
        db: AsyncSession,
        data: InvitationCreate,
        invited_by: UUID,
        inviter_name: str
    ) -> Optional[Invitation]:
        """Create new invitation and send email."""
        
        # Check if pending invitation already exists for this email
        existing = await InvitationService.get_pending_invitation_by_email(db, data.email)
        if existing:
            return None
        
        # Get practice name if practice_id provided
        practice_name = None
        if data.practice_id:
            practice = await db.execute(
                select(Practice).where(Practice.id == data.practice_id)
            )
            practice_obj = practice.scalar_one_or_none()
            if practice_obj:
                practice_name = practice_obj.name

        # Create invitation
        token = InvitationService.generate_token()
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)

        invitation = Invitation(
            email=data.email.lower(),
            invited_role=data.invited_role,
            practice_id=data.practice_id,
            invited_by=invited_by,
            token=token,
            status=InvitationStatus.PENDING,
            expires_at=expires_at
        )
        db.add(invitation)
        await db.commit()
        await db.refresh(invitation)

        # Send email
        await email_service.send_invitation_email(
            email=data.email,
            invited_role=data.invited_role,
            inviter_name=inviter_name,
            token=token,
            practice_name=practice_name
        )

        return invitation

    @staticmethod
    async def get_invitation_by_id(db: AsyncSession, invitation_id: UUID) -> Optional[Invitation]:
        result = await db.execute(
            select(Invitation)
            .options(selectinload(Invitation.practice), selectinload(Invitation.inviter))
            .where(Invitation.id == invitation_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_invitation_by_token(db: AsyncSession, token: str) -> Optional[Invitation]:
        result = await db.execute(
            select(Invitation)
            .options(selectinload(Invitation.practice))
            .where(Invitation.token == token)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_pending_invitation_by_email(db: AsyncSession, email: str) -> Optional[Invitation]:
        result = await db.execute(
            select(Invitation)
            .where(
                Invitation.email == email.lower(),
                Invitation.status == InvitationStatus.PENDING,
                Invitation.expires_at > datetime.now(timezone.utc)
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_all_invitations(
        db: AsyncSession,
        status_filter: Optional[InvitationStatus] = None
    ) -> List[Invitation]:
        query = select(Invitation).options(
            selectinload(Invitation.practice),
            selectinload(Invitation.inviter)
        )

        if status_filter:
            query = query.where(Invitation.status == status_filter)

        query = query.order_by(Invitation.created_at.desc())
        result = await db.execute(query)
        return result.scalars().all()

    @staticmethod
    async def accept_invitation(db: AsyncSession, invitation_id: UUID) -> Optional[Invitation]:
        invitation = await InvitationService.get_invitation_by_id(db, invitation_id)
        if not invitation:
            return None

        invitation.status = InvitationStatus.ACCEPTED
        invitation.accepted_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(invitation)
        return invitation

    @staticmethod
    async def cancel_invitation(db: AsyncSession, invitation_id: UUID) -> bool:
        result = await db.execute(
            update(Invitation)
            .where(
                Invitation.id == invitation_id,
                Invitation.status == InvitationStatus.PENDING
            )
            .values(status=InvitationStatus.CANCELLED)
        )
        await db.commit()
        return result.rowcount > 0

    @staticmethod
    async def resend_invitation(
        db: AsyncSession,
        invitation_id: UUID,
        inviter_name: str
    ) -> Optional[Invitation]:
        """Resend invitation email and extend expiry."""
        invitation = await InvitationService.get_invitation_by_id(db, invitation_id)
        
        if not invitation or invitation.status != InvitationStatus.PENDING:
            return None

        # Generate new token and extend expiry
        invitation.token = InvitationService.generate_token()
        invitation.expires_at = datetime.now(timezone.utc) + timedelta(days=7)
        await db.commit()
        await db.refresh(invitation)

        # Get practice name
        practice_name = invitation.practice.name if invitation.practice else None

        # Resend email
        await email_service.send_invitation_email(
            email=invitation.email,
            invited_role=invitation.invited_role,
            inviter_name=inviter_name,
            token=invitation.token,
            practice_name=practice_name
        )

        return invitation

    @staticmethod
    async def expire_old_invitations(db: AsyncSession) -> int:
        """Mark expired invitations. Can be called via cron job."""
        result = await db.execute(
            update(Invitation)
            .where(
                Invitation.status == InvitationStatus.PENDING,
                Invitation.expires_at < datetime.now(timezone.utc)
            )
            .values(status=InvitationStatus.EXPIRED)
        )
        await db.commit()
        return result.rowcount

    @staticmethod
    async def check_and_apply_invitation(db: AsyncSession, email: str, user: User) -> Optional[Invitation]:
        """Check if user has pending invitation and apply role."""
        invitation = await InvitationService.get_pending_invitation_by_email(db, email)
        
        if not invitation:
            return None

        # Check if expired
        if invitation.expires_at < datetime.now(timezone.utc):
            invitation.status = InvitationStatus.EXPIRED
            await db.commit()
            return None

        # Apply invited role
        user.user_role = invitation.invited_role
        
        # Mark invitation as accepted
        invitation.status = InvitationStatus.ACCEPTED
        invitation.accepted_at = datetime.now(timezone.utc)
        
        await db.commit()
        return invitation


invitation_service = InvitationService()