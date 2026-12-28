"""
Start the demo inside Docker. See docker-compose.yml.

The first start fills the demo's own empty database with made-up patients.
It never connects to the project database: that one is not in Docker.
"""

import json
import os
import secrets
from pathlib import Path

import mysql.connector
import uvicorn

from backend.create_api_user import API_USER
from backend.tests import made_up_patients


STATE = Path(os.getenv("DEMO_STATE", "/state")) / "demo.json"
PORT = int(os.getenv("DEMO_DB_PORT", "3307"))
DATABASE = "healthcare_ai_db"
ADMIN = "demoadmin"


def prepare() -> dict:
    """Fill the database once, and return the passwords made for it."""
    if STATE.exists():
        return json.loads(STATE.read_text("utf-8"))
    admin_password = os.getenv("DEMO_ADMIN_PASSWORD", "")
    if len(admin_password) < 8:
        raise SystemExit("STOPPED: DEMO_ADMIN_PASSWORD needs 8 characters.")
    if PORT == 3306:
        raise SystemExit("STOPPED: 3306 is the port of a real database.")

    # Only this container can reach the database, so root has no password.
    connection = mysql.connector.connect(
        host="127.0.0.1", port=PORT, user="root", password="",
        database=DATABASE)
    cursor = connection.cursor()
    cursor.execute("SELECT (SELECT COUNT(*) FROM patients) "
                   "+ (SELECT COUNT(*) FROM users)")
    if cursor.fetchone()[0]:
        raise SystemExit(
            "STOPPED: the first start did not finish. Remove the demo's data "
            "with: docker compose down -v  Then start again.")
    print("Filling the demo with made-up patients...", flush=True)
    state = {"db_password": secrets.token_urlsafe(24),
             "auth_secret": secrets.token_urlsafe(48)}
    made_up_patients.prepare(
        connection, PORT, state["db_password"], ADMIN, admin_password)
    connection.close()
    # Written last: it means that everything above worked.
    STATE.write_text(json.dumps(state), "utf-8")
    return state


def main() -> None:
    state = prepare()
    os.environ.update({
        "HEALTHCARE_DB_HOST": "127.0.0.1", "HEALTHCARE_DB_PORT": str(PORT),
        "HEALTHCARE_DB_NAME": DATABASE, "HEALTHCARE_DB_USER": API_USER,
        "HEALTHCARE_DB_PASSWORD": state["db_password"],
        "HEALTHCARE_AUTH_SECRET": state["auth_secret"]})
    print(f"Ready. Log in as {ADMIN}.", flush=True)
    # docker-compose.yml decides who can reach this: only this computer.
    uvicorn.run("backend.app.main:app", port=8000,
                host=os.getenv("DEMO_HOST", "0.0.0.0"), log_level="warning")


if __name__ == "__main__":
    main()
