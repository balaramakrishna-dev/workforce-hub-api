from datetime import datetime
from typing import Optional, List, TYPE_CHECKING
from uuid import UUID

from sqlalchemy import String, Boolean, DateTime, ForeignKey, Text, Index, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.user_model import User


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.uuid_generate_v4())
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    sub_heading: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    base_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    api_key_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    api_key_prefix: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    api_key_created_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    creator: Mapped[Optional["User"]] = relationship("User", foreign_keys=[created_by], backref="created_applications")
    updater: Mapped[Optional["User"]] = relationship("User", foreign_keys=[updated_by], backref="updated_applications")
    roles: Mapped[List["ApplicationRole"]] = relationship("ApplicationRole", back_populates="application", cascade="all, delete-orphan")
    user_roles: Mapped[List["UserApplicationRole"]] = relationship("UserApplicationRole", back_populates="application", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_application_name", "name"),
        Index("idx_application_code", "code"),
        Index("idx_application_api_key_prefix", "api_key_prefix"),
        Index("idx_application_is_active", "is_active"),
        Index("idx_application_is_deleted", "is_deleted"),
        Index("uq_application_code_active", "code", unique=True, postgresql_where=text("is_deleted = false")),
    )

    def __repr__(self) -> str:
        return f"<Application(id={self.id}, name={self.name}, code={self.code})>"


class ApplicationRole(Base):
    __tablename__ = "application_roles"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.uuid_generate_v4())
    application_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    role_name: Mapped[str] = mapped_column(String(100), nullable=False)
    role_code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    application: Mapped["Application"] = relationship("Application", back_populates="roles")
    creator: Mapped[Optional["User"]] = relationship("User", foreign_keys=[created_by], backref="created_app_roles")
    updater: Mapped[Optional["User"]] = relationship("User", foreign_keys=[updated_by], backref="updated_app_roles")
    user_assignments: Mapped[List["UserApplicationRole"]] = relationship("UserApplicationRole", back_populates="application_role", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_app_role_application_id", "application_id"),
        Index("idx_app_role_code", "role_code"),
        Index("idx_app_role_is_default", "is_default"),
        Index("idx_app_role_is_active", "is_active"),
        Index("idx_app_role_is_deleted", "is_deleted"),
        Index("uq_app_role_code_active", "application_id", "role_code", unique=True, postgresql_where=text("is_deleted = false")),
    )

    def __repr__(self) -> str:
        return f"<ApplicationRole(id={self.id}, role_name={self.role_name}, role_code={self.role_code})>"


class UserApplicationRole(Base):
    __tablename__ = "user_application_roles"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.uuid_generate_v4())
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    application_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    application_role_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("application_roles.id", ondelete="CASCADE"), nullable=False)
    assigned_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], backref="app_role_assignments")
    application: Mapped["Application"] = relationship("Application", back_populates="user_roles")
    application_role: Mapped["ApplicationRole"] = relationship("ApplicationRole", back_populates="user_assignments")
    assigner: Mapped[Optional["User"]] = relationship("User", foreign_keys=[assigned_by], backref="assigned_user_app_roles")

    __table_args__ = (
        Index("idx_user_app_role_user_id", "user_id"),
        Index("idx_user_app_role_application_id", "application_id"),
        Index("idx_user_app_role_role_id", "application_role_id"),
        Index("idx_user_app_role_is_active", "is_active"),
        Index("uq_user_app_role", "user_id", "application_id", unique=True, postgresql_where=text("is_active = true")),
    )

    def __repr__(self) -> str:
        return f"<UserApplicationRole(id={self.id}, user_id={self.user_id}, application_id={self.application_id})>"