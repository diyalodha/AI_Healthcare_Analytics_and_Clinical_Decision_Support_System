"""
Prepare the database for login and create the first admin account.

Run from the project root:
    .venv\\Scripts\\python.exe -m backend.setup_login

It asks for the MySQL root password and the new admin's details, then:
    1. adds a token secret to .env, if missing
    2. links users.Role_Name to roles.Role_Name, if not linked
    3. adds the Admin, Doctor, Nurse and Data Analyst roles, if missing
    4. lets the API account use the users, roles and audit_log tables
    5. creates the admin account, if there is no admin yet

It is safe to run again: finished steps are skipped. It never deletes
anything and never touches medical records.
"""

import getpass
import re
import secrets
import sys
from uuid import uuid4

import mysql.connector

from .app.config import PROJECT_ROOT
from .app.security import hash_password


ENV_FILE = PROJECT_ROOT / ".env"
SECRET_NAME = "HEALTHCARE_AUTH_SECRET"
DATABASE = "healthcare_ai_db"
API_ACCOUNT = "'healthcare_api'@'localhost'"

# name, description, view patients, view AI, approve, manage users
ROLES = (
    ("Admin", "Manages user accounts; no access to medical records",
     0, 0, 0, 1),
    ("Doctor", "Views own patients and reviews AI recommendations",
     1, 1, 1, 0),
    ("Nurse", "Views patient records and risk estimates", 1, 1, 0, 0),
    ("Data Analyst", "Views totals and trends only", 0, 0, 0, 0),
)
GRANTS = (
    "SELECT ON roles", "SELECT, INSERT, UPDATE ON users",
    "SELECT, INSERT ON audit_log",
)


def ask_admin() -> tuple[str, str, str]:
    print("\nCreate the first admin account.")
    while not re.fullmatch(r"[A-Za-z0-9._-]{3,50}",
                           username := input("Admin username: ").strip()):
        print("Use 3-50 letters, numbers, dots, dashes or underscores.")
    while not 1 <= len(full_name := input("Full name: ").strip()) <= 150:
        print("Enter a name of up to 150 characters.")
    while True:
        password = getpass.getpass("Admin password (hidden, 12+ characters): ")
        if not 12 <= len(password) <= 128:
            print("Use 12 to 128 characters.")
        elif password != getpass.getpass("Repeat the password: "):
            print("The passwords do not match.")
        else:
            return username, full_name, password


def add_secret() -> None:
    text = ENV_FILE.read_text(encoding="utf-8")
    if re.search(rf"^{SECRET_NAME}=", text, re.MULTILINE):
        print("1. Token secret: already in .env")
        return
    with open(ENV_FILE, "a", encoding="utf-8", newline="\n") as file:
        if text and not text.endswith("\n"):
            file.write("\n")
        file.write(f"{SECRET_NAME}={secrets.token_urlsafe(48)}\n")
    print("1. Token secret: added to .env")


def main() -> int:
    if not ENV_FILE.exists():
        print("STOPPED: run backend\\create_api_user.py first.")
        return 1

    connection = None
    try:
        connection = mysql.connector.connect(
            host="localhost", user="root", database=DATABASE,
            password=getpass.getpass("MySQL root password (hidden): "),
        )
        cursor = connection.cursor()

        def count(sql, params=()):
            cursor.execute(sql, params)
            return cursor.fetchone()[0]

        has_admin = count(
            "SELECT COUNT(*) FROM users WHERE Role_Name = 'Admin'")
        # Ask before changing anything, so cancelling changes nothing.
        admin = None if has_admin else ask_admin()
        print()

        add_secret()

        if count(
            "SELECT COUNT(*) FROM information_schema.KEY_COLUMN_USAGE "
            "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'users' "
            "AND COLUMN_NAME = 'Role_Name' "
            "AND REFERENCED_TABLE_NAME = 'roles'", (DATABASE,)
        ):
            print("2. Role link: already present")
        else:
            cursor.execute(
                "ALTER TABLE users ADD CONSTRAINT fk_user_role "
                "FOREIGN KEY (Role_Name) REFERENCES roles (Role_Name) "
                "ON UPDATE CASCADE ON DELETE RESTRICT")
            print("2. Role link: added")

        added = 0
        for role in ROLES:
            if not count("SELECT COUNT(*) FROM roles WHERE Role_Name = %s",
                         (role[0],)):
                cursor.execute(
                    "INSERT INTO roles (Role_Name, Role_Description, "
                    "Can_View_Patient_Data, Can_View_AI_Predictions, "
                    "Can_Approve_Recommendations, Can_Manage_Users, "
                    "Created_By) VALUES (%s, %s, %s, %s, %s, %s, 'setup')",
                    role)
                added += 1
        connection.commit()
        print(f"3. Roles: {added} added, {len(ROLES) - added} already there")

        for grant in GRANTS:
            cursor.execute(f"GRANT {grant} TO {API_ACCOUNT}")
        print("4. API account permissions: set")

        if admin:
            username, full_name, password = admin
            cursor.execute(
                "INSERT INTO users (User_ID, Username, Password_Hash, "
                "Full_Name, User_Type, Role_Name, Password_Last_Changed, "
                "Created_By) VALUES (%s, %s, %s, %s, 'Admin', 'Admin', "
                "UTC_TIMESTAMP(), 'setup')",
                (str(uuid4()), username, hash_password(password), full_name))
            connection.commit()
            print(f"5. Admin account: created ({username})")
        else:
            print("5. Admin account: already present")

    except (mysql.connector.Error, OSError) as error:
        print(f"STOPPED: {error}\nFix the cause and run this again; "
              "finished steps will be skipped.")
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nCANCELLED.")
        return 1
    finally:
        if connection and connection.is_connected():
            connection.rollback()
            connection.close()

    print("\nLogin is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
