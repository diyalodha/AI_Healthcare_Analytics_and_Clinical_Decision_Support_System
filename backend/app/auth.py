"""Who is logged in, what they may do, and the audit log."""

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer

from .config import Settings, get_settings
from .database import Database, get_database
from .security import read_token


# Every other role may only see patients linked to its own doctor record.
ROLES_WITH_ALL_PATIENTS = {"Nurse"}

SettingsDep = Annotated[Settings, Depends(get_settings)]
_bearer = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login",
                               auto_error=False)
# The website's login. Scripts in the browser cannot read this cookie.
COOKIE = "healthcare_session"


def from_website(request: Request) -> bool:
    """Whether the website sent this. Another site cannot add the header,
    because the browser would first ask this API, which does not agree."""
    return request.headers.get("X-Requested-With") == "website"


def sent_token(
    request: Request, token: Annotated[str | None, Depends(_bearer)],
) -> str:
    """The token of an API client, or else the website's cookie."""
    if token:
        return token
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Please log in.",
                            {"WWW-Authenticate": "Bearer"})
    if not from_website(request):
        raise HTTPException(403, "This request did not come from the website.")
    return token


@dataclass(frozen=True)
class CurrentUser:
    user_id: str
    username: str
    full_name: str
    role: str
    doctor_id: str | None
    must_change_password: bool
    can_view_patients: bool
    can_manage_users: bool
    can_view_risks: bool
    can_review_risks: bool
    patient_id: str | None = None

    @property
    def sees_all_patients(self) -> bool:
        return self.can_view_patients and self.role in ROLES_WITH_ALL_PATIENTS


def load_user(db: Database, user_id: str, version: int) -> CurrentUser | None:
    """Load an account if it, its role and the token are still valid."""
    row = db.fetch_one(
        """
        SELECT u.User_ID AS user_id, u.Username AS username,
               u.Full_Name AS full_name, u.Role_Name AS role,
               u.Doctor_ID AS doctor_id, u.Patient_ID AS patient_id,
               u.Password_Last_Changed IS NULL AS must_change_password,
               COALESCE(r.Can_View_Patient_Data, 0) AS can_view_patients,
               COALESCE(r.Can_Manage_Users, 0) AS can_manage_users,
               COALESCE(r.Can_View_AI_Predictions, 0) AS can_view_risks,
               COALESCE(r.Can_Approve_Recommendations, 0)
                   AS can_review_risks
        FROM users u
        JOIN roles r ON r.Role_Name = u.Role_Name
        WHERE u.User_ID = %s AND u.Record_Version = %s
          AND u.Account_Status = 'Active' AND u.Is_Active = 1
          AND u.Is_Deleted = 0 AND r.Role_Status = 'Active'
        """,
        (user_id, version),
    )
    if not row:
        return None
    for name in ("must_change_password", "can_view_patients",
                 "can_manage_users", "can_view_risks", "can_review_risks"):
        row[name] = bool(row[name])
    return CurrentUser(**row)


def logged_in_user(
    token: Annotated[str, Depends(sent_token)],
    settings: SettingsDep,
    db: Annotated[Database, Depends(get_database)],
) -> CurrentUser:
    claims = read_token(settings, token)
    user = load_user(db, *claims) if claims else None
    if not user:
        raise HTTPException(
            401, "Please log in again.", {"WWW-Authenticate": "Bearer"}
        )
    return user


# For the few actions allowed before a temporary password is replaced.
LoggedInDep = Annotated[CurrentUser, Depends(logged_in_user)]


def current_user(user: LoggedInDep) -> CurrentUser:
    if user.must_change_password:
        raise HTTPException(403, "Change your temporary password first.")
    return user


CurrentUserDep = Annotated[CurrentUser, Depends(current_user)]


class Audit:
    """Writes audit log entries for one request."""

    def __init__(self, request: Request,
                 db: Annotated[Database, Depends(get_database)]):
        self._request = request
        self._db = db
        self.ip_address = request.client.host[:50] if request.client else None

    def record(
        self,
        action: Literal["LOGIN", "LOGOUT", "INSERT", "UPDATE", "VIEW"],
        module: str,
        description: str,
        user: CurrentUser | None = None,
        username: str | None = None,
        table: str | None = None,
        record_id: str | None = None,
        success: bool = True,
        cursor=None,
    ) -> None:
        """Save an entry; pass a cursor to include it in a transaction."""
        request = self._request
        sql = """
            INSERT INTO audit_log (
                User_ID, Username, User_Role, Action_Type, Module_Name,
                Table_Name, Record_ID, Action_Description, Request_Method,
                API_Endpoint, IP_Address, Action_Status, Severity_Level
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        params = (
            user.user_id if user else None,
            user.username if user else username,
            user.role if user else None,
            action, module, table, record_id, description,
            request.method, request.url.path[:255],
            self.ip_address,
            "Success" if success else "Failed",
            "Low" if success else "Medium",
        )
        if cursor:
            cursor.execute(sql, params)
        else:
            with self._db.transaction() as own_cursor:
                own_cursor.execute(sql, params)


AuditDep = Annotated[Audit, Depends()]


def patient_viewer(user: CurrentUserDep, audit: AuditDep) -> CurrentUser:
    if not user.can_view_patients:
        audit.record("VIEW", "Patients", "Not allowed to view patient records",
                     user, table="patients", success=False)
        raise HTTPException(403, "Your role cannot view patient records.")
    return user


PatientViewerDep = Annotated[CurrentUser, Depends(patient_viewer)]


def staff(user: CurrentUserDep) -> CurrentUser:
    """Patients see their own record only, not the hospital's numbers."""
    if user.patient_id or user.role == "Patient":
        raise HTTPException(403, "This page is for the hospital's staff.")
    return user


def patient(user: CurrentUserDep) -> CurrentUser:
    if not user.patient_id:
        raise HTTPException(403, "This page is for patients.")
    return user


PatientDep = Annotated[CurrentUser, Depends(patient)]


def risk_viewer(user: PatientViewerDep, audit: AuditDep) -> CurrentUser:
    if not user.can_view_risks:
        audit.record("VIEW", "Risks", "Not allowed to view risk estimates",
                     user, table="prediction_sessions", success=False)
        raise HTTPException(403, "Your role cannot view risk estimates.")
    return user


def risk_reviewer(user: Annotated[CurrentUser, Depends(risk_viewer)],
                  audit: AuditDep) -> CurrentUser:
    """Only a doctor account can sign a decision."""
    if not (user.can_review_risks and user.doctor_id):
        audit.record("UPDATE", "Risks", "Not allowed to review or plan care",
                     user, table="prediction_sessions", success=False)
        raise HTTPException(403, "Only doctors can do this.")
    return user


def user_manager(user: CurrentUserDep, audit: AuditDep) -> CurrentUser:
    if not user.can_manage_users:
        audit.record("VIEW", "Users", "Not allowed to manage users",
                     user, table="users", success=False)
        raise HTTPException(403, "Your role cannot manage users.")
    return user


RiskViewerDep = Annotated[CurrentUser, Depends(risk_viewer)]
RiskReviewerDep = Annotated[CurrentUser, Depends(risk_reviewer)]
UserManagerDep = Annotated[CurrentUser, Depends(user_manager)]
