"""Health check."""

import logging

import mysql.connector
from fastapi import APIRouter, Response

from ..database import DatabaseBusy
from ..dependencies import DatabaseDep
from ..schemas import Health


logger = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])


@router.get("/health", response_model=Health)
def health(db: DatabaseDep, response: Response):
    """Report whether the API can reach the database."""
    try:
        db.fetch_one("SELECT 1 AS ok")
    except (mysql.connector.Error, DatabaseBusy):
        logger.exception("Health check could not reach the database")
        response.status_code = 503
        return {"status": "unavailable", "database": "unavailable"}
    return {"status": "ok", "database": "ok"}
