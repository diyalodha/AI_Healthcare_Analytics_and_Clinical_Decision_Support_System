"""Admin portal: roles, doctors and the state of the system."""

import json
import time
from functools import lru_cache
from uuid import UUID

import mysql.connector
from fastapi import APIRouter, HTTPException
from mysql.connector import errorcode

from ..auth import AuditDep, UserManagerDep
from ..dependencies import DatabaseDep, not_deleted
from ..schemas import DoctorChange, DoctorDetail, Role, SystemStatus
from .analytics import MODEL_DIR
from .doctors import get_doctor
from .risks import DISEASES


router = APIRouter(tags=["Administration"])


@router.get("/roles", response_model=list[Role])
def list_roles(manager: UserManagerDep, db: DatabaseDep):
    """What each role may do. The rights are set by the setup scripts."""
    return db.fetch_all(
        f"""
        SELECT r.Role_Name AS role, r.Role_Description AS description,
               COALESCE(r.Can_View_Patient_Data, 0) AS can_view_patients,
               COALESCE(r.Can_View_AI_Predictions, 0) AS can_view_risks,
               COALESCE(r.Can_Approve_Recommendations, 0)
                   AS can_review_risks,
               COALESCE(r.Can_Manage_Users, 0) AS can_manage_users,
               COALESCE(r.Can_View_Financial_Data, 0) AS can_view_finances,
               (SELECT COUNT(*) FROM users u
                WHERE u.Role_Name = r.Role_Name
                  AND {not_deleted('u')}) AS users
        FROM roles r WHERE r.Role_Status = 'Active' ORDER BY r.Role_Name
        """)


@router.patch("/doctors/{doctor_id}", response_model=DoctorDetail)
def change_doctor(doctor_id: UUID, body: DoctorChange,
                  manager: UserManagerDep, db: DatabaseDep, audit: AuditDep):
    """Move a doctor to another department, or change their status."""
    doctor = get_doctor(doctor_id, db)
    department = str(body.department_id) if body.department_id else None
    if department and not db.fetch_one(
        "SELECT dep.Department_ID FROM departments dep WHERE "
        f"dep.Department_ID = %s AND {not_deleted('dep')}", (department,),
    ):
        raise HTTPException(422, "There is no such department.")
    changes = {column: (label, new) for column, label, old, new in (
        ("Department_ID", "department", doctor["department_id"], department),
        ("Availability_Status", "availability",
         doctor["availability_status"], body.availability_status),
        ("Status", "status", doctor["status"], body.status),
    ) if new and new != old}
    if not changes:
        return doctor
    try:
        with db.transaction() as cursor:
            cursor.execute(
                "UPDATE doctors SET "
                + "".join(f"{column} = %s, " for column in changes)
                + "Updated_By = %s, Record_Version = Record_Version + 1 "
                "WHERE Doctor_ID = %s",
                (*(new for _, new in changes.values()),
                 manager.username[:50], doctor["doctor_id"]))
            audit.record(
                "UPDATE", "Doctors", "Changed " + ", ".join(
                    label for label, _ in changes.values()),
                manager, table="doctors", record_id=doctor["doctor_id"],
                cursor=cursor)
    except mysql.connector.Error as error:
        if error.errno in (errorcode.ER_TABLEACCESS_DENIED_ERROR,
                           errorcode.ER_COLUMNACCESS_DENIED_ERROR):
            raise HTTPException(
                503, "Run backend.setup_portals first.") from None
        raise
    return get_doctor(doctor_id, db)


@lru_cache
def read_models() -> list[dict]:
    names = {f"multi_disease_risk_v1/{key}": wording
             for key, (_, wording, _) in DISEASES.items()}
    names["readmission_risk_v1"] = "readmission within 30 days"
    models = []
    for file, name in names.items():
        details = json.loads(
            (MODEL_DIR / f"{file}.json").read_text(encoding="utf-8"))
        models.append({
            "name": name, "version": file.split("/")[0],
            "trained_on": details["trained_on"],
            "data": details["data"]["name"],
            "training_records": details["data"]["train"],
            "file_present": (MODEL_DIR / f"{file}.joblib").exists()})
    return models


@router.get("/system", response_model=SystemStatus)
def system_status(manager: UserManagerDep, db: DatabaseDep):
    """The database, its tables and the model files in use."""
    started = time.perf_counter()
    version = db.fetch_one("SELECT VERSION() AS version")["version"]
    answer_ms = 1000 * (time.perf_counter() - started)
    tables = db.fetch_all(
        """
        SELECT t.TABLE_NAME AS name, COALESCE(t.TABLE_ROWS, 0) AS records,
               (t.DATA_LENGTH + t.INDEX_LENGTH) / 1048576 AS megabytes
        FROM information_schema.TABLES t
        WHERE t.TABLE_SCHEMA = DATABASE() ORDER BY records DESC, name
        """)
    try:
        models = read_models()
    except OSError:
        models = []
    return {"database_version": version, "database_answer_ms": answer_ms,
            "tables": tables, "models": models}
