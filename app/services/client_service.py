from datetime import datetime, timezone
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.client_model import Client
from app.schemas.client_schema import ClientCreate, ClientUpdate
from app.core.logging import get_logger

logger = get_logger(__name__)


class ClientService:

    @staticmethod
    async def create_client(db: AsyncSession, data: ClientCreate, created_by: UUID) -> Client:
        logger.info(f"Creating new client: name={data.name}")
        client = Client(
            name=data.name,
            location=data.location,
            description=data.description,
            created_by=created_by
        )
        db.add(client)
        await db.commit()
        await db.refresh(client)
        client = await ClientService.get_client_by_id(db, client.id)
        logger.info(f"Client created successfully: id={client.id}, name={client.name}")
        return client

    @staticmethod
    async def get_client_by_id(db: AsyncSession, client_id: UUID) -> Optional[Client]:
        logger.debug(f"Fetching client by id: {client_id}")
        result = await db.execute(
            select(Client)
            .options(
                selectinload(Client.creator),
                selectinload(Client.updater),
            )
            .where(Client.id == client_id, Client.is_deleted == False)
        )
        client = result.scalar_one_or_none()
        if not client:
            logger.warning(f"Client not found: id={client_id}")
        return client

    @staticmethod
    async def get_client_by_name(db: AsyncSession, name: str) -> Optional[Client]:
        result = await db.execute(
            select(Client)
            .where(Client.name == name, Client.is_deleted == False)
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _build_client_query(
        include_inactive: bool = False,
        search: Optional[str] = None
    ):
        """Build base query with filters for clients."""
        query = select(Client).where(Client.is_deleted == False)  # noqa: E712

        if not include_inactive:
            query = query.where(Client.is_active == True)  # noqa: E712

        if search:
            search_term = f"%{search}%"
            query = query.where(
                (Client.name.ilike(search_term)) |
                (Client.location.ilike(search_term))
            )

        return query

    @staticmethod
    async def get_all_clients(
        db: AsyncSession,
        include_inactive: bool = False,
        search: Optional[str] = None
    ) -> Sequence[Client]:
        """Get all clients without pagination."""
        query = ClientService._build_client_query(include_inactive, search)
        query = query.options(
            selectinload(Client.creator),
            selectinload(Client.updater),
        ).order_by(Client.name)
        result = await db.execute(query)
        return result.scalars().all()

    @staticmethod
    async def get_clients_paginated(
        db: AsyncSession,
        page: int = 1,
        page_size: int = 10,
        include_inactive: bool = False,
        search: Optional[str] = None
    ) -> dict:
        """Get clients with pagination."""
        logger.info(f"Fetching clients paginated: page={page}, page_size={page_size}, "
                   f"include_inactive={include_inactive}, search={search}")

        # Build base query
        base_query = ClientService._build_client_query(include_inactive, search)

        # Get total count
        count_query = select(func.count()).select_from(base_query.subquery())
        total_result = await db.execute(count_query)
        total_count = total_result.scalar()

        # Calculate pagination
        total_pages = (total_count + page_size - 1) // page_size if total_count > 0 else 0
        offset = (page - 1) * page_size

        # Get paginated results
        query = base_query.options(
            selectinload(Client.creator),
            selectinload(Client.updater),
        ).order_by(Client.name).offset(offset).limit(page_size)
        result = await db.execute(query)
        clients = result.scalars().all()

        logger.info(f"Found {len(clients)} clients (page {page}/{total_pages}, total: {total_count})")

        return {
            "clients": clients,
            "page": page,
            "page_size": page_size,
            "total_count": total_count,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1
        }

    @staticmethod
    async def get_clients_for_dropdown(db: AsyncSession) -> Sequence[Client]:
        """Get active clients for dropdown selection."""
        result = await db.execute(
            select(Client)
            .where(Client.is_active == True, Client.is_deleted == False)
            .order_by(Client.name)
        )
        return result.scalars().all()

    @staticmethod
    async def update_client(
        db: AsyncSession,
        client_id: UUID,
        data: ClientUpdate,
        updated_by: UUID
    ) -> Optional[Client]:
        logger.info(f"Updating client: id={client_id}")
        client = await ClientService.get_client_by_id(db, client_id)
        if not client:
            logger.warning(f"Cannot update client: Client not found with id={client_id}")
            return None

        update_data = data.model_dump(exclude_unset=True)

        for field, value in update_data.items():
            setattr(client, field, value)

        client.updated_by = updated_by
        await db.commit()
        await db.refresh(client)
        client = await ClientService.get_client_by_id(db, client_id)
        logger.info(f"Client updated successfully: id={client_id}, name={client.name}")
        return client

    @staticmethod
    async def delete_client(db: AsyncSession, client_id: UUID, deleted_by: UUID) -> bool:
        logger.info(f"Deleting client: id={client_id}")
        result = await db.execute(
            update(Client)
            .where(Client.id == client_id, Client.is_deleted == False)
            .values(
                is_deleted=True,
                updated_by=deleted_by,
                updated_at=datetime.now(timezone.utc)
            )
        )
        await db.commit()
        if result.rowcount > 0:
            logger.info(f"Client deleted successfully: id={client_id}")
        else:
            logger.warning(f"Failed to delete client: id={client_id}")
        return result.rowcount > 0

    @staticmethod
    async def check_duplicate_name(db: AsyncSession, name: str, exclude_id: Optional[UUID] = None) -> bool:
        """Check if client name already exists among active (non-deleted) records."""
        query = select(Client).where(Client.name == name, Client.is_deleted == False)
        if exclude_id:
            query = query.where(Client.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none() is not None


client_service = ClientService()