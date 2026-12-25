from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.core.dependencies import get_current_user, require_super_admin
from app.core.logging import get_logger
from app.models.user_model import User
from app.schemas.client_schema import (
    ClientCreate,
    ClientUpdate,
    ClientResponse,
    ClientListResponse,
    ClientDropdownResponse,
    ClientPaginatedResponse,
)
from app.services.client_service import client_service

logger = get_logger(__name__)

router = APIRouter(prefix="/clients", tags=["Clients"])


def _map_client_to_list_response(client) -> dict:
    """Map client model to list response with created_by_name."""
    return {
        "id": client.id,
        "name": client.name,
        "location": client.location,
        "is_active": client.is_active,
        "created_by_name": client.creator.display_name if client.creator else None,
        "created_at": client.created_at,
    }


@router.post("", response_model=ClientResponse)
async def create_client(
    data: ClientCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Create a new client. Only super_admin can access."""
    logger.info(f"Create client request: name={data.name}, by={current_user.id}")

    if await client_service.check_duplicate_name(db, data.name):
        logger.warning(f"Client creation failed: Name '{data.name}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"A client with the name '{data.name}' already exists."}
        )

    client = await client_service.create_client(db, data, current_user.id)
    logger.info(f"Client created successfully: id={client.id}, name={client.name}")

    return client


@router.get("", response_model=List[ClientListResponse])
async def list_clients(
    include_inactive: bool = Query(False, description="Include inactive clients"),
    search: Optional[str] = Query(None, description="Search by name or location"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List all clients."""
    logger.debug(f"List clients request: by={current_user.id}")
    clients = await client_service.get_all_clients(db, include_inactive, search)
    return [_map_client_to_list_response(c) for c in clients]


@router.get("/paginated", response_model=ClientPaginatedResponse)
async def list_clients_paginated(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    include_inactive: bool = Query(False, description="Include inactive clients"),
    search: Optional[str] = Query(None, description="Search by name or location"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List clients with pagination."""
    logger.debug(f"List clients paginated request: page={page}, page_size={page_size}, by={current_user.id}")
    result = await client_service.get_clients_paginated(db, page, page_size, include_inactive, search)
    result["clients"] = [_map_client_to_list_response(c) for c in result["clients"]]
    return result


@router.get("/dropdown", response_model=List[ClientDropdownResponse])
async def get_clients_dropdown(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get active clients for dropdown selection."""
    logger.debug(f"Get clients dropdown request: by={current_user.id}")
    clients = await client_service.get_clients_for_dropdown(db)
    return clients


@router.get("/{client_id}", response_model=ClientResponse)
async def get_client(
    client_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get client by ID."""
    logger.debug(f"Get client request: client_id={client_id}, by={current_user.id}")

    client = await client_service.get_client_by_id(db, client_id)

    if not client:
        logger.warning(f"Client not found: id={client_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Client not found."}
        )

    return client


@router.put("/{client_id}", response_model=ClientResponse)
async def update_client(
    client_id: UUID,
    data: ClientUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Update client. Only super_admin can access."""
    logger.info(f"Update client request: client_id={client_id}, by={current_user.id}")

    client = await client_service.get_client_by_id(db, client_id)

    if not client:
        logger.warning(f"Update failed: Client not found with id={client_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Client not found."}
        )

    if data.name and await client_service.check_duplicate_name(db, data.name, client_id):
        logger.warning(f"Update failed: Name '{data.name}' already exists")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": 400, "message": f"A client with the name '{data.name}' already exists."}
        )

    updated_client = await client_service.update_client(db, client_id, data, current_user.id)
    logger.info(f"Client updated successfully: id={client_id}")

    return updated_client


@router.delete("/{client_id}")
async def delete_client(
    client_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin)
):
    """Delete client (soft delete). Only super_admin can access."""
    logger.info(f"Delete client request: client_id={client_id}, by={current_user.id}")

    client = await client_service.get_client_by_id(db, client_id)

    if not client:
        logger.warning(f"Delete failed: Client not found with id={client_id}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": 404, "message": "Client not found."}
        )

    await client_service.delete_client(db, client_id, current_user.id)
    logger.info(f"Client deleted successfully: id={client_id}")

    return {"message": "Client deleted successfully"}