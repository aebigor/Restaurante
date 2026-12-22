from contextlib import asynccontextmanager
import asyncio

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.views.router import router as views_router
# 👇 AGREGA ESTA IMPORTACIÓN AQUÍ
from app.modules.stations.router import router as stations_router
from app.core.config import settings
from app.core.logger import logger
from app.modules.tables.model import Table


async def _push_scanner_loop():
    from app.modules.push.scanner import scan
    while True:
        try: await asyncio.to_thread(scan)
        except asyncio.CancelledError: raise
        except Exception as exc: logger.warning(f"Web Push scanner: {exc}")
        await asyncio.sleep(15)


async def _soup_scheduler_loop():
    from app.modules.waiter.soup_scheduler import scan_soups
    while True:
        try:
            await asyncio.to_thread(scan_soups)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning(f"Soup scheduler: {exc}")
        await asyncio.sleep(1)


async def lifespan(app: FastAPI):

    logger.info("===================================")
    logger.info("Criptonix Restaurant iniciado")
    push_task = asyncio.create_task(_push_scanner_loop())
    soup_task = asyncio.create_task(_soup_scheduler_loop())
    logger.info("===================================")

    try:
        yield
    finally:
        push_task.cancel()
        soup_task.cancel()
        await asyncio.gather(push_task, soup_task, return_exceptions=True)
    logger.info("===================================")
    logger.info("Servidor detenido")
    logger.info("===================================")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# Archivos estáticos
app.mount(
    "/static",
    StaticFiles(directory="app/static"),
    name="static"
)

# Vistas HTML
app.include_router(views_router)

# API Centralizada
app.include_router(api_router)

# API de Estaciones individual
app.include_router(
    stations_router,
    prefix="/api"
)
