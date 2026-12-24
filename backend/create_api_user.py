"""
Create the read-only MySQL account used by the backend API.

Run once, from the project root:
    .venv\\Scripts\\python.exe backend\\create_api_user.py

It asks for the MySQL root password (hidden and never saved), then:
    - creates 'healthcare_api'@'localhost' with a random password
    - allows it only to SELECT from the tables the API uses
    - saves its password in .env, which Git ignores

It stops if .env or the account already exists. No tables or records
are changed.
"""

import getpass
import secrets
import sys
from pathlib import Path

import mysql.connector


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
DATABASE = "healthcare_ai_db"
API_USER = "healthcare_api"
TABLES = (
    "patients", "doctors", "departments", "diseases", "admissions",
    "diagnoses", "prescriptions", "prescription_medications",
    "medications", "lab_tests", "lab_results", "vital_signs",
)


def main() -> int:
    if ENV_FILE.exists():
        print("STOPPED: .env already exists. Nothing was changed.")
        return 1

    connection = None
    user_created = False
    account = f"'{API_USER}'@'localhost'"
    try:
        connection = mysql.connector.connect(
            host="localhost", user="root",
            password=getpass.getpass("MySQL root password (hidden): "),
        )
        cursor = connection.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM mysql.user "
            "WHERE User = %s AND Host = 'localhost'", (API_USER,),
        )
        if cursor.fetchone()[0]:
            print(f"STOPPED: {account} already exists. Nothing was changed.")
            return 1

        # The suffix satisfies MySQL's optional password-strength rules.
        password = secrets.token_urlsafe(32) + "aA1-"
        cursor.execute(
            f"CREATE USER {account} IDENTIFIED BY %s", (password,)
        )
        user_created = True
        for table in TABLES:
            cursor.execute(
                f"GRANT SELECT ON `{DATABASE}`.`{table}` TO {account}"
            )

        # Mode "x" refuses to replace an existing file.
        with open(ENV_FILE, "x", encoding="utf-8", newline="\n") as file:
            file.write(
                "HEALTHCARE_DB_HOST=127.0.0.1\n"
                "HEALTHCARE_DB_PORT=3306\n"
                f"HEALTHCARE_DB_NAME={DATABASE}\n"
                f"HEALTHCARE_DB_USER={API_USER}\n"
                f"HEALTHCARE_DB_PASSWORD={password}\n"
            )

    except (mysql.connector.Error, OSError) as error:
        print(f"STOPPED: {error}")
        if user_created:
            # Only ever removes the account created by this run.
            cursor.execute(f"DROP USER {account}")
            print("The new account was removed again.")
        return 1
    finally:
        if connection:
            connection.close()

    print(f"Created {account}: read-only access to {len(TABLES)} tables.")
    print("Its password was saved in .env, which Git ignores.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
