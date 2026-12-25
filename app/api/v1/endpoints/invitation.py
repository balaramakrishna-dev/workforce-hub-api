from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import get_current_user, require_super_admin
from app.core.logging import get_logger
from app.models.user_model import User
from app.models.enums import InvitationStatus, UserRole
from app.schemas.invitation_schema import (
    InvitationCreate,
    InvitationResponse,
    InvitationListResponse,
)
from app.services.invitation_service import invitation_service
from app.services.practice_service import practice_service
from app.services.user_service import user_service

logger = get_logger(__name__)


router = APIRouter(prefix="/invitations", tags=["Invitations"])


class AcceptInvitationRequest(BaseModel):
    token: str


@router.post("/accept")
async def accept_invitation(
    data: AcceptInvitationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Accept invitation. User must be logged in."""
    logger.info(f"Accept invitation request: user_id={current_user.id}")

    invitation = await invitation_service.get_invitation_by_token(db, data.token)

    if not invitation:
        logger.warning(f"Accept invitation failed: Invalid token")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Invalid invitation token"}
        )

    if invitation.status != InvitationStatus.PENDING:
        logger.warning(f"Accept invitation failed: Invitation is {invitation.status.value}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"Invitation is already {invitation.status.value}"}
        )

    # Check expiry
    if invitation.expires_at < datetime.now(timezone.utc):
        logger.warning(f"Accept invitation failed: Invitation expired")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Invitation has expired"}
        )

    # Check email matches
    user_email = (current_user.email or current_user.user_principal_name).lower()
    if invitation.email.lower() != user_email:
        logger.warning(f"Accept invitation failed: Email mismatch. Expected={invitation.email}, Got={user_email}")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "This invitation is for a different email address"}
        )

    # Update user role if employee
    if current_user.user_role == UserRole.EMPLOYEE:
        await user_service.update_user_role(db, current_user.id, invitation.invited_role)
        logger.info(f"User role updated: user_id={current_user.id}, new_role={invitation.invited_role}")

    # Assign to practice if practice_head invitation
    practice_name = None
    if invitation.practice_id:
        await practice_service.assign_practice_head(
            db,
            invitation.practice_id,
            current_user.id,
            invitation.invited_by
        )
        practice_name = invitation.practice.name if invitation.practice else None
        logger.info(f"User assigned as practice head: user_id={current_user.id}, practice_id={invitation.practice_id}")

    # Mark invitation accepted
    await invitation_service.accept_invitation(db, invitation.id)
    logger.info(f"Invitation accepted: invitation_id={invitation.id}")

    return {
        "message": "Invitation accepted successfully",
        "role": invitation.invited_role.value,
        "practice_name": practice_name
    }

@router.post("", status_code=status.HTTP_201_CREATED)
async def create_invitation(
    data: InvitationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Create and send invitation. Only super_admin can access."""

    # Check if user already exists
    existing_user = await user_service.get_user_by_email(db, data.email)
    if existing_user:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "User with this email already exists"}
        )

    # Check if pending invitation exists
    pending = await invitation_service.get_pending_invitation_by_email(db, data.email)
    if pending:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Pending invitation already exists for this email"}
        )

    invitation = await invitation_service.create_invitation(
        db=db,
        data=data,
        invited_by=current_user.id,
        inviter_name=current_user.display_name
    )

    if not invitation:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"code": 500, "message": "Failed to create invitation"}
        )

    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={
            "message": "Invitation sent successfully",
            "invitation_id": str(invitation.id),
            "email": invitation.email
        }
    )


@router.get("", response_model=List[InvitationListResponse])
async def list_invitations(
    status_filter: Optional[InvitationStatus] = Query(None, description="Filter by status"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """List all invitations. Only super_admin can access."""

    invitations = await invitation_service.get_all_invitations(db, status_filter)

    result = []
    for inv in invitations:
        result.append(InvitationListResponse(
            id=inv.id,
            email=inv.email,
            invited_role=inv.invited_role,
            practice_name=inv.practice.name if inv.practice else None,
            inviter_name=inv.inviter.display_name if inv.inviter else None,
            status=inv.status,
            expires_at=inv.expires_at,
            created_at=inv.created_at
        ))

    return result


@router.get("/{invitation_id}")
async def get_invitation(
    invitation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Get invitation by ID. Only super_admin can access."""

    invitation = await invitation_service.get_invitation_by_id(db, invitation_id)

    if not invitation:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Invitation not found"}
        )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "id": str(invitation.id),
            "email": invitation.email,
            "invited_role": invitation.invited_role.value,
            "practice_id": str(invitation.practice_id) if invitation.practice_id else None,
            "practice_name": invitation.practice.name if invitation.practice else None,
            "invited_by": str(invitation.invited_by),
            "inviter_name": invitation.inviter.display_name if invitation.inviter else None,
            "status": invitation.status.value,
            "expires_at": invitation.expires_at.isoformat(),
            "accepted_at": invitation.accepted_at.isoformat() if invitation.accepted_at else None,
            "created_at": invitation.created_at.isoformat()
        }
    )


@router.post("/{invitation_id}/resend")
async def resend_invitation(
    invitation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Resend invitation email. Only super_admin can access."""

    invitation = await invitation_service.get_invitation_by_id(db, invitation_id)

    if not invitation:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Invitation not found"}
        )

    if invitation.status != InvitationStatus.PENDING:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"Cannot resend invitation with status '{invitation.status.value}'"}
        )

    updated_invitation = await invitation_service.resend_invitation(
        db=db,
        invitation_id=invitation_id,
        inviter_name=current_user.display_name
    )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "message": "Invitation resent successfully",
            "invitation_id": str(invitation_id),
            "new_expires_at": updated_invitation.expires_at.isoformat()
        }
    )


@router.post("/{invitation_id}/cancel")
async def cancel_invitation(
    invitation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Cancel pending invitation. Only super_admin can access."""

    invitation = await invitation_service.get_invitation_by_id(db, invitation_id)

    if not invitation:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Invitation not found"}
        )

    if invitation.status != InvitationStatus.PENDING:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"Cannot cancel invitation with status '{invitation.status.value}'"}
        )

    await invitation_service.cancel_invitation(db, invitation_id)

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"message": "Invitation cancelled successfully"}
    )


@router.get("/verify/{token}")
async def verify_invitation(
    token: str,
    db: AsyncSession = Depends(get_db)
):
    """Verify invitation token. Public endpoint for checking invitation validity."""

    invitation = await invitation_service.get_invitation_by_token(db, token)

    if not invitation:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Invalid invitation token"}
        )

    if invitation.status != InvitationStatus.PENDING:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"Invitation is {invitation.status.value}"}
        )

    if invitation.expires_at < datetime.now(timezone.utc):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Invitation has expired"}
        )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "valid": True,
            "email": invitation.email,
            "invited_role": invitation.invited_role.value,
            "practice_name": invitation.practice.name if invitation.practice else None
        }
    )