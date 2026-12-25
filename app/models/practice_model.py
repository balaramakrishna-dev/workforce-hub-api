from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import String, Boolean, Integer, DateTime, ForeignKey, Text, Index, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

class Practice(Base):
    __tablename__ = "practices"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.uuid_generate_v4())
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#3B82F6")
    practice_head_id: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    head_assigned_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    practice_head: Mapped[Optional["User"]] = relationship("User", foreign_keys=[practice_head_id], back_populates="headed_practices")
    head_assigner: Mapped[Optional["User"]] = relationship("User", foreign_keys=[head_assigned_by], backref="assigned_practice_heads")
    creator: Mapped[Optional["User"]] = relationship("User", foreign_keys=[created_by], backref="created_practices")
    updater: Mapped[Optional["User"]] = relationship("User", foreign_keys=[updated_by], backref="updated_practices")

    __table_args__ = (
        Index("idx_practice_name", "name"),
        Index("idx_practice_code", "code"),
        Index("idx_practice_head_id", "practice_head_id"),
        Index("idx_practice_is_active", "is_active"),
        Index("uq_practice_name_active", "name", unique=True, postgresql_where=(is_deleted == False)),
        Index("uq_practice_code_active", "code", unique=True, postgresql_where=(is_deleted == False)),
    )

    def __repr__(self) -> str:
        return f"<Practice(id={self.id}, name={self.name}, code={self.code})>"
