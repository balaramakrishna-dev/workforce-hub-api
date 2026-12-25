from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4
import hashlib

from jose import jwt, JWTError

from app.core.config import settings
from app.core.constants import TokenType


def create_access_token(user_id: str, email: str, role: str) -> str:
    """Create a new JWT access token"""
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "exp": expires_at,
        "iat": datetime.now(timezone.utc),
        "jti": str(uuid4()),
        "type": TokenType.ACCESS
    }
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )


def hash_token(token: str) -> str:
    """Hash a token using SHA256"""
    return hashlib.sha256(token.encode()).hexdigest()


def create_refresh_token(user_id: str) -> tuple[str, str, datetime]:
    """
    Create a new JWT refresh token.
    Returns (token, token_hash, expires_at)
    """
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": user_id,
        "exp": expires_at,
        "iat": datetime.now(timezone.utc),
        "jti": str(uuid4()),
        "type": TokenType.REFRESH
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    token_hash = hash_token(token)
    return token, token_hash, expires_at


def verify_access_token(token: str) -> Optional[dict]:
    """
    Verify and decode an access token.
    Returns payload dict or None if invalid.
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("type") != TokenType.ACCESS:
            return None
        return payload
    except JWTError:
        return None


def verify_refresh_token(token: str) -> Optional[dict]:
    """
    Verify and decode a refresh token.
    Returns payload dict or None if invalid.
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("type") != TokenType.REFRESH:
            return None
        return payload
    except JWTError:
        return None
