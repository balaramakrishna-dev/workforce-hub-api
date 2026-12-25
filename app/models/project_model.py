"""
Project models.
Handles projects, project-practice mapping, and project members.
"""
from datetime import datetime, date
from typing import Optional, List, TYPE_CHECKING
from uuid import UUID

from sqlalchemy import String, Boolean, DateTime, Date, ForeignKey, Text, Index, Enum, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.enums import (
    ProjectStatus,
    ProjectPriority,
    ProjectMemberRole,
    ProjectBillingType,
    MemberAllocationType,
    MemberHistoryAction,
)

if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.practice_model import Practice
    from app.models.client_model import Client


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.uuid_generate_v4())
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    client_id: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("clients.id", ondelete="SET NULL"), nullable=True)
    delivery_manager_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    project_manager_id: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    technical_manager_id: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[ProjectStatus] = mapped_column(Enum(ProjectStatus, name="project_status"), nullable=False, default=ProjectStatus.ACTIVE)
    priority: Mapped[ProjectPriority] = mapped_column(Enum(ProjectPriority, name="project_priority"), nullable=False, default=ProjectPriority.MEDIUM)
    billing_type: Mapped[ProjectBillingType] = mapped_column(Enum(ProjectBillingType, name="project_billing_type"), nullable=False, default=ProjectBillingType.BILLABLE)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    # Relationships
    client: Mapped[Optional["Client"]] = relationship("Client", foreign_keys=[client_id], backref="projects")
    delivery_manager: Mapped["User"] = relationship("User", foreign_keys=[delivery_manager_id], backref="delivery_projects")
    project_manager: Mapped[Optional["User"]] = relationship("User", foreign_keys=[project_manager_id], backref="managed_projects")
    technical_manager: Mapped[Optional["User"]] = relationship("User", foreign_keys=[technical_manager_id], backref="technical_projects")
    creator: Mapped[Optional["User"]] = relationship("User", foreign_keys=[created_by], backref="created_projects")
    updater: Mapped[Optional["User"]] = relationship("User", foreign_keys=[updated_by], backref="updated_projects")
    practices: Mapped[List["ProjectPractice"]] = relationship("ProjectPractice", back_populates="project", cascade="all, delete-orphan")
    members: Mapped[List["ProjectMember"]] = relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_project_name", "name"),
        Index("idx_project_code", "code"),
        Index("idx_project_client_id", "client_id"),
        Index("idx_project_delivery_manager_id", "delivery_manager_id"),
        Index("idx_project_project_manager_id", "project_manager_id"),
        Index("idx_project_technical_manager_id", "technical_manager_id"),
        Index("idx_project_status", "status"),
        Index("idx_project_priority", "priority"),
        Index("idx_project_is_active", "is_active"),
        Index("idx_project_is_deleted", "is_deleted"),
        Index("uq_project_code_active", "code", unique=True, postgresql_where=text("is_deleted = false")),
    )

    def __repr__(self) -> str:
        return f"<Project(id={self.id}, name={self.name}, code={self.code})>"


class ProjectPractice(Base):
    __tablename__ = "project_practices"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.uuid_generate_v4())
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    practice_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("practices.id", ondelete="CASCADE"), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    added_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="practices")
    practice: Mapped["Practice"] = relationship("Practice", backref="project_associations")
    adder: Mapped[Optional["User"]] = relationship("User", foreign_keys=[added_by], backref="added_project_practices")

    __table_args__ = (
        Index("idx_project_practice_project_id", "project_id"),
        Index("idx_project_practice_practice_id", "practice_id"),
        Index("idx_project_practice_is_primary", "is_primary"),
        Index("idx_project_practice_is_active", "is_active"),
        Index("uq_project_practice", "project_id", "practice_id", unique=True, postgresql_where=text("is_active = true")),
    )

    def __repr__(self) -> str:
        return f"<ProjectPractice(id={self.id}, project_id={self.project_id}, practice_id={self.practice_id}, is_primary={self.is_primary})>"


class ProjectMember(Base):
    __tablename__ = "project_members"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.uuid_generate_v4())
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[ProjectMemberRole] = mapped_column(Enum(ProjectMemberRole, name="project_member_role"), nullable=False, default=ProjectMemberRole.PROJECT_MEMBER)
    allocation_type: Mapped[MemberAllocationType] = mapped_column(Enum(MemberAllocationType, name="member_allocation_type"), nullable=False, default=MemberAllocationType.BILLABLE)
    substitute_user_id: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    start_date: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="members")
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], backref="project_memberships")
    substitute_user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[substitute_user_id], backref="substitute_memberships")
    assigner: Mapped[Optional["User"]] = relationship("User", foreign_keys=[assigned_by], backref="assigned_project_members")

    __table_args__ = (
        Index("idx_project_member_project_id", "project_id"),
        Index("idx_project_member_user_id", "user_id"),
        Index("idx_project_member_role", "role"),
        Index("idx_project_member_allocation_type", "allocation_type"),
        Index("idx_project_member_is_active", "is_active"),
        Index("uq_project_member", "project_id", "user_id", unique=True, postgresql_where=text("is_active = true")),
    )

    def __repr__(self) -> str:
        return f"<ProjectMember(id={self.id}, project_id={self.project_id}, user_id={self.user_id}, role={self.role})>"


class ProjectMemberHistory(Base):
    __tablename__ = "project_member_history"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.uuid_generate_v4())
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    action: Mapped[MemberHistoryAction] = mapped_column(Enum(MemberHistoryAction, name="member_history_action"), nullable=False)
    old_role: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    new_role: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    old_allocation_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    new_allocation_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    performed_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    project: Mapped["Project"] = relationship("Project", backref="member_history")
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], backref="project_membership_history")
    performer: Mapped[Optional["User"]] = relationship("User", foreign_keys=[performed_by], backref="performed_member_actions")

    __table_args__ = (
        Index("idx_member_history_project_id", "project_id"),
        Index("idx_member_history_user_id", "user_id"),
        Index("idx_member_history_action", "action"),
        Index("idx_member_history_performed_at", "performed_at"),
    )

    def __repr__(self) -> str:
        return f"<ProjectMemberHistory(id={self.id}, project_id={self.project_id}, user_id={self.user_id}, action={self.action})>"