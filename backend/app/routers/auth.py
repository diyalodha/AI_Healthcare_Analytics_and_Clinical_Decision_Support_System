"""Login, logout and password change."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import OAuth2PasswordRequestForm

from ..auth import AuditDep, LoggedInDep, SettingsDep
from ..dependencies import DatabaseDep
from ..schemas import Me, PasswordChange, Token
from ..security import create_token, hash_password, verify_password


router = APIRouter(prefix="/auth", tags=["Login"])

# One message for every cause, so it does not reveal which accounts exist.
LOGIN_FAILED = (
    "Incorrect username or password, or the account is temporarily locked."
)


def count_attempt(db, settings, user_id: str) -> bool:
    """Count a password attempt; return False if the account is locked.

    Counting happens before the password is checked, so simultaneous
    guesses cannot get past the limit. MySQL applies the assignments
    from left to right, so the second one sees the new count.
    """
    with db.transaction() as cursor:
        cursor.execute(
            """
            UPDATE users
            SET Failed_Login_Attempts = IF(
                    Account_Locked_Until IS NULL,
                    COALESCE(Failed_Login_Attempts, 0) + 1, 1),
                Account_Locked_Until = IF(
                    Failed_Login_Attempts >= %s,
                    UTC_TIMESTAMP() + INTERVAL %s MINUTE, NULL)
            WHERE User_ID = %s
              AND (Account_Locked_Until IS NULL
                   OR Account_Locked_Until <= UTC_TIMESTAMP())
            """,
            (settings.login_max_failures, settings.login_lock_minutes,
             user_id),
        )
        return cursor.rowcount == 1


@router.post("/login", response_model=Token)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DatabaseDep, settings: SettingsDep, audit: AuditDep,
    response: Response,
):
    username = form.username.strip()[:100]
    account = db.fetch_one(
        """
        SELECT User_ID AS user_id, Password_Hash AS password_hash,
               Record_Version AS version,
               Password_Last_Changed IS NULL AS must_change_password
        FROM users
        WHERE Username = %s AND Account_Status = 'Active'
          AND Is_Active = 1 AND Is_Deleted = 0
        """,
        (username,),
    )

    allowed = bool(account) and count_attempt(db, settings,
                                              account["user_id"])
    correct = verify_password(
        form.password, account["password_hash"] if account else None
    )
    if not (allowed and correct):
        audit.record("LOGIN", "Login", "Login failed", username=username,
                     table="users", success=False,
                     record_id=account["user_id"] if account else None)
        raise HTTPException(401, LOGIN_FAILED,
                            {"WWW-Authenticate": "Bearer"})

    # Created first, so a missing secret cannot look like a login.
    token = create_token(settings, account["user_id"], account["version"])
    with db.transaction() as cursor:
        cursor.execute(
            """
            UPDATE users
            SET Failed_Login_Attempts = 0, Account_Locked_Until = NULL,
                Last_Login = UTC_TIMESTAMP(), Last_Login_IP = %s,
                Login_Count = COALESCE(Login_Count, 0) + 1
            WHERE User_ID = %s
            """,
            (audit.ip_address, account["user_id"]),
        )
        audit.record("LOGIN", "Login", "Logged in", username=username,
                     table="users", record_id=account["user_id"],
                     cursor=cursor)

    response.headers["Cache-Control"] = "no-store"
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.token_minutes,
        "must_change_password": account["must_change_password"],
    }


@router.get("/me", response_model=Me)
def me(user: LoggedInDep):
    return user


@router.post("/logout", status_code=204)
def logout(user: LoggedInDep, db: DatabaseDep, audit: AuditDep):
    """Log out everywhere: all of this user's tokens stop working."""
    with db.transaction() as cursor:
        cursor.execute(
            "UPDATE users SET Record_Version = Record_Version + 1, "
            "Last_Logout = UTC_TIMESTAMP() WHERE User_ID = %s",
            (user.user_id,),
        )
        audit.record("LOGOUT", "Login", "Logged out", user, table="users",
                     record_id=user.user_id, cursor=cursor)


@router.post("/change-password", status_code=204)
def change_password(
    body: PasswordChange, user: LoggedInDep, db: DatabaseDep,
    settings: SettingsDep, audit: AuditDep,
):
    """Change your own password. You need to log in again afterwards."""
    stored = db.fetch_one(
        "SELECT Password_Hash AS password_hash FROM users "
        "WHERE User_ID = %s", (user.user_id,),
    )
    current = body.current_password.get_secret_value()
    new = body.new_password.get_secret_value()

    # Counted like a login, so a stolen token cannot be used to guess.
    allowed = count_attempt(db, settings, user.user_id)
    if not (verify_password(current, stored["password_hash"]) and allowed):
        audit.record("UPDATE", "Login", "Password change refused", user,
                     table="users", record_id=user.user_id, success=False)
        raise HTTPException(
            400, "The current password is incorrect, or the account is "
                 "temporarily locked.")
    if new == current:
        raise HTTPException(400, "Choose a different password.")

    new_hash = hash_password(new)
    with db.transaction() as cursor:
        cursor.execute(
            """
            UPDATE users
            SET Password_Hash = %s, Password_Last_Changed = UTC_TIMESTAMP(),
                Failed_Login_Attempts = 0, Account_Locked_Until = NULL,
                Record_Version = Record_Version + 1, Updated_By = %s
            WHERE User_ID = %s
            """,
            (new_hash, user.username[:50], user.user_id),
        )
        audit.record("UPDATE", "Login", "Password changed", user,
                     table="users", record_id=user.user_id, cursor=cursor)
