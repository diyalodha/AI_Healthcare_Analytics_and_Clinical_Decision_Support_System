"""MySQL access through a connection pool; reads are read-only."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from mysql.connector.pooling import MySQLConnectionPool

from .config import Settings, get_settings


class DatabaseBusy(Exception):
    """Every connection stayed in use for too long."""


class Database:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._pool: MySQLConnectionPool | None = None
        self._lock = threading.Lock()
        # The pool raises an error when empty, so requests wait here first.
        self._slots = threading.BoundedSemaphore(settings.db_pool_size)

    def _get_pool(self) -> MySQLConnectionPool:
        # Created on first use, so the API can start and report its health
        # even while MySQL is unavailable.
        with self._lock:
            if self._pool is None:
                s = self._settings
                self._pool = MySQLConnectionPool(
                    pool_name="healthcare_api",
                    pool_size=s.db_pool_size,
                    host=s.db_host,
                    port=s.db_port,
                    user=s.db_user,
                    password=s.db_password.get_secret_value(),
                    database=s.db_name,
                    connection_timeout=5,
                    autocommit=True,
                )
            return self._pool

    @contextmanager
    def _connection(self, read_only: bool) -> Iterator[Any]:
        if not self._slots.acquire(timeout=self._settings.db_pool_wait):
            raise DatabaseBusy
        try:
            connection = self._get_pool().get_connection()
            try:
                cursor = connection.cursor()
                # Set each time because the pool resets returned sessions.
                cursor.execute(
                    "SET SESSION max_execution_time = %s, "
                    "SESSION transaction_read_only = %s",
                    (self._settings.db_query_timeout_ms, int(read_only)),
                )
                cursor.close()
                yield connection
            finally:
                connection.close()
        finally:
            self._slots.release()

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        """Yield a cursor for changes: all are saved, or none are."""
        with self._connection(read_only=False) as connection:
            connection.start_transaction()
            try:
                yield connection.cursor(dictionary=True)
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._connection(read_only=True) as connection:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(sql, params)
            return cursor.fetchall()

    def fetch_one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_page(
        self,
        columns: str,
        source: str,
        order_by: str,
        params: tuple,
        page: int,
        page_size: int,
        hint: str = "",
    ) -> dict:
        """Return one page of rows and the total number of matches.

        The SQL fragments are always fixed text from this application.
        User input must only be passed through params.
        """
        total = self.fetch_one(
            f"SELECT COUNT(*) AS total FROM {source}", params
        )["total"]
        offset = (page - 1) * page_size
        items = []
        if offset < total:
            items = self.fetch_all(
                f"SELECT {hint} {columns} FROM {source} "
                f"ORDER BY {order_by} LIMIT %s OFFSET %s",
                (*params, page_size, offset),
            )
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }


@lru_cache
def get_database() -> Database:
    return Database(get_settings())
