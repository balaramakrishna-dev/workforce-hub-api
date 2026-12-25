from datetime import datetime
from typing import Optional, TYPE_CHECKING
from uuid import UUID

from sqlalchemy import String, DateTime, ForeignKey, Enum, Index, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.enums import UserRole, InvitationStatus

if TYPE_CHECKING:
    from app.models.practice_model import Practice
    from app.models.user_model import User

class Invitation(Base):
    __tablename__ = "invitations"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.uuid_generate_v4())
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    invited_role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"), nullable=False)
    practice_id: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True),
                                                        ForeignKey("practices.id", ondelete="SET NULL"), nullable=True)
    invited_by: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                             nullable=False)
    token: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    status: Mapped[InvitationStatus] = mapped_column(Enum(InvitationStatus, name="invitation_status"), nullable=False,
                                                     server_default="pending")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    practice: Mapped[Optional["Practice"]] = relationship("Practice", backref="invitations")
    inviter: Mapped["User"] = relationship("User", backref="sent_invitations")

    __table_args__ = (
        Index("idx_invitation_email", "email"),
        Index("idx_invitation_token", "token"),
        Index("idx_invitation_status", "status"),
        Index("idx_invitation_expires_at", "expires_at"),
    )

    def __repr__(self) -> str:
        return f"<Invitation(id={self.id}, email={self.email}, role={self.invited_role})>"
