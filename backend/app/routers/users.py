"""User management and audit log (for roles that may manage users)."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

import mysql.connector
from fastapi import APIRouter, HTTPException, Query
from mysql.connector import errorcode

from ..auth import AuditDep, UserManagerDep
from ..dependencies import DatabaseDep, DateRangeDep, PageDep, not_deleted
from ..schemas import (
    AuditEntry, NewUser, Page, PasswordReset, User, UserNames, UserStatus,
    UserSummary,
)
from ..security import hash_password


router = APIRouter(tags=["User management"])

COLUMNS = """
    u.User_ID AS user_id, u.Username AS username,
    u.Full_Name AS full_name, u.Email AS email, u.Role_Name AS role,
    u.Doctor_ID AS doctor_id, u.Patient_ID AS patient_id,
    u.Account_Status AS account_status,
    u.Last_Login AS last_login,
    u.Password_Last_Changed IS NULL AS must_change_password,
    COALESCE(u.Account_Locked_Until > UTC_TIMESTAMP(), 0) AS is_locked
"""


def find_user(db, user_id: str) -> dict:
    user = db.fetch_one(
        f"SELECT {COLUMNS} FROM users u "
        f"WHERE u.User_ID = %s AND {not_deleted('u')}", (user_id,),
    )
    if not user:
        raise HTTPException(404, "User not found.")
    return user


@router.get("/users", response_model=Page[User])
def list_users(manager: UserManagerDep, db: DatabaseDep, paging: PageDep):
    return db.fetch_page(
        COLUMNS, f"users u WHERE {not_deleted('u')}", "u.Username", (),
        paging.page, paging.page_size,
    )


@router.get("/users/summary", response_model=UserSummary)
def summarise_users(manager: UserManagerDep, db: DatabaseDep):
    roles = db.fetch_all(
        f"""
        SELECT COALESCE(u.Role_Name, 'No role') AS role, COUNT(*) AS users,
               SUM(u.Account_Status = 'Active') AS active,
               SUM(u.Account_Status = 'Active'
                   AND u.Password_Last_Changed IS NULL) AS waiting,
               SUM(COALESCE(u.Account_Locked_Until > UTC_TIMESTAMP(), 0))
                   AS locked
        FROM users u WHERE {not_deleted('u')}
        GROUP BY role ORDER BY users DESC, role
        """)
    actions = db.fetch_all(
        """
        SELECT a.Action_Type = 'LOGIN' AS login,
               a.Action_Status = 'Failed' AS failed, COUNT(*) AS entries
        FROM audit_log a
        WHERE a.Action_Timestamp >= NOW() - INTERVAL 1 DAY
        GROUP BY login, failed
        """)
    counts = {(row["login"], row["failed"]): row["entries"]
              for row in actions}

    def total(name):
        return sum(int(row[name]) for row in roles)
    return {
        "roles": roles, "active": total("active"),
        "waiting_for_first_login": total("waiting"),
        "locked": total("locked"), "logins": counts.get((1, 0), 0),
        "failed_logins": counts.get((1, 1), 0),
        "refused_requests": counts.get((0, 1), 0),
    }


@router.post("/users", response_model=User, status_code=201)
def create_user(body: NewUser, manager: UserManagerDep, db: DatabaseDep,
                audit: AuditDep):
    """Create an account with a temporary password.

    The user must replace the password at first login.
    """
    doctor_id = str(body.doctor_id) if body.doctor_id else None
    if doctor_id and not db.fetch_one(
        "SELECT d.Doctor_ID FROM doctors d "
        f"WHERE d.Doctor_ID = %s AND {not_deleted('d')}", (doctor_id,),
    ):
        raise HTTPException(422, "There is no doctor with this doctor_id.")

    patient_id = str(body.patient_id) if body.patient_id else None
    if patient_id and not db.fetch_one(
        "SELECT p.Patient_ID FROM patients p "
        f"WHERE p.Patient_ID = %s AND {not_deleted('p')}", (patient_id,),
    ):
        raise HTTPException(422, "There is no patient with this patient_id.")

    user_id = str(uuid4())
    password_hash = hash_password(body.temporary_password.get_secret_value())
    try:
        with db.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO users (
                    User_ID, Username, Password_Hash, Email, Full_Name,
                    Doctor_ID, Patient_ID, User_Type, Role_Name, Created_By
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (user_id, body.username, password_hash, body.email,
                 body.full_name, doctor_id, patient_id, body.role, body.role,
                 manager.username[:50]),
            )
            audit.record("INSERT", "Users", f"Created {body.role} account",
                         manager, table="users", record_id=user_id,
                         cursor=cursor)
    except mysql.connector.IntegrityError as error:
        if error.errno == errorcode.ER_DUP_ENTRY:
            raise HTTPException(
                409, "This patient already has an account."
                if "uq_user_patient" in str(error)
                else "This username or email is already in use.") from None
        raise
    return find_user(db, user_id)


@router.patch("/users/{user_id}", response_model=User)
def rename_user(user_id: UUID, body: UserNames, manager: UserManagerDep,
                db: DatabaseDep, audit: AuditDep):
    """Change the username or full name. The user stays logged in."""
    user = find_user(db, str(user_id))
    changes = [(column, user[field], new) for column, field, new in (
        ("Username", "username", body.username),
        ("Full_Name", "full_name", body.full_name),
    ) if new and new != user[field]]
    try:
        with db.transaction() as cursor:
            for column, old, new in changes:
                cursor.execute(
                    f"UPDATE users SET {column} = %s, Updated_By = %s "
                    "WHERE User_ID = %s",
                    (new, manager.username[:50], user["user_id"]))
                # The old name explains earlier entries in the audit log.
                audit.record(
                    "UPDATE", "Users",
                    f"Changed {column.lower().replace('_', ' ')} "
                    f"from {old} to {new}", manager, table="users",
                    record_id=user["user_id"], cursor=cursor)
    except mysql.connector.IntegrityError as error:
        if error.errno == errorcode.ER_DUP_ENTRY:
            raise HTTPException(
                409, "This username is already in use.") from None
        raise
    return find_user(db, user["user_id"])


@router.patch("/users/{user_id}/status", response_model=User)
def set_user_status(user_id: UUID, body: UserStatus, manager: UserManagerDep,
                    db: DatabaseDep, audit: AuditDep):
    """Activate or deactivate an account. Deactivating logs the user out."""
    user = find_user(db, str(user_id))
    if user["user_id"] == manager.user_id:
        raise HTTPException(400, "You cannot change your own status.")

    with db.transaction() as cursor:
        cursor.execute(
            "UPDATE users SET Account_Status = %s, "
            "Record_Version = Record_Version + 1, Updated_By = %s "
            "WHERE User_ID = %s",
            (body.account_status, manager.username[:50], user["user_id"]),
        )
        audit.record("UPDATE", "Users",
                     f"Set account status to {body.account_status}", manager,
                     table="users", record_id=user["user_id"], cursor=cursor)
    return find_user(db, user["user_id"])


@router.post("/users/{user_id}/reset-password", response_model=User)
def reset_password(user_id: UUID, body: PasswordReset,
                   manager: UserManagerDep, db: DatabaseDep, audit: AuditDep):
    """Set a temporary password, unlock the account and log the user out."""
    user = find_user(db, str(user_id))
    if user["user_id"] == manager.user_id:
        raise HTTPException(400, "Use change-password for your own account.")

    password_hash = hash_password(body.temporary_password.get_secret_value())
    with db.transaction() as cursor:
        cursor.execute(
            """
            UPDATE users
            SET Password_Hash = %s, Password_Last_Changed = NULL,
                Failed_Login_Attempts = 0, Account_Locked_Until = NULL,
                Record_Version = Record_Version + 1, Updated_By = %s
            WHERE User_ID = %s
            """,
            (password_hash, manager.username[:50], user["user_id"]),
        )
        audit.record("UPDATE", "Users", "Reset password", manager,
                     table="users", record_id=user["user_id"], cursor=cursor)
    return find_user(db, user["user_id"])


@router.get("/audit-log", response_model=Page[AuditEntry])
def list_audit_log(
    manager: UserManagerDep, db: DatabaseDep, paging: PageDep,
    dates: DateRangeDep,
    username: Annotated[str | None, Query(max_length=100)] = None,
    record_id: UUID | None = None,
    action_type: Literal[
        "LOGIN", "LOGOUT", "INSERT", "UPDATE", "VIEW"] | None = None,
):
    """Newest entries first. record_id finds who viewed a patient."""
    conditions, params = ["1 = 1"], []
    for column, value in (
        ("Username", username),
        ("Record_ID", str(record_id) if record_id else None),
        ("Action_Type", action_type),
    ):
        if value:
            conditions.append(f"a.{column} = %s")
            params.append(value)
    in_range, days = dates.where("a.Action_Timestamp")
    params += days
    return db.fetch_page(
        """
        a.Audit_ID AS audit_id, a.Action_Timestamp AS action_timestamp,
        a.Username AS username, a.User_Role AS user_role,
        a.Action_Type AS action_type, a.Module_Name AS module_name,
        a.Action_Description AS action_description,
        a.Record_ID AS record_id, a.API_Endpoint AS api_endpoint,
        a.IP_Address AS ip_address, a.Action_Status AS action_status
        """,
        f"audit_log a WHERE {' AND '.join(conditions)}{in_range}",
        "a.Action_Timestamp DESC, a.Audit_ID",
        tuple(params), paging.page, paging.page_size,
    )
