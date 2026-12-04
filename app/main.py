"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .routers import admin, auth, content, misc, prayer, tracker
from .seed import init_db

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    logger.info("%s tayyor — %s", settings.app_name, settings.database_url)
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Namoz qo'llanmasi uchun backend: namoz vaqtlari, qibla, kontent, "
    "kuzatuv, masjidlar, oltin narxi va admin panel.",
    lifespan=lifespan,
)

origins = [origin.strip() for origin in settings.allow_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(content.router)
app.include_router(prayer.router)
app.include_router(tracker.router)
app.include_router(misc.router)
app.include_router(admin.router)

app.mount("/static", StaticFiles(directory=settings.static_dir), name="static")


@app.get("/health", include_in_schema=False)
def health_alias() -> dict:
    return {"status": "ok", "app": settings.app_name}


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(
        settings.static_dir / "favicon.svg", media_type="image/svg+xml"
    )


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(settings.static_dir / "index.html")


@app.get("/admin", include_in_schema=False)
def admin_page() -> FileResponse:
    return FileResponse(settings.static_dir / "admin.html")


@app.api_route("/download/app.apk", methods=["GET", "HEAD"], include_in_schema=False)
def download_apk() -> FileResponse:
    apk = settings.static_dir / "NamozApp.apk"
    if not apk.exists():
        apk = settings.static_dir / "NamozApp-debug.apk"
    return FileResponse(
        apk,
        media_type="application/vnd.android.package-archive",
        filename="NamozApp.apk",
        headers={"Content-Disposition": 'attachment; filename="NamozApp.apk"'},
    )


@app.get("/NamozApp.apk", include_in_schema=False)
def download_apk_alias() -> FileResponse:
    return download_apk()


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest() -> dict:
    return {
        "name": "Namoz — qo'llanma",
        "short_name": "Namoz",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0B3B36",
        "theme_color": "#0B3B36",
        "icons": [],
    }
