"""
FastAPI application entry point.

Initializes the application instance, registers middleware, routers,
static files, lifespan events, and optionally protects the API docs
with HTTP Basic Authentication.
"""

import os
import secrets
import sys
import time
import warnings
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends,FastAPI,HTTPException,status
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic,HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles

# Vendor path setup (must precede application imports)
vendor_path = Path(__file__).parent / 'vendor'
if str(vendor_path) not in sys.path:
    sys.path.insert(0,str(vendor_path))

# Logging (initialised early so every subsequent module can use the logger)
from app.core.logger import setup_logging # noqa: E402

logger = setup_logging()
logger.info('Initializing FastAPI application...')

# Configuration
from app.core.config import ( # noqa: E402
    ALLOWED_HOST,
    DOCS,
    DOCS_PASSWORD,
    DOCS_USERNAME,
    ENABLE_SCHEDULER,
    ENVIRONMENT,
    PROJECT_NAME,
    TIME_ZONE
)

os.environ['TZ'] = TIME_ZONE
time.tzset()

# Application imports
from app.api.routers import api_router # noqa: E402
from app.core.database import engine_read,engine_write # noqa: E402
from app.core.middleware import add_middlewares # noqa: E402
from app.scheduler import init_scheduler,shutdown_scheduler # noqa: E402

# Suppress noisy future-deprecation warnings from third-party libraries
warnings.filterwarnings('ignore',category=FutureWarning)

# Lifespan (startup / shutdown)
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and graceful shutdown"""
    logger.info('Entering lifespan startup')

    if ENABLE_SCHEDULER:
        await init_scheduler()

    try:
        yield
    finally:
        if ENABLE_SCHEDULER:
            await shutdown_scheduler()

        logger.info('Closing database connections...')
        await engine_write.dispose()
        await engine_read.dispose()

        logger.info('Lifespan shutdown complete')

# Docs authentication flag
_docs_auth_enabled: bool = bool(DOCS_USERNAME and DOCS_PASSWORD)

# Application instance
app = FastAPI(
    title=PROJECT_NAME,
    description=f'APP environment: {ENVIRONMENT}',
    docs_url=None if _docs_auth_enabled else DOCS,
    openapi_url=None if _docs_auth_enabled else '/openapi.json',
    lifespan=lifespan
)

# Protected API documentation (HTTP Basic Auth)
if _docs_auth_enabled:
    _security = HTTPBasic()

    def _verify_docs_credentials(credentials: HTTPBasicCredentials = Depends(_security))->None:
        """Validate username and password using constant-time comparison"""
        username_ok = secrets.compare_digest(credentials.username,DOCS_USERNAME)
        password_ok = secrets.compare_digest(credentials.password,DOCS_PASSWORD)
        if not (username_ok and password_ok):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='Unauthorized',
                headers={'WWW-Authenticate': 'Basic'}
            )

    @app.get('/openapi.json',include_in_schema=False)
    async def protected_openapi(
        _: HTTPBasicCredentials = Depends(_verify_docs_credentials)
    ):
        """Serve the OpenAPI schema behind authentication"""
        return app.openapi()

    @app.get('/docs',include_in_schema=False)
    async def protected_docs(
        _: HTTPBasicCredentials = Depends(_verify_docs_credentials)
    ):
        """Serve the Swagger UI behind authentication"""
        return get_swagger_ui_html(
            openapi_url='/openapi.json',
            title=f'{PROJECT_NAME} - Docs'
        )

# Middleware
add_middlewares(app,ALLOWED_HOST)

# Static files
app.mount('/static',StaticFiles(directory='app/static'),name='static')

# Routers
app.include_router(api_router)

# Health-check endpoint
@app.api_route('/',methods=['GET'],include_in_schema=False)
async def root():
    """Simple health-check that confirms the API process is alive"""
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={'detail': 'API is running'}
    )
