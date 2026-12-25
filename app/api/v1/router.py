from fastapi import APIRouter

from app.api.v1.endpoints import auth, auth_verify, practice, user, invitation, organization, client, application, application_role, user_application_role, seed, project, project_member, resource_tracking

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(auth_verify.router)
api_router.include_router(practice.router)
api_router.include_router(user.router)
api_router.include_router(invitation.router)
api_router.include_router(organization.router)
api_router.include_router(client.router)
api_router.include_router(application.router)
api_router.include_router(application_role.router)
api_router.include_router(user_application_role.router)
api_router.include_router(seed.router)
api_router.include_router(project.router)
api_router.include_router(project_member.router)
api_router.include_router(resource_tracking.router)