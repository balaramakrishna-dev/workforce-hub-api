"""
Token verification endpoint for external applications.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Header, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.security import verify_access_token
from app.core.logging import get_logger
from app.schemas.application_schema import VerifyTokenResponse
from app.services.application_service import application_service
from app.services.application_role_service import application_role_service
from app.services.user_application_role_service import user_application_role_service
from app.services.auth_service import auth_service

logger = get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])

security = HTTPBearer(auto_error=False)


@router.post("/verify", response_model=VerifyTokenResponse)
async def verify_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key", description="Application API key"),
    db: AsyncSession = Depends(get_db)
):
    """
    Verify user token and get user's role in application.

    This endpoint is used by external applications to:
    1. Verify the user's access token is valid
    2. Get the user's role in that application
    3. Get list of other applications user has access to

    If user has no role assigned, default role will be assigned automatically.

    Headers:
    - Authorization: Bearer {access_token}
    - X-API-Key: {application_api_key}
    """
    logger.info("Verify token request received")

    # ─────────────────────────────────────────────────────────────────────────
    # Validate API Key
    # ─────────────────────────────────────────────────────────────────────────
    if not x_api_key:
        logger.warning("Verify token failed: Missing API key")
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"code": 401, "message": "Missing API key. Provide X-API-Key header."}
        )

    application = await application_service.get_application_by_api_key(db, x_api_key)
    if not application:
        logger.warning("Verify token failed: Invalid API key")
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"code": 401, "message": "Invalid API key."}
        )

    if not application.is_active:
        logger.warning(f"Verify token failed: Application is inactive, app_id={application.id}")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "Application is inactive."}
        )

    logger.debug(f"API key validated for application: {application.code}")

    # ─────────────────────────────────────────────────────────────────────────
    # Validate Access Token
    # ─────────────────────────────────────────────────────────────────────────
    if not credentials:
        logger.warning("Verify token failed: Missing authorization header")
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"code": 401, "message": "Missing authorization header."}
        )

    # Verify token
    payload = verify_access_token(credentials.credentials)
    if not payload:
        logger.warning("Verify token failed: Invalid or expired token")
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"code": 401, "message": "Invalid or expired access token."}
        )

    user_id = payload.get("sub")
    if not user_id:
        logger.warning("Verify token failed: No user ID in token")
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"code": 401, "message": "Invalid token payload."}
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Get User
    # ─────────────────────────────────────────────────────────────────────────
    user = await auth_service.get_user_by_id(db, user_id)
    if not user:
        logger.warning(f"Verify token failed: User not found, user_id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "User not found."}
        )

    if not user.is_active:
        logger.warning(f"Verify token failed: User is inactive, user_id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "User account is deactivated."}
        )

    if user.is_deleted:
        logger.warning(f"Verify token failed: User is deleted, user_id={user_id}")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "User account is deleted."}
        )

    logger.debug(f"User validated: user_id={user_id}, email={user.email}")

    # ─────────────────────────────────────────────────────────────────────────
    # Get User's Role in Application
    # ─────────────────────────────────────────────────────────────────────────
    assignment = await user_application_role_service.get_user_role_in_application(db, user.id, application.id)

    if assignment:
        # User has role assigned
        role_code = assignment.application_role.role_code
        role_name = assignment.application_role.role_name
        logger.debug(f"User has existing role: role_code={role_code}")
    else:
        # User has no role - assign default role
        default_role = await application_role_service.get_default_role(db, application.id)

        if default_role:
            # Assign default role
            assignment = await user_application_role_service.assign_default_role(
                db=db,
                user_id=user.id,
                application_id=application.id,
                default_role=default_role
            )
            role_code = default_role.role_code
            role_name = default_role.role_name
            logger.info(f"Default role assigned to user: user_id={user_id}, role_code={role_code}")
        else:
            # No default role configured
            logger.warning(f"No default role configured for application: app_id={application.id}")
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"code": 403, "message": "User has no role in this application and no default role is configured."}
            )

    # ─────────────────────────────────────────────────────────────────────────
    # Get User's Other Applications
    # ─────────────────────────────────────────────────────────────────────────
    all_user_apps = await user_application_role_service.get_user_applications(db, user.id)

    other_applications = []
    for app_assignment in all_user_apps:
        # Skip the current application
        if app_assignment.application_id == application.id:
            continue

        # Only include active applications
        if not app_assignment.application.is_active:
            continue

        other_applications.append({
            "code": app_assignment.application.code,
            "name": app_assignment.application.name,
            "sub_heading": app_assignment.application.sub_heading,
            "description": app_assignment.application.description,
            "base_url": app_assignment.application.base_url,
            "role": {
                "role_code": app_assignment.application_role.role_code,
                "role_name": app_assignment.application_role.role_name
            }
        })

    # ─────────────────────────────────────────────────────────────────────────
    # Return Response
    # ─────────────────────────────────────────────────────────────────────────
    logger.info(f"Token verified successfully: user_id={user_id}, app={application.code}, role={role_code}")

    return {
        "valid": True,
        "user": {
            "id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "job_title": user.job_title
        },
        "current_application": {
            "code": application.code,
            "name": application.name,
            "sub_heading": application.sub_heading,
            "description": application.description,
            "base_url": application.base_url,
            "role": {
                "role_code": role_code,
                "role_name": role_name
            }
        },
        "other_applications": other_applications
    }