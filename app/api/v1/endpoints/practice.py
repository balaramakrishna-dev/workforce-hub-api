from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import get_current_user, require_super_admin
from app.core.logging import get_logger
from app.models.user_model import User
from app.models.enums import UserRole
from app.schemas.practice_schema import (
    PracticeCreate,
    PracticeUpdate,
    PracticeHeadAssign,
    PracticeResponse,
    PracticeListResponse,
)
from app.services.practice_service import practice_service
from app.services.user_service import user_service

logger = get_logger(__name__)

router = APIRouter(prefix="/practices", tags=["Practices"])


@router.post("", response_model=PracticeResponse)
async def create_practice(
    data: PracticeCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Create a new practice with mandatory practice head (by email). Only super_admin can access."""
    logger.info(f"Create practice request: name={data.name}, code={data.code}, head_email={data.practice_head_email}, user_id={current_user.id}")

    # Check duplicate name
    if await practice_service.check_duplicate_name(db, data.name):
        logger.warning(f"Practice creation failed: Name '{data.name}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"A practice with the name '{data.name}' already exists. Please choose a different name."}
        )

    # Check duplicate code
    if await practice_service.check_duplicate_code(db, data.code):
        logger.warning(f"Practice creation failed: Code '{data.code.upper()}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"A practice with the code '{data.code.upper()}' already exists. Please choose a different code."}
        )

    # Check if user exists with this email
    practice_head = await user_service.get_user_by_email(db, data.practice_head_email)

    if practice_head:
        # User exists - validate and assign
        if not practice_head.is_active:
            logger.warning(f"Practice creation failed: Practice head {data.practice_head_email} is inactive")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": "Cannot assign inactive user as practice head."}
            )

        # Update user role to PRACTICE_HEAD if currently EMPLOYEE
        if practice_head.user_role == UserRole.EMPLOYEE:
            await user_service.update_user_role(db, practice_head.id, UserRole.PRACTICE_HEAD)
            logger.info(f"User role upgraded: user_id={practice_head.id}, employee → practice_head")

        practice = await practice_service.create_practice(db, data, practice_head.id, current_user.id)
        logger.info(f"Practice created successfully: id={practice.id}, name={practice.name}, head={practice_head.id}")

    else:
        # User does not exist - create pre-created user with practice_head role
        practice_head = await user_service.create_user_with_email_and_role(
            db=db,
            email=data.practice_head_email,
            role=UserRole.PRACTICE_HEAD
        )
        logger.info(f"Pre-created user created: email={data.practice_head_email}, user_id={practice_head.id}")

        practice = await practice_service.create_practice(db, data, practice_head.id, current_user.id)
        logger.info(f"Practice created with pre-created head: id={practice.id}, name={practice.name}, head={practice_head.id}")

    # Handle practice_users assignment if provided
    if data.practice_users:
        users_assigned = await practice_service.assign_users_to_practice(db, practice.id, data.practice_users)
        logger.info(f"Users assigned to practice on creation: practice_id={practice.id}, count={users_assigned}")

    return practice


@router.get("", response_model=list[PracticeListResponse])
async def list_practices(
    include_inactive: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List practices. Super admin sees all, practice head sees own only."""
    logger.debug(f"List practices request: user_id={current_user.id}, role={current_user.user_role.value}")

    if current_user.user_role == UserRole.SUPER_ADMIN:
        practices = await practice_service.get_all_practices(db, include_inactive)
        logger.debug(f"Returning {len(practices)} practices for super admin")
    elif current_user.user_role == UserRole.PRACTICE_HEAD:
        practices = await practice_service.get_practices_by_head(db, current_user.id)
        logger.debug(f"Returning {len(practices)} practices for practice head")
    else:
        logger.warning(f"Access denied: User {current_user.id} with role {current_user.user_role.value} attempted to view practices")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "You don't have permission to view practices. Please contact your administrator."}
        )

    return practices


@router.get("/{practice_id}", response_model=PracticeResponse)
async def get_practice(
    practice_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get practice by ID."""
    logger.debug(f"Get practice request: practice_id={practice_id}, user_id={current_user.id}")

    practice = await practice_service.get_practice_by_id(db, practice_id)

    if not practice:
        logger.warning(f"Practice not found: id={practice_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "The requested practice was not found. It may have been deleted or the ID is incorrect."}
        )

    # Check access
    if current_user.user_role == UserRole.PRACTICE_HEAD and practice.practice_head_id != current_user.id:
        logger.warning(f"Access denied: User {current_user.id} attempted to access practice {practice_id} they don't manage")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "You don't have permission to view this practice. You can only view practices you manage."}
        )

    if current_user.user_role == UserRole.EMPLOYEE:
        logger.warning(f"Access denied: Employee {current_user.id} attempted to access practice {practice_id}")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": 403, "message": "You don't have permission to view practice details. Please contact your administrator."}
        )

    return practice


@router.put("/{practice_id}", response_model=PracticeResponse)
async def update_practice(
    practice_id: UUID,
    data: PracticeUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Update practice. Only super_admin can access."""
    logger.info(f"Update practice request: practice_id={practice_id}, user_id={current_user.id}")

    practice = await practice_service.get_practice_by_id(db, practice_id)

    if not practice:
        logger.warning(f"Update failed: Practice not found with id={practice_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "The practice you're trying to update was not found. It may have been deleted."}
        )

    # Check duplicate name
    if data.name and await practice_service.check_duplicate_name(db, data.name, practice_id):
        logger.warning(f"Update failed: Name '{data.name}' already exists for another practice")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"A practice with the name '{data.name}' already exists. Please choose a different name."}
        )

    # Check duplicate code
    if data.code and await practice_service.check_duplicate_code(db, data.code, practice_id):
        logger.warning(f"Update failed: Code '{data.code.upper()}' already exists for another practice")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"A practice with the code '{data.code.upper()}' already exists. Please choose a different code."}
        )

    # Handle practice_users assignment if provided
    if data.practice_users is not None:
        users_assigned = await practice_service.assign_users_to_practice(db, practice_id, data.practice_users)
        logger.info(f"Users assigned to practice: practice_id={practice_id}, count={users_assigned}")

    updated_practice = await practice_service.update_practice(db, practice_id, data, current_user.id)
    logger.info(f"Practice updated successfully: id={practice_id}")

    return updated_practice


