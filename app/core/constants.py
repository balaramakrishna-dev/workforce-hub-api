"""
Application-wide constants.
Centralizes all magic strings and values used across the application.
"""

class TokenType:
    """JWT token type identifiers"""
    ACCESS = "access"
    REFRESH = "refresh"
    BEARER = "bearer"

class SessionRevokeReason:
    """Reasons for session revocation"""
    USER_LOGOUT = "user_logout"
    LOGOUT_ALL = "logout_all"
    TOKEN_REFRESH = "token_refresh"
    ADMIN_REVOKE = "admin_revoke"
    PASSWORD_CHANGE = "password_change"
    SECURITY_CONCERN = "security_concern"
    SESSION_EXPIRED = "session_expired"

class MicrosoftOAuth:
    """Microsoft OAuth2 and Graph API constants"""
    GRAPH_API_URL = "https://graph.microsoft.com/v1.0"
    DEFAULT_SCOPES = "openid profile email User.Read"
    RESPONSE_TYPE = "code"
    RESPONSE_MODE = "query"
    GRANT_TYPE_AUTH_CODE = "authorization_code"
    GRANT_TYPE_REFRESH = "refresh_token"
    PROMPT_SELECT_ACCOUNT = "select_account"
    PROMPT_CONSENT = "consent"
    PROMPT_LOGIN = "login"

class HttpHeader:
    """Common HTTP header names"""
    AUTHORIZATION = "Authorization"
    CONTENT_TYPE = "Content-Type"
    ACCEPT = "Accept"
    USER_AGENT = "User-Agent"
    X_FORWARDED_FOR = "X-Forwarded-For"
    X_REAL_IP = "X-Real-IP"

class ContentType:
    """Common content type values"""
    JSON = "application/json"
    FORM_URLENCODED = "application/x-www-form-urlencoded"
    MULTIPART_FORM = "multipart/form-data"

class Pagination:
    """Default pagination values"""
    DEFAULT_PAGE = 1
    DEFAULT_PAGE_SIZE = 20
    MAX_PAGE_SIZE = 100
    MIN_PAGE_SIZE = 1

class CacheTTL:
    """Cache time-to-live values in seconds"""
    SHORT = 60  # 1 minute
    MEDIUM = 300  # 5 minutes
    LONG = 3600  # 1 hour
    DAY = 86400  # 24 hours

class OAuthState:
    """OAuth state management constants"""
    EXPIRY_MINUTES = 10  # OAuth state expiration time
    STATE_LENGTH = 32  # Length of a random state string
    CODE_VERIFIER_LENGTH = 64  # PKCE code verifier length

class ErrorMessage:
    """Common error messages"""
    # Authentication
    INVALID_CREDENTIALS = "Invalid credentials"
    TOKEN_EXPIRED = "Token has expired"
    TOKEN_INVALID = "Invalid token"
    UNAUTHORIZED = "Not authorized to perform this action"
    SESSION_EXPIRED = "Session has expired"
    SESSION_REVOKED = "Session has been revoked"

    # User
    USER_NOT_FOUND = "User not found"
    USER_INACTIVE = "User account is inactive"
    USER_DELETED = "User account has been deleted"
    EMAIL_ALREADY_EXISTS = "Email already exists"

    # General
    NOT_FOUND = "Resource not found"
    BAD_REQUEST = "Bad request"
    INTERNAL_ERROR = "Internal server error"
    VALIDATION_ERROR = "Validation error"

    # Microsoft OAuth
    MICROSOFT_AUTH_FAILED = "Microsoft authentication failed"
    MICROSOFT_TOKEN_FAILED = "Failed to exchange code for token"
    MICROSOFT_PROFILE_FAILED = "Failed to fetch Microsoft profile"

class SuccessMessage:
    """Common success messages"""
    LOGIN_SUCCESS = "Login successful"
    LOGOUT_SUCCESS = "Logout successful"
    LOGOUT_ALL_SUCCESS = "All sessions logged out successfully"
    TOKEN_REFRESHED = "Token refreshed successfully"
    PROFILE_UPDATED = "Profile updated successfully"
    PASSWORD_CHANGED = "Password changed successfully"
    SESSION_REVOKED = "Session revoked successfully"
