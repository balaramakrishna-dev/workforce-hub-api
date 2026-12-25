import json
from typing import Optional
from urllib.parse import quote, unquote
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.db.database import get_db
from app.core.security import hash_token
from app.core.config import settings
from app.core.dependencies import get_current_user
from app.core.logging import get_logger
from app.models.user_model import User
from app.schemas.auth_schema import (
    TokenResponse,
    UserInfo,
    SessionListResponse,
    MicrosoftUserProfile,
    MessageResponse,
)
from app.services.microsoft_service import microsoft_service
from app.services.auth_service import auth_service

logger = get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class DeviceInfo(BaseModel):
    device_type: Optional[str] = None
    device_name: Optional[str] = None
    browser: Optional[str] = None
    os: Optional[str] = None


@router.get("/login")
async def login(frontend_url: str):
    """Generate Microsoft OAuth URL."""
    logger.info(f"Login request received: frontend_url={frontend_url}")

    if not frontend_url:
        logger.warning("Login failed: frontend_url is required")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Frontend URL is required to initiate login."}
        )

    state = quote(json.dumps({"frontend_url": frontend_url}))

    auth_url = await microsoft_service.get_authorization_url(state)
    logger.debug("Microsoft OAuth URL generated successfully")

    return {"auth_url": auth_url}


@router.get("/callback")
async def callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Handle Microsoft OAuth callback."""
    logger.info("OAuth callback received")

    if not code or not state:
        logger.warning("OAuth callback failed: Missing code or state parameter")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Authentication failed: Missing required parameters."}
        )

    try:
        state_data = json.loads(unquote(state))
        frontend_url = state_data.get("frontend_url")

        if not frontend_url:
            logger.warning("OAuth callback failed: Missing frontend_url in state")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": "Authentication failed: Invalid state parameter."}
            )

        logger.debug(f"Processing OAuth callback for frontend: {frontend_url}")

        token_data = await microsoft_service.exchange_code_for_token(code)

        if not token_data:
            logger.error("OAuth callback failed: Token exchange returned None")
            return RedirectResponse(url=f"{frontend_url}/login?error=token_exchange_failed")

        ms_access_token = token_data.get("access_token")

        if not ms_access_token:
            logger.error("OAuth callback failed: No access token in response")
            return RedirectResponse(url=f"{frontend_url}/login?error=token_exchange_failed")

        profile = await microsoft_service.get_user_profile(ms_access_token)

        if not profile:
            logger.error("OAuth callback failed: Could not fetch user profile from Microsoft")
            return RedirectResponse(url=f"{frontend_url}/login?error=profile_fetch_failed")

        logger.info(f"User profile fetched: email={profile.mail}")

        # Check if user exists by Microsoft ID (including deleted users)
        user = await auth_service.get_user_by_microsoft_id_include_deleted(db, profile.id)

        if user:
            # Check if user is deleted
            if user.is_deleted:
                logger.warning(f"Login blocked: User account is deleted, user_id={user.id}")
                return RedirectResponse(url=f"{frontend_url}/login?error=user_deleted")

            # Check if user is inactive
            if not user.is_active:
                logger.warning(f"Login blocked: User account is deactivated, user_id={user.id}")
                return RedirectResponse(url=f"{frontend_url}/login?error=user_deactivated")
        else:
            # No user found by Microsoft ID - check for pre-created user by email
            user_email = profile.mail or profile.userPrincipalName
            user = await auth_service.get_user_by_email(db, user_email)

            if user:
                # Pre-created user found - sync Microsoft profile
                if user.is_deleted:
                    logger.warning(f"Login blocked: Pre-created user account is deleted, user_id={user.id}")
                    return RedirectResponse(url=f"{frontend_url}/login?error=user_deleted")

                if not user.is_active:
                    logger.warning(f"Login blocked: Pre-created user account is deactivated, user_id={user.id}")
                    return RedirectResponse(url=f"{frontend_url}/login?error=user_deactivated")

                logger.info(f"Pre-created user logging in: email={user_email}, syncing Microsoft profile")
                user = await auth_service.sync_microsoft_profile(db, user, profile)
                logger.info(f"Microsoft profile synced for pre-created user: user_id={user.id}")
            else:
                # Completely new user - create with default employee role
                logger.info(f"New user registration: email={profile.mail}")
                user = await auth_service.create_user_from_microsoft_profile(db, profile)

        await auth_service.update_user_login(db, user)

        ip_address = request.client.host if request.client else None

        access_token, refresh_token = await auth_service.create_session(
            db=db,
            user=user,
            ip_address=ip_address
        )

        logger.info(f"User logged in successfully: user_id={user.id}, email={user.email}")

        redirect_url = f"{frontend_url}/auth/callback?access_token={access_token}&refresh_token={refresh_token}"
        return RedirectResponse(url=redirect_url)

    except json.JSONDecodeError as e:
        logger.error(f"OAuth callback failed: Invalid state JSON - {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "Authentication failed: Invalid state parameter."}
        )
    except Exception as e:
        logger.exception(f"OAuth callback failed: Unexpected error - {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"code": 500, "message": "Authentication failed. Please try again later."}
        )

@router.post("/refresh")
async def refresh_token(
    data: RefreshRequest,
    db: AsyncSession = Depends(get_db)
):
    """Refresh access token using refresh token."""
    logger.debug("Token refresh request received")

    result = await auth_service.refresh_session(db, data.refresh_token)

    if not result:
        logger.warning("Token refresh failed: Invalid or expired refresh token")
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"code": 401, "message": "Your session has expired. Please log in again."}
        )

    new_access_token, new_refresh_token, user = result
    logger.info(f"Token refreshed successfully: user_id={user.id}")

    return {
        "access_token": new_access_token,
        "refresh_token": new_refresh_token,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    }


@router.post("/logout")
async def logout(
    data: LogoutRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Logout current session."""
    logger.info(f"Logout request: user_id={current_user.id}")

    token_hash = hash_token(data.refresh_token)
    session = await auth_service.get_session_by_token_hash(db, token_hash)

    if session:
        await auth_service.revoke_session(db, session.id, "user_logout")
        logger.info(f"User logged out successfully: user_id={current_user.id}, session_id={session.id}")
    else:
        logger.debug("Logout: No active session found for token")

    return {"message": "You have been logged out successfully."}


