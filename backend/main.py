from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import sys
import os

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("georouteplan")
_ENVIRONMENT = os.getenv("ENVIRONMENT", os.getenv("ENV", "development")).lower()

# Ensure root import works
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.api import auth, projects, geocoding, fleet, solver, maps, admin_users, tracking, reports, agent
from database import init_database, ensure_entregas_columns


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_database()
        ensure_entregas_columns()
        maps.init_db_tables()
    except Exception as e:
        logger.exception("Erro ao inicializar base de dados: %s", e)
    yield


app = FastAPI(
    title='GeoRoutePlan API',
    description='Backend API for professional vehicle routing, geocoding and license management',
    version='2.0.0',
    lifespan=lifespan,
)

# Configure CORS
allowed_origins_raw = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
allowed_origins = [o.strip() for o in allowed_origins_raw.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)

# Include routers
app.include_router(auth.router, prefix='/api')
app.include_router(admin_users.router, prefix='/api')
app.include_router(projects.router, prefix='/api')
app.include_router(geocoding.router, prefix='/api')
app.include_router(fleet.router, prefix='/api')
app.include_router(solver.router, prefix='/api')
app.include_router(maps.router)
app.include_router(tracking.router, prefix='/api')
app.include_router(reports.router, prefix='/api')
app.include_router(agent.router, prefix='/api')

@app.get('/')
def read_root():
    return {'message': 'Welcome to GeoRoutePlan API'}

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Erro não tratado em %s %s: %s", request.method, request.url.path, exc)
    detail = "Erro interno do servidor." if _ENVIRONMENT == "production" else f"Erro interno do servidor: {str(exc)}"
    return JSONResponse(
        status_code=500,
        content={"detail": detail},
    )

