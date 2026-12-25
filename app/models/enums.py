from enum import Enum as PyEnum


class SystemRole(str, PyEnum):
    """System-wide roles"""
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    TECHNICAL_MANAGER = "technical_manager"
    TECHNICAL_LEAD = "technical_lead"
    EMPLOYEE = "employee"


class MatchType(str, PyEnum):
    """Job title match type"""
    EXACT = "exact"
    CONTAINS = "contains"
    DEFAULT = "default"


class SessionStatus(str, PyEnum):
    """User session status"""
    ACTIVE = "active"
    REVOKED = "revoked"


class InvitationStatus(str, PyEnum):
    """Invitation status"""
    PENDING = "pending"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


# Keep for backward compatibility, will be replaced by SystemRole
class UserRole(str, PyEnum):
    """Global system-level roles"""
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    TECHNICAL_MANAGER = "technical_manager"
    TECHNICAL_LEAD = "technical_lead"
    PRACTICE_HEAD = "practice_head"
    EMPLOYEE = "employee"


class ProjectStatus(str, PyEnum):
    """Project status"""
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class ProjectPriority(str, PyEnum):
    """Project priority"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ProjectMemberRole(str, PyEnum):
    """Project member role"""
    PROJECT_MANAGER = "project_manager"
    TECHNICAL_MANAGER = "technical_manager"
    PROJECT_LEAD = "project_lead"
    PROJECT_MEMBER = "project_member"
    VIEWER = "viewer"


class ProjectBillingType(str, PyEnum):
    """Project billing type"""
    BILLABLE = "billable"
    PARTIAL_BILLABLE = "partial_billable"
    NON_BILLABLE = "non_billable"


class MemberAllocationType(str, PyEnum):
    """Member allocation type in project"""
    BILLABLE = "billable"
    BUFFER = "buffer"
    CONTRACT_BUFFER = "contract_buffer"


class MemberHistoryAction(str, PyEnum):
    """Member history action type"""
    JOINED = "joined"
    LEFT = "left"
    ROLE_CHANGED = "role_changed"
    ALLOCATION_CHANGED = "allocation_changed"