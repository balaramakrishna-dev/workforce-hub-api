"""
Project service.
Handles project CRUD operations.
"""
from datetime import datetime, timezone, date
from decimal import Decimal
from typing import Optional, Sequence, List
from uuid import UUID

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.project_model import Project, ProjectMember
from app.models.enums import ProjectStatus, ProjectPriority, ProjectMemberRole, ProjectBillingType
from app.schemas.project_schema import ProjectCreate, ProjectUpdate
from app.core.config import settings
from app.core.logging import get_logger
from app.services.project_member_service import project_member_service

logger = get_logger(__name__)


class ProjectService:

    # ─────────────────────────────────────────────────────────────────────────
    # CRUD Operations
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def create_project(
        db: AsyncSession,
        data: ProjectCreate,
        created_by: UUID
    ) -> Project:
        """
        Create a new project with delivery manager.
        Project manager, delivery manager, and technical manager are stored as
        direct references on the Project table - they are NOT added to project_members.
        """
        logger.info(f"Creating new project: name={data.name}, code={data.code}")

        # Create project
        project = Project(
            name=data.name,
            code=data.code.upper(),
            description=data.description,
            client_id=data.client_id,
            delivery_manager_id=data.delivery_manager_id,
            project_manager_id=data.project_manager_id,
            technical_manager_id=data.technical_manager_id,
            status=ProjectStatus(data.status) if data.status else ProjectStatus.ACTIVE,
            priority=ProjectPriority(data.priority) if data.priority else ProjectPriority.MEDIUM,
            billing_type=ProjectBillingType(data.billing_type) if data.billing_type else ProjectBillingType.BILLABLE,
            start_date=data.start_date,
            end_date=data.end_date,
            created_by=created_by
        )
        db.add(project)

        await db.commit()
        await db.refresh(project)

        # Reload with relationships
        project = await ProjectService.get_project_by_id(db, project.id)
        logger.info(f"Project created successfully: id={project.id}, code={project.code}")
        return project

    @staticmethod
    async def get_project_by_id(db: AsyncSession, project_id: UUID) -> Optional[Project]:
        """Get project by ID with all relationships."""
        logger.debug(f"Fetching project by id: {project_id}")
        result = await db.execute(
            select(Project)
            .options(
                selectinload(Project.client),
                selectinload(Project.delivery_manager),
                selectinload(Project.project_manager),
                selectinload(Project.technical_manager),
                selectinload(Project.creator),
                selectinload(Project.updater),
                selectinload(Project.members).selectinload(ProjectMember.user),
                selectinload(Project.members).selectinload(ProjectMember.substitute_user),
                selectinload(Project.members).selectinload(ProjectMember.assigner),
            )
            .where(Project.id == project_id, Project.is_deleted == False)
        )
        project = result.scalar_one_or_none()
        if not project:
            logger.warning(f"Project not found: id={project_id}")
        return project

    @staticmethod
    async def get_project_by_code(db: AsyncSession, code: str) -> Optional[Project]:
        """Get project by code."""
        result = await db.execute(
            select(Project)
            .where(Project.code == code.upper(), Project.is_deleted == False)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_all_projects(
        db: AsyncSession,
        include_inactive: bool = False,
        include_archived: bool = False,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        client_id: Optional[UUID] = None,
        delivery_manager_id: Optional[UUID] = None,
        search: Optional[str] = None
    ) -> Sequence[Project]:
        """Get all projects with filters."""
        query = (
            select(Project)
            .options(
                selectinload(Project.client),
                selectinload(Project.delivery_manager),
                selectinload(Project.project_manager),
                selectinload(Project.technical_manager),
                selectinload(Project.members),
            )
            .where(Project.is_deleted == False)
        )

        if not include_inactive:
            query = query.where(Project.is_active == True)

        if not include_archived:
            query = query.where(Project.status != ProjectStatus.ARCHIVED)

        if status:
            query = query.where(Project.status == ProjectStatus(status))

        if priority:
            query = query.where(Project.priority == ProjectPriority(priority))

        if client_id:
            query = query.where(Project.client_id == client_id)

        if delivery_manager_id:
            query = query.where(Project.delivery_manager_id == delivery_manager_id)

        if search:
            search_term = f"%{search}%"
            query = query.where(
                (Project.name.ilike(search_term)) |
                (Project.code.ilike(search_term)) |
                (Project.description.ilike(search_term))
            )

        query = query.order_by(Project.created_at.desc())
        result = await db.execute(query)
        return result.scalars().all()

    @staticmethod
    async def get_projects_by_user(
        db: AsyncSession,
        user_id: UUID,
        include_inactive: bool = False
    ) -> Sequence[Project]:
        """Get all projects where user is a member."""
        query = (
            select(Project)
            .options(
                selectinload(Project.client),
                selectinload(Project.delivery_manager),
                selectinload(Project.project_manager),
                selectinload(Project.technical_manager),
                selectinload(Project.members),
            )
            .where(
                Project.is_deleted == False,
                Project.id.in_(
                    select(ProjectMember.project_id)
                    .where(
                        ProjectMember.user_id == user_id,
                        ProjectMember.is_active == True
                    )
                )
            )
        )

        if not include_inactive:
            query = query.where(Project.is_active == True)

        query = query.order_by(Project.created_at.desc())
        result = await db.execute(query)
        return result.scalars().all()

    @staticmethod
    async def update_project(
        db: AsyncSession,
        project_id: UUID,
        data: ProjectUpdate,
        updated_by: UUID
    ) -> Optional[Project]:
        """
        Update project.
        If project end_date is set to today or past, or status changed to completed/archived,
        all active members will be closed with that end_date.
        """
        logger.info(f"Updating project: id={project_id}")

        project = await ProjectService.get_project_by_id(db, project_id)
        if not project:
            logger.warning(f"Cannot update project: Project not found with id={project_id}")
            return None

        # Store old values to detect changes
        old_status = project.status
        old_end_date = project.end_date

        update_data = data.model_dump(exclude_unset=True)

        if "code" in update_data and update_data["code"]:
            update_data["code"] = update_data["code"].upper()

        new_status = None
        if "status" in update_data and update_data["status"]:
            new_status = ProjectStatus(update_data["status"])
            update_data["status"] = new_status

        if "priority" in update_data and update_data["priority"]:
            update_data["priority"] = ProjectPriority(update_data["priority"])

        if "billing_type" in update_data and update_data["billing_type"]:
            update_data["billing_type"] = ProjectBillingType(update_data["billing_type"])

        for field, value in update_data.items():
            setattr(project, field, value)

        project.updated_by = updated_by

        # Check if we need to close all members
        # Close members if:
        # 1. Status changed to COMPLETED or ARCHIVED
        # 2. End date is set to today or past
        final_status = new_status if new_status else old_status
        final_end_date = update_data.get("end_date", old_end_date)

        should_close_members = False
        member_end_date = None

        # Check if status changed to completed/archived
        status_changed_to_closed = (
            new_status in [ProjectStatus.COMPLETED, ProjectStatus.ARCHIVED] and
            old_status not in [ProjectStatus.COMPLETED, ProjectStatus.ARCHIVED]
        )

        # Check if end_date was set/changed to today or past
        end_date_set_to_past = (
            "end_date" in update_data and
            final_end_date and
            final_end_date <= date.today() and
            (old_end_date is None or old_end_date > date.today())
        )

        if status_changed_to_closed:
            should_close_members = True
            member_end_date = final_end_date if final_end_date else date.today()
            project.is_active = False
            logger.info(f"Project status changed to {final_status.value}, closing all members")

        elif end_date_set_to_past:
            should_close_members = True
            member_end_date = final_end_date
            project.is_active = False
            logger.info(f"Project end_date set to {final_end_date}, closing all members")

        await db.commit()
        await db.refresh(project)

        # Close all members if needed (after commit to ensure project is updated)
        if should_close_members:
            closed_count = await project_member_service.close_all_active_members(
                db, project_id, member_end_date, updated_by
            )
            logger.info(f"Closed {closed_count} members for project {project_id}")

        project = await ProjectService.get_project_by_id(db, project_id)
        logger.info(f"Project updated successfully: id={project_id}, name={project.name}")
        return project

    @staticmethod
    async def delete_project(db: AsyncSession, project_id: UUID, deleted_by: UUID) -> bool:
        """Soft delete project."""
        logger.info(f"Deleting project: id={project_id}")
        result = await db.execute(
            update(Project)
            .where(Project.id == project_id, Project.is_deleted == False)
            .values(
                is_deleted=True,
                is_active=False,
                updated_by=deleted_by,
                updated_at=datetime.now(timezone.utc)
            )
        )
        await db.commit()

        if result.rowcount > 0:
            logger.info(f"Project deleted successfully: id={project_id}")
        else:
            logger.warning(f"Failed to delete project: id={project_id}")
        return result.rowcount > 0

    # ─────────────────────────────────────────────────────────────────────────
    # Validation Helpers
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    async def check_duplicate_name(
        db: AsyncSession,
        name: str,
        exclude_id: Optional[UUID] = None
    ) -> bool:
        """Check if project name already exists."""
        query = select(Project).where(
            Project.name == name,
            Project.is_deleted == False
        )
        if exclude_id:
            query = query.where(Project.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def check_duplicate_code(
        db: AsyncSession,
        code: str,
        exclude_id: Optional[UUID] = None
    ) -> bool:
        """Check if project code already exists."""
        query = select(Project).where(
            Project.code == code.upper(),
            Project.is_deleted == False
        )
        if exclude_id:
            query = query.where(Project.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def generate_project_code(db: AsyncSession, practice_code: str) -> str:
        """
        Generate unique project code in format: {PROJECT_CODE_PREFIX}-{PRACTICE_CODE}-{NUMBER}
        Example (prefix "NWT"): NWT-ENG-001, NWT-DEV-002
        """
        prefix = f"{settings.PROJECT_CODE_PREFIX.upper()}-{practice_code.upper()}"

        # Find the highest existing number for this practice
        result = await db.execute(
            select(Project.code)
            .where(
                Project.code.like(f"{prefix}-%"),
                Project.is_deleted == False
            )
            .order_by(Project.code.desc())
        )
        existing_codes = result.scalars().all()

        # Extract the highest number
        max_number = 0
        for code in existing_codes:
            try:
                # Extract number from code like NWT-ENG-001
                parts = code.split("-")
                if len(parts) == 3:
                    num = int(parts[2])
                    if num > max_number:
                        max_number = num
            except (ValueError, IndexError):
                continue

        # Generate next number
        next_number = max_number + 1
        new_code = f"{prefix}-{next_number:03d}"

        logger.info(f"Generated project code: {new_code}")
        return new_code


project_service = ProjectService()