@router.post("/logout-all")
async def logout_all(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Logout from all devices."""
    logger.info(f"Logout all devices request: user_id={current_user.id}")

    count = await auth_service.revoke_all_user_sessions(db, current_user.id, "logout_all")
    logger.info(f"User logged out from all devices: user_id={current_user.id}, sessions_revoked={count}")

    return {"message": f"You have been logged out from {count} device(s) successfully."}


@router.get("/me")
async def get_me(current_user: User = Depends(get_current_user)):
    """Get current user profile."""
    logger.debug(f"Get profile request: user_id={current_user.id}")

    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "user_principal_name": current_user.user_principal_name,
        "display_name": current_user.display_name,
        "given_name": current_user.given_name,
        "surname": current_user.surname,
        "job_title": current_user.job_title,
        "user_role": current_user.user_role.value
    }


@router.get("/sessions")
async def get_sessions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all active sessions for current user."""
    logger.debug(f"Get sessions request: user_id={current_user.id}")

    sessions = await auth_service.get_user_sessions(db, current_user.id)
    logger.debug(f"Found {len(sessions)} active sessions for user: user_id={current_user.id}")

    return {
        "sessions": [
            {
                "id": str(s.id),
                "device_type": s.device_type,
                "device_name": s.device_name,
                "browser": s.browser,
                "os": s.os,
                "ip_address": s.ip_address,
                "last_active_at": s.last_active_at.isoformat(),
                "created_at": s.created_at.isoformat()
            }
            for s in sessions
        ],
        "total": len(sessions)
    }


@router.delete("/sessions/{session_id}")
async def revoke_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Revoke a specific session."""
    logger.info(f"Revoke session request: session_id={session_id}, user_id={current_user.id}")

    sessions = await auth_service.get_user_sessions(db, current_user.id)
    session_ids = [s.id for s in sessions]

    if session_id not in session_ids:
        logger.warning(f"Revoke session failed: Session not found or doesn't belong to user, session_id={session_id}, user_id={current_user.id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Session not found or you don't have permission to revoke it."}
        )

    await auth_service.revoke_session(db, session_id, "user_revoked")
    logger.info(f"Session revoked successfully: session_id={session_id}, user_id={current_user.id}")

    return {"message": "Session has been revoked successfully."}
