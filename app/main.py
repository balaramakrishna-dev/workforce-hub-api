import subprocess
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import AuthException, AppException, auth_exception_handler, app_exception_handler
from app.core.logging import setup_logging, get_logger

# Initialize logging
logger = get_logger(__name__)


def run_migrations():
    """Run database migrations using subprocess (production only)."""
    try:
        logger.info("Running database migrations...")
        result = subprocess.run(
            ["alembic", "upgrade", "head"],
            capture_output=True,
            text=True,
            check=True
        )
        logger.info(f"Migrations completed: {result.stdout}")
    except subprocess.CalledProcessError as e:
        logger.error(f"Migration failed: {e.stderr}")
        raise RuntimeError(f"Database migration failed: {e.stderr}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    setup_logging()
    logger.info("Application starting up...")

    # Only run migrations in production
    if settings.ENVIRONMENT.upper() == "PROD":
        run_migrations()
    else:
        logger.info("Skipping auto-migration in non-production environment")

    yield
    # Shutdown
    logger.info("Application shutting down...")


# Disable docs in production
is_production = settings.ENVIRONMENT.upper() == "PROD"

# app = FastAPI(
#     title="Project Management API",
#     version="0.0.1",
#     lifespan=lifespan,
#     docs_url=None if is_production else "/docs",
#     redoc_url=None if is_production else "/redoc",
#     openapi_url=None if is_production else "/openapi.json",
# )

app = FastAPI(
    title="Project Management API",
    version="0.0.1",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Exception handlers
app.add_exception_handler(AuthException, auth_exception_handler)
app.add_exception_handler(AppException, app_exception_handler)

# Include routers
app.include_router(api_router)


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
