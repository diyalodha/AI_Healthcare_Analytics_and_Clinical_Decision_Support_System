"""
Test the whole system: database, API, website and many users at once.

Run from the project root (about 2 minutes):
    .venv\\Scripts\\python.exe -m backend.tests.run_all

It needs no password and never connects to the project database. It starts
its own MySQL server in .test_server/ on another port, fills it with
made-up patients, and removes it afterwards.

Needs MySQL's programs, the trained model files, Google Chrome or Edge, and
the website's packages (npm.cmd install in frontend).
"""

import getpass
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from unittest import mock

import mysql.connector

from backend import (
    create_api_user, setup_decision_support, setup_login, setup_portals,
)
from backend.app.config import PROJECT_ROOT
from backend.app.security import hash_password
from backend.tests import made_up_patients


FOLDER = PROJECT_ROOT / ".test_server"
# Written first, so that only a folder made by this script is ever removed.
MARKER = FOLDER / "made-by-run-all.txt"
MYSQL_FOLDER = Path(os.getenv(
    "MYSQL_BIN", r"C:\Program Files\MySQL\MySQL Server 8.0\bin"))
DATABASE = "healthcare_ai_db"
# Python on Windows logs this when a browser closes a connection abruptly.
# No request is lost, so it is not counted as an error.
CLOSED_BY_BROWSER = re.compile(
    r"Exception in callback _ProactorBasePipeTransport\._call_connection_lost"
    r"[^\n]*\nhandle:[^\n]*\nTraceback[^\n]*\n(?:  [^\n]*\n)+"
    r"ConnectionResetError: \[WinError 10054\][^\n]*\n?")


def program(name: str) -> str:
    path = MYSQL_FOLDER / f"{name}.exe"
    found = str(path) if path.exists() else shutil.which(name)
    if not found:
        raise SystemExit(f"STOPPED: {name} was not found. Set MYSQL_BIN to "
                         "the folder with MySQL's programs.")
    return found


def free_port() -> int:
    with socket.socket() as found:
        found.bind(("127.0.0.1", 0))
        return found.getsockname()[1]


def remove_folder() -> None:
    if FOLDER.exists():
        if not MARKER.exists():
            raise SystemExit(f"STOPPED: {FOLDER} was not made by this "
                             "script, so it is not removed.")
        shutil.rmtree(FOLDER)


def start_mysql(port: int) -> subprocess.Popen:
    remove_folder()
    FOLDER.mkdir()
    MARKER.write_text("Temporary test server. Safe to delete.\n")
    (FOLDER / "tmp").mkdir()
    base = [program("mysqld"), "--no-defaults", f"--datadir={FOLDER / 'data'}",
            f"--tmpdir={FOLDER / 'tmp'}", "--innodb-redo-log-capacity=16M"]
    with open(FOLDER / "mysql.log", "w") as log:
        subprocess.run([*base, "--initialize-insecure"], check=True,
                       stderr=log)
        return subprocess.Popen([
            *base, f"--port={port}", "--bind-address=127.0.0.1",
            "--mysqlx=OFF", "--skip-log-bin", "--performance-schema=OFF",
            "--innodb-buffer-pool-size=64M", "--lower-case-table-names=1",
            "--innodb-flush-log-at-trx-commit=2", "--console",
            # Otherwise stopping it would only stop its monitor program.
            "--no-monitor"], stderr=log)


def connect(port: int, **options):
    """Root of the temporary server, which has no password."""
    assert port != 3306
    return mysql.connector.connect(
        host="127.0.0.1", port=port, user="root", password="", **options)


def wait_for(ready, process, what: str) -> None:
    end = time.monotonic() + 60
    while time.monotonic() < end and process.poll() is None:
        try:
            return ready()
        except (OSError, mysql.connector.Error):
            time.sleep(0.3)
    raise SystemExit(f"STOPPED: {what} did not start. See {FOLDER}.")


