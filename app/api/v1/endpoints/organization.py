from typing import Optional

from fastapi import APIRouter, Depends, status, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import require_super_admin
from app.models.user_model import User
from app.services.microsoft_service import microsoft_service
from app.services.organization_service import organization_service
from app.schemas.organization_schema import OrganizationSyncResponse, OrganizationUsersResponse
from app.core.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/organization", tags=["Organization"])


@router.post("/sync", response_model=OrganizationSyncResponse)
async def sync_organization_employees(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """
    Sync ALL employees from Microsoft organization to database.

    This endpoint:
    - Fetches all users from Microsoft Graph API
    - Skips users with null jobTitle
    - Creates new users in DB
    - Updates existing users (skips empty fields)
    - Reactivates deleted/inactive users if they appear in API
    - Deactivates users not present in API response

    Only super_admin can access this endpoint.
    """
    logger.info(f"Sync organization employees request: user_id={current_user.id}")

    # Get access token
    token_data = await microsoft_service.get_client_credentials_token()

    if not token_data:
        logger.error("Failed to get client credentials token")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "code": 500,
                "message": "Failed to authenticate with Microsoft Graph API."
            }
        )

    access_token = token_data.get("access_token")

    # Fetch ALL organization users
    result = await microsoft_service.get_all_organization_users(access_token=access_token)

    if not result:
        logger.error("Failed to fetch organization users")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "code": 500,
                "message": "Failed to fetch organization users."
            }
        )

    if result.get("error"):
        error_code = result.get("error_code")
        message = result.get("message")

        if error_code == "permission_denied":
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "code": 403,
                    "message": message,
                    "error_code": error_code
                }
            )

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "code": 500,
                "message": message,
                "error_code": error_code
            }
        )

    # Sync users to database
    users_data = result.get("users", [])
    sync_stats = await organization_service.sync_organization_users(db, users_data)

    return {
        "message": "Organization sync completed successfully",
        "stats": sync_stats
    }


@router.get("/users", response_model=OrganizationUsersResponse)
async def get_organization_users(
    search: Optional[str] = Query(None, description="Search by displayName or email"),
    current_user: User = Depends(require_super_admin)
):
    """
    Fetch organization users from Microsoft Graph API.

    This endpoint:
    - Fetches users from Microsoft Graph API
    - Returns the data directly without storing in database
    - Supports optional search filter by displayName or email

    Only super_admin can access this endpoint.
    """
    logger.info(f"Get organization users request: user_id={current_user.id}, search={search}")

    # Get access token
    token_data = await microsoft_service.get_client_credentials_token()

    if not token_data:
        logger.error("Failed to get client credentials token")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "code": 500,
                "message": "Failed to authenticate with Microsoft Graph API."
            }
        )

    access_token = token_data.get("access_token")

    # Fetch organization users
    result = await microsoft_service.get_all_organization_users(
        access_token=access_token,
        search=search
    )

    if not result:
        logger.error("Failed to fetch organization users")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "code": 500,
                "message": "Failed to fetch organization users."
            }
        )

    if result.get("error"):
        error_code = result.get("error_code")
        message = result.get("message")

        if error_code == "permission_denied":
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "code": 403,
                    "message": message,
                    "error_code": error_code
                }
            )

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "code": 500,
                "message": message,
                "error_code": error_code
            }
        )

    logger.info(f"Organization users fetched: count={result.get('total_count', 0)}")
    return result
