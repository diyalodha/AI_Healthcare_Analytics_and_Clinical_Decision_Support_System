"""FastAPI application.

Run from the project root:
    .venv\\Scripts\\python.exe -m uvicorn backend.app.main:app

Keep it on the default address (127.0.0.1), which only this computer can
reach. Use on a network would need HTTPS, because passwords and tokens
would otherwise be readable in transit.
"""

import logging

import mysql.connector
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from .auth import current_user
from .database import DatabaseBusy
from .routers import (
    admin, analytics, auth, doctors, health, hospital, patients, risks,
    users,
)
from .security import LoginNotConfigured
from .website import add_website


logger = logging.getLogger(__name__)

app = FastAPI(
    title="Healthcare AI Analytics API",
    version="0.4.0",
    description=(
        "Access to synthetic healthcare data. For academic "
        "demonstration only; not for clinical use."
    ),
)

app.include_router(health.router)
app.include_router(auth.router, prefix="/api/v1")

# Everything below needs a login; some routes also check the role.
for router in (admin.router, hospital.router, patients.router, risks.router,
               doctors.router, analytics.router, users.router):
    app.include_router(
        router, prefix="/api/v1", dependencies=[Depends(current_user)]
    )


@app.middleware("http")
async def do_not_store(request: Request, call_next):
    """Stop browsers keeping copies of patient data after logout."""
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(mysql.connector.Error)
@app.exception_handler(DatabaseBusy)
def database_error(request: Request, error: Exception) -> JSONResponse:
    # Details go to the server log only, never to the caller.
    logger.error("Database error on %s", request.url.path, exc_info=error)
    return JSONResponse(
        {"detail": "The database is temporarily unavailable."}, 503
    )


@app.exception_handler(LoginNotConfigured)
def login_not_configured(request: Request, error: Exception) -> JSONResponse:
    logger.error("HEALTHCARE_AUTH_SECRET is missing: run backend.setup_login")
    return JSONResponse({"detail": "Login has not been set up yet."}, 503)


add_website(app)
