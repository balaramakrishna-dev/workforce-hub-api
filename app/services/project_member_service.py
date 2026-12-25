"""
Project Member service.
Handles project member operations.
"""
from datetime import datetime, timezone, date
from typing import Optional, Sequence, List
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.project_model import ProjectMember, ProjectMemberHistory
from app.models.enums import ProjectMemberRole, MemberAllocationType, MemberHistoryAction
from app.schemas.project_member_schema import ProjectMemberAdd
from app.core.logging import get_logger

logger = get_logger(__name__)


class ProjectMemberService:

    # ─────────────────────────────────────────────────────────────────────────
    # CRUD Operations
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def add_member_to_project(
        db: AsyncSession,
        project_id: UUID,
        user_id: UUID,
        role: str,
        allocation_type: str,
        assigned_by: UUID,
        substitute_user_id: Optional[UUID] = None
    ) -> ProjectMember:
        """Add a member to a project."""
        logger.info(f"Adding member to project: project_id={project_id}, user_id={user_id}, role={role}, allocation={allocation_type}")

        today = date.today()
        project_member = ProjectMember(
            project_id=project_id,
            user_id=user_id,
            role=ProjectMemberRole(role),
            allocation_type=MemberAllocationType(allocation_type),
            substitute_user_id=substitute_user_id,
            assigned_by=assigned_by,
            start_date=today
        )
        db.add(project_member)
        await db.flush()

        # Record history
        history = ProjectMemberHistory(
            project_id=project_id,
            user_id=user_id,
            action=MemberHistoryAction.JOINED,
            new_role=role,
            new_allocation_type=allocation_type,
            start_date=today,
            performed_by=assigned_by
        )
        db.add(history)

        await db.commit()
        await db.refresh(project_member)

        project_member = await ProjectMemberService.get_member_by_id(db, project_member.id)
        logger.info(f"Member added to project successfully: id={project_member.id}")
        return project_member

    @staticmethod
    async def add_members_bulk(
        db: AsyncSession,
        project_id: UUID,
        members: List[ProjectMemberAdd],
        assigned_by: UUID
    ) -> List[ProjectMember]:
        """Add multiple members to a project."""
        logger.info(f"Adding {len(members)} members to project: project_id={project_id}")

        added_members = []
        today = date.today()
        for member_data in members:
            project_member = ProjectMember(
                project_id=project_id,
                user_id=member_data.user_id,
                role=ProjectMemberRole(member_data.role),
                allocation_type=MemberAllocationType(member_data.allocation_type),
                substitute_user_id=member_data.substitute_user_id,
                assigned_by=assigned_by,
                start_date=today
            )
            db.add(project_member)
            added_members.append(project_member)

            # Record history
            history = ProjectMemberHistory(
                project_id=project_id,
                user_id=member_data.user_id,
                action=MemberHistoryAction.JOINED,
                new_role=member_data.role,
                new_allocation_type=member_data.allocation_type,
                start_date=today,
                performed_by=assigned_by
            )
            db.add(history)

        await db.commit()

        # Refresh all members
        result = []
        for member in added_members:
            await db.refresh(member)
            refreshed = await ProjectMemberService.get_member_by_id(db, member.id)
            result.append(refreshed)

        logger.info(f"{len(result)} members added to project successfully")
        return result

    @staticmethod
    async def get_member_by_id(db: AsyncSession, member_id: UUID) -> Optional[ProjectMember]:
        """Get project member by ID."""
        result = await db.execute(
            select(ProjectMember)
            .options(
                selectinload(ProjectMember.user),
                selectinload(ProjectMember.substitute_user),
                selectinload(ProjectMember.assigner),
            )
            .where(ProjectMember.id == member_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_project_member(
        db: AsyncSession,
        project_id: UUID,
        user_id: UUID
    ) -> Optional[ProjectMember]:
        """Get active project member."""
        result = await db.execute(
            select(ProjectMember)
            .options(
                selectinload(ProjectMember.user),
                selectinload(ProjectMember.substitute_user),
                selectinload(ProjectMember.assigner),
            )
            .where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == user_id,
                ProjectMember.is_active == True
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_members_by_project(
        db: AsyncSession,
        project_id: UUID,
        include_inactive: bool = False,
        role: Optional[str] = None,
        allocation_type: Optional[str] = None
    ) -> Sequence[ProjectMember]:
        """Get all members of a project."""
        query = (
            select(ProjectMember)
            .options(
                selectinload(ProjectMember.user),
                selectinload(ProjectMember.substitute_user),
                selectinload(ProjectMember.assigner),
            )
            .where(ProjectMember.project_id == project_id)
        )

        if not include_inactive:
            query = query.where(ProjectMember.is_active == True)

        if role:
            query = query.where(ProjectMember.role == ProjectMemberRole(role))

        if allocation_type:
            query = query.where(ProjectMember.allocation_type == MemberAllocationType(allocation_type))

        query = query.order_by(ProjectMember.role, ProjectMember.assigned_at)
        result = await db.execute(query)
        return result.scalars().all()

    @staticmethod
    async def update_member(
        db: AsyncSession,
        project_id: UUID,
        user_id: UUID,
        updated_by: UUID,
        new_role: Optional[str] = None,
        new_allocation_type: Optional[str] = None,
        new_substitute_user_id: Optional[UUID] = None
    ) -> Optional[ProjectMember]:
        """Update member's role and/or allocation in a project."""
        logger.info(f"Updating member: project_id={project_id}, user_id={user_id}")

        member = await ProjectMemberService.get_project_member(db, project_id, user_id)
        if not member:
            logger.warning("Cannot update member: Member not found")
            return None

        old_role = member.role.value
        old_allocation = member.allocation_type.value

        # Update role if provided
        if new_role and new_role != old_role:
            member.role = ProjectMemberRole(new_role)
            history = ProjectMemberHistory(
                project_id=project_id,
                user_id=user_id,
                action=MemberHistoryAction.ROLE_CHANGED,
                old_role=old_role,
                new_role=new_role,
                start_date=member.start_date,
                performed_by=updated_by
            )
            db.add(history)

        # Update allocation if provided
        if new_allocation_type and new_allocation_type != old_allocation:
            member.allocation_type = MemberAllocationType(new_allocation_type)
            history = ProjectMemberHistory(
                project_id=project_id,
                user_id=user_id,
                action=MemberHistoryAction.ALLOCATION_CHANGED,
                old_allocation_type=old_allocation,
                new_allocation_type=new_allocation_type,
                start_date=member.start_date,
                performed_by=updated_by
            )
            db.add(history)

        # Update substitute user if provided
        if new_substitute_user_id is not None:
            member.substitute_user_id = new_substitute_user_id

        member.updated_at = datetime.now(timezone.utc)

        await db.commit()
        await db.refresh(member)

        member = await ProjectMemberService.get_member_by_id(db, member.id)
        logger.info(f"Member updated successfully: id={member.id}")
        return member

    @staticmethod
    async def update_member_role(
        db: AsyncSession,
        project_id: UUID,
        user_id: UUID,
        new_role: str
    ) -> Optional[ProjectMember]:
        """Update member's role in a project (backward compatibility)."""
        return await ProjectMemberService.update_member(
            db=db,
            project_id=project_id,
            user_id=user_id,
            updated_by=user_id,
            new_role=new_role
        )

    @staticmethod
    async def remove_member_from_project(
        db: AsyncSession,
        project_id: UUID,
        user_id: UUID,
        removed_by: Optional[UUID] = None
    ) -> bool:
        """Remove member from project (soft delete)."""
        logger.info(f"Removing member from project: project_id={project_id}, user_id={user_id}")

        # Get member first to record history
        member = await ProjectMemberService.get_project_member(db, project_id, user_id)
        if not member:
            logger.warning("Failed to remove member: Member not found")
            return False

        # Record history
        history = ProjectMemberHistory(
            project_id=project_id,
            user_id=user_id,
            action=MemberHistoryAction.LEFT,
            old_role=member.role.value,
            old_allocation_type=member.allocation_type.value,
            start_date=member.start_date,
            end_date=date.today(),
            performed_by=removed_by
        )
        db.add(history)

        result = await db.execute(
            update(ProjectMember)
            .where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == user_id,
                ProjectMember.is_active == True
            )
            .values(
                is_active=False,
                end_date=date.today(),
                updated_at=datetime.now(timezone.utc)
            )
        )
        await db.commit()

        if result.rowcount > 0:
            logger.info("Member removed from project successfully")
        else:
            logger.warning("Failed to remove member from project")
        return result.rowcount > 0

    @staticmethod
    async def close_all_active_members(
        db: AsyncSession,
        project_id: UUID,
        end_date: date,
        performed_by: Optional[UUID] = None
    ) -> int:
        """
        Close all active members of a project when project ends.
        Sets end_date and is_active=False for all active members.
        Returns the number of members closed.
        """
        logger.info(f"Closing all active members for project: project_id={project_id}, end_date={end_date}")

        # Get all active members first to record history
        active_members = await ProjectMemberService.get_members_by_project(db, project_id, include_inactive=False)

        if not active_members:
            logger.info("No active members to close")
            return 0

        # Record LEFT history for each member
        for member in active_members:
            history = ProjectMemberHistory(
                project_id=project_id,
                user_id=member.user_id,
                action=MemberHistoryAction.LEFT,
                old_role=member.role.value,
                old_allocation_type=member.allocation_type.value,
                start_date=member.start_date,
                end_date=end_date,
                performed_by=performed_by,
                notes="Project ended"
            )
            db.add(history)

        # Update all active members
        result = await db.execute(
            update(ProjectMember)
            .where(
                ProjectMember.project_id == project_id,
                ProjectMember.is_active == True
            )
            .values(
                is_active=False,
                end_date=end_date,
                updated_at=datetime.now(timezone.utc)
            )
        )
        await db.commit()

        logger.info(f"Closed {result.rowcount} members for project {project_id}")
        return result.rowcount

    # ─────────────────────────────────────────────────────────────────────────
    # Validation Helpers
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def check_member_already_added(
        db: AsyncSession,
        project_id: UUID,
        user_id: UUID
    ) -> bool:
        """Check if user is already a member of the project."""
        result = await db.execute(
            select(ProjectMember)
            .where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == user_id,
                ProjectMember.is_active == True
            )
        )
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def check_members_already_added(
        db: AsyncSession,
        project_id: UUID,
        user_ids: List[UUID]
    ) -> List[UUID]:
        """Check which users are already members. Returns list of already added user IDs."""
        result = await db.execute(
            select(ProjectMember.user_id)
            .where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id.in_(user_ids),
                ProjectMember.is_active == True
            )
        )
        return [row[0] for row in result.fetchall()]

    # ─────────────────────────────────────────────────────────────────────────
    # History Operations
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def get_member_history(
        db: AsyncSession,
        project_id: UUID,
        user_id: Optional[UUID] = None,
        action: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> tuple[Sequence[ProjectMemberHistory], int]:
        """Get member history for a project with optional filters."""
        query = (
            select(ProjectMemberHistory)
            .options(
                selectinload(ProjectMemberHistory.user),
                selectinload(ProjectMemberHistory.performer),
            )
            .where(ProjectMemberHistory.project_id == project_id)
        )

        if user_id:
            query = query.where(ProjectMemberHistory.user_id == user_id)

        if action:
            query = query.where(ProjectMemberHistory.action == MemberHistoryAction(action))

        # Get total count
        count_query = select(ProjectMemberHistory).where(ProjectMemberHistory.project_id == project_id)
        if user_id:
            count_query = count_query.where(ProjectMemberHistory.user_id == user_id)
        if action:
            count_query = count_query.where(ProjectMemberHistory.action == MemberHistoryAction(action))

        from sqlalchemy import func as sql_func
        count_result = await db.execute(select(sql_func.count()).select_from(count_query.subquery()))
        total = count_result.scalar() or 0

        # Get paginated results
        query = query.order_by(ProjectMemberHistory.performed_at.desc())
        query = query.offset(offset).limit(limit)

        result = await db.execute(query)
        return result.scalars().all(), total

    @staticmethod
    async def get_user_project_history(
        db: AsyncSession,
        user_id: UUID,
        limit: int = 50,
        offset: int = 0
    ) -> tuple[Sequence[ProjectMemberHistory], int]:
        """Get all project membership history for a user."""
        query = (
            select(ProjectMemberHistory)
            .options(
                selectinload(ProjectMemberHistory.project),
                selectinload(ProjectMemberHistory.performer),
            )
            .where(ProjectMemberHistory.user_id == user_id)
        )

        # Get total count
        from sqlalchemy import func as sql_func
        count_result = await db.execute(
            select(sql_func.count())
            .select_from(ProjectMemberHistory)
            .where(ProjectMemberHistory.user_id == user_id)
        )
        total = count_result.scalar() or 0

        # Get paginated results
        query = query.order_by(ProjectMemberHistory.performed_at.desc())
        query = query.offset(offset).limit(limit)

        result = await db.execute(query)
        return result.scalars().all(), total


project_member_service = ProjectMemberService()