"""
Resource Tracking service.
Handles resource tracking analytics operations.
"""
from typing import Optional, List
from uuid import UUID

from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.user_model import User
from app.models.project_model import ProjectMember, Project
from app.models.practice_model import Practice
from app.schemas.resource_tracking_schema import (
    ResourceInfo,
    ProjectAllocation,
    ClientProjectInfo,
    ResourceTrackingResponse,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


class ResourceTrackingService:

    @staticmethod
    async def get_resource_tracking(
        db: AsyncSession,
        practice_id: Optional[UUID] = None,
        allocation_type: Optional[str] = None,
        project_id: Optional[UUID] = None,
        is_active: Optional[bool] = None,
        search: Optional[str] = None,
        include_unassigned: bool = True,
        page: int = 1,
        page_size: int = 20
    ) -> ResourceTrackingResponse:
        """
        Get resource tracking data showing all users with their project allocations.
        Includes users without any project assignments when include_unassigned is True.
        """
        logger.info(f"Fetching resource tracking data with filters: practice_id={practice_id}, "
                    f"allocation_type={allocation_type}, project_id={project_id}, is_active={is_active}, "
                    f"page={page}, page_size={page_size}")

        # Build user query
        user_query = (
            select(User)
            .options(selectinload(User.practice))
            .where(User.is_deleted == False)
        )

        # Apply user filters
        if practice_id:
            user_query = user_query.where(User.practice_id == practice_id)

        if is_active is not None:
            user_query = user_query.where(User.is_active == is_active)

        if search:
            search_pattern = f"%{search}%"
            user_query = user_query.where(
                or_(
                    User.display_name.ilike(search_pattern),
                    User.email.ilike(search_pattern)
                )
            )

        user_query = user_query.order_by(User.display_name)
        users_result = await db.execute(user_query)
        users = users_result.scalars().all()

        # Get all active project memberships for these users
        user_ids = [u.id for u in users]

        if not user_ids:
            return ResourceTrackingResponse(
                resources=[],
                total=0,
                page=page,
                page_size=page_size,
                total_pages=0,
                has_next=False,
                has_previous=False,
                filters_applied=ResourceTrackingService._build_filters_dict(
                    practice_id, allocation_type, project_id, is_active, search, include_unassigned
                )
            )

        # Build membership query
        membership_query = (
            select(ProjectMember)
            .options(
                selectinload(ProjectMember.project).selectinload(Project.client),
                selectinload(ProjectMember.substitute_user),
            )
            .join(Project, ProjectMember.project_id == Project.id)
            .where(
                ProjectMember.user_id.in_(user_ids),
                ProjectMember.is_active == True,
                Project.is_deleted == False,
                Project.is_active == True
            )
        )

        # Apply project and allocation filters
        if project_id:
            membership_query = membership_query.where(ProjectMember.project_id == project_id)

        if allocation_type:
            membership_query = membership_query.where(
                ProjectMember.allocation_type == allocation_type
            )

        memberships_result = await db.execute(membership_query)
        memberships = memberships_result.scalars().all()

        # Group memberships by user
        user_memberships: dict[UUID, List[ProjectMember]] = {}
        for membership in memberships:
            if membership.user_id not in user_memberships:
                user_memberships[membership.user_id] = []
            user_memberships[membership.user_id].append(membership)

        # Build response
        resources = []
        for user in users:
            user_allocs = user_memberships.get(user.id, [])

            # Skip users with no allocations if filtering by project or allocation_type
            # and include_unassigned is False
            if not include_unassigned and not user_allocs:
                continue

            # If filtering by project_id or allocation_type, only include users with matching allocations
            if (project_id or allocation_type) and not user_allocs:
                continue

            allocations = []
            client_projects = []
            billable_count = 0
            buffer_count = 0
            contract_buffer_count = 0

            for membership in user_allocs:
                alloc_type = membership.allocation_type.value
                project = membership.project

                allocation = ProjectAllocation(
                    project_id=membership.project_id,
                    project_name=project.name,
                    project_code=project.code,
                    role=membership.role.value,
                    allocation_type=alloc_type,
                    substitute_user_id=membership.substitute_user_id,
                    substitute_user_name=membership.substitute_user.display_name if membership.substitute_user else None,
                    assigned_at=membership.assigned_at
                )
                allocations.append(allocation)

                # Build client-project pair
                client_project = ClientProjectInfo(
                    client_name=project.client.name if project.client else None,
                    project_name=project.name
                )
                client_projects.append(client_project)

                # Count allocation types
                if alloc_type == "billable":
                    billable_count += 1
                elif alloc_type == "buffer":
                    buffer_count += 1
                elif alloc_type == "contract_buffer":
                    contract_buffer_count += 1

            resource = ResourceInfo(
                user_id=user.id,
                display_name=user.display_name,
                email=user.email,
                practice_id=user.practice_id,
                practice_code=user.practice.code if user.practice else None,
                is_active=user.is_active,
                client_projects=client_projects,
                allocations=allocations,
                total_allocations=len(allocations),
                billable_count=billable_count,
                buffer_count=buffer_count,
                contract_buffer_count=contract_buffer_count
            )
            resources.append(resource)

        # Calculate pagination
        total = len(resources)
        total_pages = (total + page_size - 1) // page_size if total > 0 else 0
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_resources = resources[start_idx:end_idx]

        return ResourceTrackingResponse(
            resources=paginated_resources,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_previous=page > 1,
            filters_applied=ResourceTrackingService._build_filters_dict(
                practice_id, allocation_type, project_id, is_active, search, include_unassigned
            )
        )

    @staticmethod
    def _build_filters_dict(
        practice_id: Optional[UUID],
        allocation_type: Optional[str],
        project_id: Optional[UUID],
        is_active: Optional[bool],
        search: Optional[str],
        include_unassigned: bool
    ) -> dict:
        """Build filters dictionary for response."""
        filters = {}
        if practice_id:
            filters["practice_id"] = str(practice_id)
        if allocation_type:
            filters["allocation_type"] = allocation_type
        if project_id:
            filters["project_id"] = str(project_id)
        if is_active is not None:
            filters["is_active"] = is_active
        if search:
            filters["search"] = search
        filters["include_unassigned"] = include_unassigned
        return filters


resource_tracking_service = ResourceTrackingService()