def make_database(port: int, api_password: str, admin_password: str) -> None:
    connection = connect(port)
    cursor = connection.cursor()
    cursor.execute(f"CREATE DATABASE {DATABASE} CHARACTER SET utf8mb4 "
                   "COLLATE utf8mb4_unicode_ci")
    schema = PROJECT_ROOT / "database/schema/Current_Schema.sql"
    with open(schema, "rb") as file:
        subprocess.run([
            program("mysql"), "--no-defaults", "--protocol=TCP",
            "-h127.0.0.1", f"-P{port}", "-uroot", DATABASE],
            stdin=file, check=True)
    cursor.execute(f"USE {DATABASE}")
    made_up_patients.fill(connection)

    # The same accounts, roles and permissions as in the project.
    account = setup_login.API_ACCOUNT
    cursor.execute(f"CREATE USER {account} IDENTIFIED BY %s", (api_password,))
    for table in create_api_user.TABLES:
        cursor.execute(f"GRANT SELECT ON {table} TO {account}")
    for grant in setup_login.GRANTS:
        cursor.execute(f"GRANT {grant} TO {account}")
    cursor.executemany(
        "INSERT INTO roles (Role_Name, Role_Description, "
        "Can_View_Patient_Data, Can_View_AI_Predictions, "
        "Can_Approve_Recommendations, Can_Manage_Users) "
        "VALUES (%s, %s, %s, %s, %s, %s)", setup_login.ROLES)
    cursor.execute(
        "INSERT INTO users (Username, Password_Hash, Full_Name, User_Type, "
        "Role_Name, Password_Last_Changed) VALUES "
        "('testadmin', %s, 'Test Admin', 'Admin', 'Admin', UTC_TIMESTAMP())",
        (hash_password(admin_password),))
    connection.commit()

    # Loaded here because it is slow and only needed now.
    from backend.ml import predict_patients
    with (mock.patch.object(getpass, "getpass", lambda *_: ""),
          mock.patch.object(sys, "argv", ["", "--apply", "--port",
                                          str(port)])):
        if predict_patients.main():
            raise SystemExit("STOPPED: the predictions were not saved.")
    setup_decision_support.prepare(connection)
    # Twice, because it must be safe to run again.
    setup_portals.prepare(connection)
    setup_portals.prepare(connection)
    connection.close()


def main() -> int:
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    frontend = PROJECT_ROOT / "frontend"
    if not npm or not (frontend / "node_modules").exists():
        raise SystemExit("STOPPED: run npm.cmd install in frontend first.")

    port, api_port = free_port(), free_port()
    admin_password, api_password = (
        secrets.token_urlsafe(16) for _ in range(2))
    environment = {
        **os.environ, "PYTHONDONTWRITEBYTECODE": "1",
        "HEALTHCARE_DB_HOST": "127.0.0.1", "HEALTHCARE_DB_PORT": str(port),
        "HEALTHCARE_DB_NAME": DATABASE,
        "HEALTHCARE_DB_USER": create_api_user.API_USER,
        "HEALTHCARE_DB_PASSWORD": api_password,
        "HEALTHCARE_AUTH_SECRET": secrets.token_urlsafe(48),
        "HEALTHCARE_TEST_ADMIN": "testadmin",
        "HEALTHCARE_TEST_PASSWORD": admin_password,
        "E2E_URL": f"http://127.0.0.1:{api_port}",
        "E2E_DOCTOR": made_up_patients.BUSY_DOCTOR[1],
    }
    results, server, api = {}, None, None

    def step(name: str, command: list, folder=PROJECT_ROOT) -> None:
        print(f"\n=== {name} ===", flush=True)
        results[name] = subprocess.run(
            command, cwd=folder, env=environment).returncode == 0

    try:
        print("Starting a temporary MySQL server...", flush=True)
        server = start_mysql(port)
        wait_for(lambda: connect(port).close(), server, "MySQL")
        make_database(port, api_password, admin_password)

        step("API and database tests", [
            sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
            "-W", "ignore", "backend/tests"])
        step("Website build", [npm, "run", "build", "--silent"], frontend)
        step("Website tests", [npm, "test", "--silent"], frontend)

        with open(FOLDER / "api.log", "w") as log:
            api = subprocess.Popen([
                sys.executable, "-m", "uvicorn", "backend.app.main:app",
                "--port", str(api_port), "--log-level", "warning"],
                cwd=PROJECT_ROOT, env=environment, stderr=log)
        wait_for(lambda: urllib.request.urlopen(
            f"{environment['E2E_URL']}/health", timeout=5).close(),
            api, "The API")
        step("Browser tests", [npm, "run", "e2e", "--silent"], frontend)
        step("Many users at once", [
            sys.executable, "-m", "backend.tests.many_users"])
        errors = CLOSED_BY_BROWSER.sub(
            "", (FOLDER / "api.log").read_text(errors="replace"))
        results["No errors in the API log"] = not errors.strip()
        if errors.strip():
            print("\nAPI log:\n" + errors[-3000:])
    finally:
        # Only the programs started above.
        for process in (api, server):
            if process and process.poll() is None:
                process.terminate()
                process.wait(30)
        remove_folder()

    print("\n=== Result ===")
    for name, passed in results.items():
        print(f"  {'passed' if passed else 'FAILED'}  {name}")
    passed = all(results.values())
    print("\nFULL TEST: " + ("PASSED" if passed else "FAILED"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