@router.delete("/{practice_id}")
async def delete_practice(
    practice_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Delete practice (soft delete). Only super_admin can access."""
    logger.info(f"Delete practice request: practice_id={practice_id}, user_id={current_user.id}")

    practice = await practice_service.get_practice_by_id(db, practice_id)

    if not practice:
        logger.warning(f"Delete failed: Practice not found with id={practice_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "The practice you're trying to delete was not found. It may have already been deleted."}
        )

    # Clear practice_id for all users in this practice
    users_cleared = await practice_service.clear_practice_users(db, practice_id)
    logger.info(f"Practice users cleared: practice_id={practice_id}, count={users_cleared}")

    await practice_service.delete_practice(db, practice_id, current_user.id)
    logger.info(f"Practice deleted successfully: id={practice_id}, name={practice.name}")

    return {"message": "Practice deleted successfully", "users_unassigned": users_cleared}


@router.put("/{practice_id}/head")
async def assign_practice_head(
        practice_id: UUID,
        data: PracticeHeadAssign,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(require_super_admin)
):
    """Assign practice head by email. Only super_admin can access."""
    logger.info(f"Assign practice head request: practice_id={practice_id}, email={data.email}, by={current_user.id}")

    practice = await practice_service.get_practice_by_id(db, practice_id)

    if not practice:
        logger.warning(f"Assign head failed: Practice not found with id={practice_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Practice not found"}
        )

    # Check if user exists with this email
    user = await user_service.get_user_by_email(db, data.email)

    if user:
        # User exists - assign directly
        if not user.is_active:
            logger.warning(f"Assign head failed: User {data.email} is inactive")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": "Cannot assign inactive user as practice head"}
            )

        # Check if same user is already practice head
        if practice.practice_head_id == user.id:
            logger.warning(f"Assign head failed: User {data.email} is already head of practice {practice_id}")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"code": 400, "message": "User is already practice head of this practice"}
            )

        # Update user role to practice_head ONLY if employee
        role_updated = False
        if user.user_role == UserRole.EMPLOYEE:
            await user_service.update_user_role(db, user.id, UserRole.PRACTICE_HEAD)
            role_updated = True
            logger.info(f"User role upgraded: user_id={user.id}, employee → practice_head")

        # Assign practice head
        await practice_service.assign_practice_head(db, practice_id, user.id, current_user.id)
        logger.info(f"Practice head assigned: practice_id={practice_id}, user_id={user.id}")

        return {
            "message": f"{user.display_name} assigned as practice head of {practice.name}",
            "practice_id": str(practice_id),
            "practice_head_id": str(user.id),
            "status": "assigned",
            "role_updated": role_updated
        }

    else:
        # User does not exist - create pre-created user with practice_head role
        user = await user_service.create_user_with_email_and_role(
            db=db,
            email=data.email,
            role=UserRole.PRACTICE_HEAD
        )
        logger.info(f"Pre-created user created: email={data.email}, user_id={user.id}")

        # Assign practice head
        await practice_service.assign_practice_head(db, practice_id, user.id, current_user.id)
        logger.info(f"Practice head assigned: practice_id={practice_id}, user_id={user.id}")

        return {
            "message": f"User created and assigned as practice head of {practice.name}. Profile will be synced on first login.",
            "practice_id": str(practice_id),
            "practice_head_id": str(user.id),
            "status": "pre_created"
        }

@router.delete("/{practice_id}/head")
async def remove_practice_head(
    practice_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Remove practice head. Only super_admin can access."""
    logger.info(f"Remove practice head request: practice_id={practice_id}, by={current_user.id}")

    practice = await practice_service.get_practice_by_id(db, practice_id)

    if not practice:
        logger.warning(f"Remove head failed: Practice not found with id={practice_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "The practice was not found. Please verify the practice exists."}
        )

    if not practice.practice_head_id:
        logger.warning(f"Remove head failed: Practice {practice_id} has no head assigned")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": "This practice doesn't have a practice head assigned."}
        )

    # Store user_id before removing
    removed_user_id = practice.practice_head_id
    removed_user = practice.practice_head

    # Remove practice head from this practice
    await practice_service.remove_practice_head(db, practice_id, current_user.id)
    logger.info(f"Practice head removed successfully: practice_id={practice_id}")

    # Check if user is still head of any other practices
    role_downgraded = False
    if removed_user and removed_user.user_role == UserRole.PRACTICE_HEAD:
        other_practices = await practice_service.get_practices_by_head(db, removed_user_id)
        if len(other_practices) == 0:
            # User is no longer head of any practice, downgrade to employee
            await user_service.update_user_role(db, removed_user_id, UserRole.EMPLOYEE)
            role_downgraded = True
            logger.info(f"User role downgraded: user_id={removed_user_id}, practice_head → employee")

    return {
        "message": "Practice head removed successfully",
        "role_downgraded": role_downgraded
    }
