from app.schemas.auth_schema import (
    TokenResponse,
    LoginResponse,
    UserInfo,
    SessionResponse,
    SessionListResponse,
    MicrosoftUserProfile,
    MessageResponse,
)
from app.schemas.user_schema import (
    UserProfileMixin,
    TimestampMixin,
    UserCreate,
    UserUpdate,
    UserRoleUpdate,
    UserStatusUpdate,
    UserBaseResponse,
    UserResponse,
    UserListResponse,
    UserBasicInfo,
)

from app.schemas.practice_schema import (
    PracticeCreate,
    PracticeUpdate,
    PracticeResponse,
    PracticeListResponse,
    PracticeHeadInfo,
    PracticeHeadAssign,
)

from app.schemas.invitation_schema import (
    InvitationCreate,
    InvitationResponse,
    InvitationListResponse,
    RoleUpgradeEmail,
)

from app.schemas.client_schema import (
    ClientCreate,
    ClientUpdate,
    ClientResponse,
    ClientListResponse,
    ClientDropdownResponse,
    ClientPaginatedResponse,
)

from app.schemas.application_schema import (
    ApplicationCreate,
    ApplicationUpdate,
    ApplicationResponse,
    ApplicationWithKeyResponse,
    ApplicationListResponse,
    ApplicationDropdownResponse,
    ApplicationSetupSummary,
    ApplicationWithKeyAndSetupResponse,
)

from app.schemas.application_role_schema import (
    ApplicationRoleCreate,
    ApplicationRoleUpdate,
    ApplicationRoleResponse,
    ApplicationRoleListResponse,
    ApplicationRoleDropdownResponse,
    ApplicationRoleFailedItem,
    ApplicationRoleBatchCreateResponse,
)

from app.schemas.user_application_role_schema import (
    UserApplicationRoleAssign,
    UserApplicationRoleResponse,
    UserApplicationRoleListResponse,
    UserApplicationRoleWithDetails,
    UserApplicationRoleUpdate,
    UserApplicationRolePaginatedResponse,
)

from app.schemas.project_schema import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    ProjectListResponse,
    ProjectDropdownResponse,
    ProjectMemberInfo,
    UserBasicInfo as ProjectUserBasicInfo,
    ClientBasicInfo,
)

from app.schemas.project_member_schema import (
    ProjectMemberAdd,
    ProjectMemberBulkAdd,
    ProjectMemberUpdate,
    ProjectMemberResponse,
    ProjectMemberListResponse,
    ProjectMemberHistoryResponse,
    ProjectMemberHistoryListResponse,
)

from app.schemas.resource_tracking_schema import (
    ProjectAllocation,
    ResourceInfo,
    ResourceTrackingResponse,
    ResourceTrackingFilters,
)

__all__ = [
    # Auth schemas
    "TokenResponse",
    "LoginResponse",
    "UserInfo",
    "SessionResponse",
    "SessionListResponse",
    "MicrosoftUserProfile",
    "MessageResponse",
    # User schemas
    "UserProfileMixin",
    "TimestampMixin",
    "UserCreate",
    "UserUpdate",
    "UserRoleUpdate",
    "UserStatusUpdate",
    "UserBaseResponse",
    "UserResponse",
    "UserListResponse",
    "UserBasicInfo",
    # Practice schemas
    "PracticeCreate",
    "PracticeUpdate",
    "PracticeResponse",
    "PracticeListResponse",
    "PracticeHeadInfo",
    "PracticeHeadAssign",
    # Invitation schemas
    "InvitationCreate",
    "InvitationResponse",
    "InvitationListResponse",
    "RoleUpgradeEmail",
    # Client schemas
    "ClientCreate",
    "ClientUpdate",
    "ClientResponse",
    "ClientListResponse",
    "ClientDropdownResponse",
    "ClientPaginatedResponse",
    # Application schemas
    "ApplicationCreate",
    "ApplicationUpdate",
    "ApplicationResponse",
    "ApplicationWithKeyResponse",
    "ApplicationListResponse",
    "ApplicationDropdownResponse",
    "ApplicationSetupSummary",
    "ApplicationWithKeyAndSetupResponse",
    # Application Role schemas
    "ApplicationRoleCreate",
    "ApplicationRoleUpdate",
    "ApplicationRoleResponse",
    "ApplicationRoleListResponse",
    "ApplicationRoleDropdownResponse",
    "ApplicationRoleFailedItem",
    "ApplicationRoleBatchCreateResponse",
    # User Application Role schemas
    "UserApplicationRoleAssign",
    "UserApplicationRoleResponse",
    "UserApplicationRoleListResponse",
    "UserApplicationRoleWithDetails",
    "UserApplicationRoleUpdate",
    "UserApplicationRolePaginatedResponse",
    # Project schemas
    "ProjectCreate",
    "ProjectUpdate",
    "ProjectResponse",
    "ProjectListResponse",
    "ProjectDropdownResponse",
    "ProjectMemberInfo",
    "ProjectUserBasicInfo",
    "ClientBasicInfo",
    # Project Member schemas
    "ProjectMemberAdd",
    "ProjectMemberBulkAdd",
    "ProjectMemberUpdate",
    "ProjectMemberResponse",
    "ProjectMemberListResponse",
    "ProjectMemberHistoryResponse",
    "ProjectMemberHistoryListResponse",
    # Resource Tracking schemas
    "ProjectAllocation",
    "ResourceInfo",
    "ResourceTrackingResponse",
    "ResourceTrackingFilters",
]
