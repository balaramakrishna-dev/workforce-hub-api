from typing import Optional, Tuple, Union
from uuid import UUID

from fastapi import Depends, status, Request, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthException
from app.db.database import get_db
from app.core.security import verify_access_token, hash_token
from app.models.user_model import User
from app.models.application_model import Application
from app.models.enums import UserRole
from app.services.auth_service import auth_service
from app.services.application_service import application_service

security = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> User:
    if not credentials:
        raise AuthException(status_code=401, message="Not authenticated")

    payload = verify_access_token(credentials.credentials)
    if not payload:
        raise AuthException(status_code=401, message="Invalid or expired token")

    user_id = payload.get("sub")
    if not user_id:
        raise AuthException(status_code=401, message="Invalid token payload")

    user = await auth_service.get_user_by_id(db, UUID(user_id))
    if not user:
        raise AuthException(status_code=404, message="User not found")

    if not user.is_active:
        raise AuthException(status_code=403, message="User is deactivated")

    return user


async def get_current_active_user(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_active:
        raise AuthException(status_code=403, message="User is deactivated")
    return current_user


def require_role(required_roles: list[UserRole]):
    async def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.user_role not in required_roles:
            raise AuthException(status_code=403, message="Insufficient permissions")
        return current_user
    return role_checker


require_super_admin = require_role([UserRole.SUPER_ADMIN])
require_practice_head = require_role([UserRole.SUPER_ADMIN, UserRole.PRACTICE_HEAD])


# ─────────────────────────────────────────────────────────────────────────────
# API Key Authentication (for external applications)
# ─────────────────────────────────────────────────────────────────────────────

async def verify_api_key(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db)
) -> Application:
    """
    Verify X-API-Key header and return Application if valid.
    Use this dependency for endpoints that ONLY accept API key auth.
    """
    if not x_api_key:
        raise AuthException(status_code=401, message="X-API-Key header is required")

    application = await application_service.get_application_by_api_key(db, x_api_key)
    if not application:
        raise AuthException(status_code=401, message="Invalid API key")

    return application


async def get_user_or_api_key(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db)
) -> Tuple[Optional[User], Optional[Application]]:
    """
    Authenticate via JWT token OR X-API-Key.
    Returns (user, None) for JWT auth or (None, application) for API key auth.

    Use this dependency for endpoints that accept EITHER authentication method.
    """
    # Try API key first (if provided)
    if x_api_key:
        application = await application_service.get_application_by_api_key(db, x_api_key)
        if application:
            return (None, application)
        raise AuthException(status_code=401, message="Invalid API key")

    # Fall back to JWT auth
    if credentials:
        payload = verify_access_token(credentials.credentials)
        if not payload:
            raise AuthException(status_code=401, message="Invalid or expired token")

        user_id = payload.get("sub")
        if not user_id:
            raise AuthException(status_code=401, message="Invalid token payload")

        user = await auth_service.get_user_by_id(db, UUID(user_id))
        if not user:
            raise AuthException(status_code=404, message="User not found")

        if not user.is_active:
            raise AuthException(status_code=403, message="User is deactivated")

        return (user, None)

    raise AuthException(status_code=401, message="Not authenticated. Provide Bearer token or X-API-Key header.")