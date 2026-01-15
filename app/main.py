import time,os,sys
from pathlib import Path

# add app/vendor to Python path for spgmi_api_sdk
vendor_path = Path(__file__).parent / 'vendor'
if str(vendor_path) not in sys.path:
    sys.path.insert(0,str(vendor_path))
    
from app.core.logger import setup_logging
logger = setup_logging()

logger.info('Initializing FastAPI application...')

from app.core.config import(
    PROJECT_NAME,ALLOWED_HOST,ENVIRONMENT,DOCS,ENABLE_SCHEDULER,TIME_ZONE
)
os.environ['TZ'] = TIME_ZONE
time.tzset()

from fastapi import FastAPI,status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import warnings
from contextlib import asynccontextmanager

from app.scheduler import init_scheduler,shutdown_scheduler
from app.core.middleware import add_middlewares
from app.core.database import engine_read,engine_write
from app.api.routers import api_router

# ignore future deprecation warnings
warnings.filterwarnings('ignore',category=FutureWarning)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info('Entering lifespan startup')
    scheduler_enabled = ENABLE_SCHEDULER
    if scheduler_enabled:
        await init_scheduler()
    try:
        yield
    finally:
        if scheduler_enabled:
            await shutdown_scheduler()
        
        logger.info('Closing database connections...')
        await engine_write.dispose()
        await engine_read.dispose()
        
        logger.info('Lifespan shutdown complete')

# create the FastAPI application instance
app = FastAPI(
    title=PROJECT_NAME,
    description=f'APP environment: {ENVIRONMENT}',
    docs_url=DOCS,
    lifespan=lifespan
)

# apply middleware (e.g., CORS)
add_middlewares(app,ALLOWED_HOST)

# import static
app.mount('/static',StaticFiles(directory='app/static'),name='static')

# Include all defined API routers
app.include_router(api_router)

@app.api_route('/',methods=['GET'],include_in_schema=False)
async def root():
    return JSONResponse(status_code=status.HTTP_200_OK,content={'detail': 'API is running'})
