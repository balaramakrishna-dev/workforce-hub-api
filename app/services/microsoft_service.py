from typing import Optional, List, Any
from urllib.parse import urlencode

import httpx

from app.core.config import settings
from app.core.constants import MicrosoftOAuth, HttpHeader, ContentType, TokenType
from app.schemas.auth_schema import MicrosoftUserProfile
from app.core.logging import get_logger

logger = get_logger(__name__)


class MicrosoftService:
    """Service class for Microsoft OAuth2 and Graph API operations"""

    @staticmethod
    async def get_authorization_url(state: str, code_verifier: Optional[str] = None) -> str:
        """Generate Microsoft OAuth2 authorization URL"""
        logger.debug("Generating Microsoft OAuth2 authorization URL")
        params = {
            "client_id": settings.MICROSOFT_CLIENT_ID,
            "response_type": MicrosoftOAuth.RESPONSE_TYPE,
            "redirect_uri": settings.MICROSOFT_REDIRECT_URI,
            "response_mode": MicrosoftOAuth.RESPONSE_MODE,
            "scope": MicrosoftOAuth.DEFAULT_SCOPES,
            "state": state,
            "prompt": MicrosoftOAuth.PROMPT_SELECT_ACCOUNT
        }
        query_string = urlencode(params)
        auth_url = f"{settings.microsoft_auth_url}?{query_string}"
        logger.debug("Microsoft OAuth2 authorization URL generated successfully")
        return auth_url

    @staticmethod
    async def get_client_credentials_token() -> Optional[dict]:
        """
        Get access token using client credentials flow (app-level access).
        This allows the app to access Microsoft Graph API on behalf of itself,
        not on behalf of a user. Requires admin consent for the app.
        """
        logger.info("Getting client credentials token")
        data = {
            "client_id": settings.MICROSOFT_CLIENT_ID,
            "client_secret": settings.MICROSOFT_CLIENT_SECRET,
            "scope": "https://graph.microsoft.com/.default",
            "grant_type": "client_credentials"
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    settings.microsoft_token_url,
                    data=data,
                    headers={HttpHeader.CONTENT_TYPE: ContentType.FORM_URLENCODED}
                )

            if response.status_code != 200:
                logger.error(f"Client credentials token failed: status_code={response.status_code}, response={response.text}")
                return None

            logger.info("Client credentials token obtained successfully")
            return response.json()
        except httpx.RequestError as e:
            logger.error(f"Client credentials token request failed: {str(e)}")
            return None

    @staticmethod
    async def exchange_code_for_token(code: str) -> Optional[dict]:
        """
        Exchange authorization code for an access token.
        Returns token response dict or None if failed.
        """
        logger.info("Exchanging authorization code for access token")
        data = {
            "client_id": settings.MICROSOFT_CLIENT_ID,
            "client_secret": settings.MICROSOFT_CLIENT_SECRET,
            "scope": MicrosoftOAuth.DEFAULT_SCOPES,
            "code": code,
            "redirect_uri": settings.MICROSOFT_REDIRECT_URI,
            "grant_type": MicrosoftOAuth.GRANT_TYPE_AUTH_CODE
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    settings.microsoft_token_url,
                    data=data,
                    headers={HttpHeader.CONTENT_TYPE: ContentType.FORM_URLENCODED}
                )

            if response.status_code != 200:
                logger.error(f"Token exchange failed: status_code={response.status_code}, response={response.text}")
                return None

            logger.info("Authorization code exchanged successfully for access token")
            return response.json()
        except httpx.RequestError as e:
            logger.error(f"Token exchange request failed: {str(e)}")
            return None

    @staticmethod
    async def get_user_profile(access_token: str) -> Optional[MicrosoftUserProfile]:
        """
        Fetch user profile from Microsoft Graph API.
        Returns MicrosoftUserProfile or None if failed.
        """
        logger.info("Fetching user profile from Microsoft Graph API")
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{MicrosoftOAuth.GRAPH_API_URL}/me",
                    headers={HttpHeader.AUTHORIZATION: f"{TokenType.BEARER.capitalize()} {access_token}"}
                )

            if response.status_code != 200:
                logger.error(f"Failed to fetch user profile: status_code={response.status_code}, response={response.text}")
                return None

            data = response.json()
            logger.info(f"User profile fetched successfully: email={data.get('mail')}")
            return MicrosoftUserProfile(**data)
        except httpx.RequestError as e:
            logger.error(f"User profile request failed: {str(e)}")
            return None

    @staticmethod
    async def get_user_photo(access_token: str) -> Optional[bytes]:
        """
        Fetch a user profile photo from Microsoft Graph API.
        Returns photo bytes or None if not available.
        """
        logger.debug("Fetching user photo from Microsoft Graph API")
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{MicrosoftOAuth.GRAPH_API_URL}/me/photo/$value",
                    headers={HttpHeader.AUTHORIZATION: f"Bearer {access_token}"}
                )

            if response.status_code != 200:
                logger.debug(f"User photo not available: status_code={response.status_code}")
                return None

            logger.debug("User photo fetched successfully")
            return response.content
        except httpx.RequestError as e:
            logger.error(f"User photo request failed: {str(e)}")
            return None

    @staticmethod
    def _build_users_query_url(search: Optional[str] = None) -> str:
        """Build the initial Microsoft Graph API URL for fetching users."""
        params = {
            "$top": 999,
            "$orderby": "displayName",
            "$count": "true"
        }
        if search:
            params["$filter"] = f"startswith(displayName,'{search}') or startswith(mail,'{search}')"
        query_string = urlencode(params)
        return f"{MicrosoftOAuth.GRAPH_API_URL}/users?{query_string}"

    @staticmethod
    def _create_error_response(error_code: str, message: str) -> dict:
        """Create a standardized error response dictionary."""
        return {
            "error": True,
            "error_code": error_code,
            "message": message
        }

    @staticmethod
    def _add_photo_urls(users: List[dict]) -> None:
        """Add photo URL to each user in the list."""
        for user in users:
            user_id = user.get("id")
            if user_id:
                user["photoUrl"] = f"{MicrosoftOAuth.GRAPH_API_URL}/users/{user_id}/photo/$value"

    @staticmethod
    def _handle_response_error(response: httpx.Response) -> Optional[dict]:
        """Handle error responses from Microsoft Graph API. Returns error dict or None if no error."""
        if response.status_code == 403:
            logger.error("Permission denied: User.Read.All or Directory.Read.All scope required")
            return MicrosoftService._create_error_response(
                "permission_denied",
                "Insufficient permissions. The app needs User.Read.All permission to read organization users."
            )
        if response.status_code != 200:
            logger.error(f"Failed to fetch organization users: status_code={response.status_code}, response={response.text}")
            return MicrosoftService._create_error_response(
                "api_error",
                f"Failed to fetch users: {response.status_code}"
            )
        return None

    @staticmethod
    async def get_all_organization_users(
        access_token: str,
        search: Optional[str] = None
    ) -> Optional[dict]:
        """
        Fetch ALL users from the organization using Microsoft Graph API.
        Automatically handles pagination to get all records.
        Requires User.Read.All or Directory.Read.All permission.

        Args:
            access_token: Microsoft Graph API access token
            search: Optional search query to filter users by displayName or mail

        Returns:
            Dictionary containing all users list, or error info if failed
        """
        logger.info(f"Fetching all organization users: search={search}")

        all_users: List[dict] = []
        url: Optional[str] = MicrosoftService._build_users_query_url(search)
        batch_number = 0
        max_batch_size = 999

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                while url:
                    batch_number += 1
                    logger.info(f"Fetching batch {batch_number}, current count: {len(all_users)}")

                    response = await client.get(
                        url,
                        headers={
                            HttpHeader.AUTHORIZATION: f"Bearer {access_token}",
                            "ConsistencyLevel": "eventual"
                        }
                    )

                    error_response = MicrosoftService._handle_response_error(response)
                    if error_response:
                        return error_response

                    data = response.json()
                    users = data.get("value", [])

                    if not users:
                        logger.info("No more users returned, breaking loop")
                        break

                    MicrosoftService._add_photo_urls(users)
                    all_users.extend(users)
                    logger.info(f"Batch {batch_number} fetched: {len(users)} users")

                    # Check if this is the last page
                    is_last_page = len(users) < max_batch_size or not data.get("@odata.nextLink")
                    if is_last_page:
                        logger.info(f"Last batch reached, breaking loop")
                        break

                    url = data.get("@odata.nextLink")

            logger.info(f"All organization users fetched successfully: total_count={len(all_users)}")
            return {"users": all_users, "total_count": len(all_users)}

        except httpx.RequestError as e:
            logger.error(f"Organization users request failed: {str(e)}")
            return MicrosoftService._create_error_response("network_error", str(e))


microsoft_service = MicrosoftService()
