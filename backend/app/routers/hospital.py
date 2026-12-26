"""Overview for the dashboard, alerts, and the lab and pharmacy lists.

Only alerts depend on who asks; the rest identifies no patient.
"""

from collections import Counter
from datetime import timedelta
from typing import Annotated

import mysql.connector
from fastapi import APIRouter, Query
from mysql.connector import errorcode

from ..auth import CurrentUserDep
from ..dependencies import (
    DatabaseDep, PageDep, not_deleted, own_patients, starts_with,
)
from ..schemas import (
    Alert, LabTest, Medication, Overview, Page, PharmacySummary,
)
from .analytics import kept
from .risks import from_model


router = APIRouter(tags=["Hospital"])

DAYS = 30


def if_allowed(db, sql: str) -> dict | None:
    """None if backend.setup_portals has not given access yet."""
    try:
        return db.fetch_one(sql)
    except mysql.connector.Error as error:
        if error.errno == errorcode.ER_TABLEACCESS_DENIED_ERROR:
            return None
        raise


def most_first(counts: dict) -> list[dict]:
    return [{"name": name, "count": found} for name, found in
            sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def recent_admissions(db) -> dict:
    """The latest 30 days that have records, and the 30 days before."""
    latest = db.fetch_one(
        f"SELECT DATE(MAX(a.Admission_Date)) AS day FROM admissions a "
        f"WHERE {not_deleted('a')}")["day"]
    if not latest:
        return {"admissions_until": None, "days": [], "previous": 0,
                "types": [], "departments": []}
    start = latest - timedelta(days=DAYS - 1)
    rows = db.fetch_all(
        f"""
        SELECT DATE(a.Admission_Date) AS day,
               a.Department_ID AS department, a.Admission_Type AS type,
               COUNT(*) AS found
        FROM admissions a
        WHERE a.Admission_Date >= %s AND {not_deleted('a')}
        GROUP BY day, department, type
        """, (start - timedelta(days=DAYS),))
    names = {row["id"]: row["name"] for row in db.fetch_all(
        "SELECT dep.Department_ID AS id, dep.Department_Name AS name "
        "FROM departments dep")}
    days = {start + timedelta(days=n): 0 for n in range(DAYS)}
    departments, types = Counter(), Counter()
    previous = 0
    for row in rows:
        if row["day"] < start:
            previous += row["found"]
        else:
            days[row["day"]] += row["found"]
            departments[names[row["department"]]] += row["found"]
            types[row["type"] or "Not recorded"] += row["found"]
    return {
        "admissions_until": latest, "previous": previous,
        "days": [{"day": day, "admissions": found}
                 for day, found in days.items()],
        "types": most_first(types), "departments": most_first(departments),
    }


@router.get("/overview", response_model=Overview)
def overview(user: CurrentUserDep, db: DatabaseDep):
    """The numbers at the top of the dashboard."""
    doctors = db.fetch_one(
        f"""
        SELECT COUNT(*) AS total,
               COALESCE(SUM(d.Availability_Status = 'Available'
                            AND d.Status = 'Active'), 0) AS available
        FROM doctors d WHERE {not_deleted('d')}
        """)
    beds = if_allowed(
        db, "SELECT COUNT(*) AS total, "
            "COALESCE(SUM(b.Bed_Status = 'Occupied'), 0) AS occupied "
            "FROM beds b WHERE b.Is_Active = 1")
    today = if_allowed(
        db, "SELECT COUNT(*) AS found FROM appointments t "
            "WHERE t.Appointment_Date = CURDATE() "
            f"AND t.Status <> 'Cancelled' AND {not_deleted('t')}")
    patients = db.fetch_one(
        f"SELECT COUNT(*) AS total FROM patients p WHERE {not_deleted('p')}")
    return {
        **kept("recent", db, recent_admissions),
        "patients": patients["total"],
        "doctors": doctors["total"],
        "doctors_available": doctors["available"],
        "beds": beds, "appointments_today": today and today["found"],
    }


@router.get("/alerts", response_model=list[Alert])
def alerts(user: CurrentUserDep, db: DatabaseDep):
    """What needs the user's attention now, worked out from the records."""
    found = []

    def add(count, priority: str, title: str, path: str) -> None:
        if count:
            found.append({"count": count, "priority": priority,
                          "title": title, "path": path})

    if user.can_manage_users:
        row = db.fetch_one(
            f"""
            SELECT COALESCE(SUM(u.Account_Locked_Until > UTC_TIMESTAMP()), 0)
                       AS locked,
                   COALESCE(SUM(u.Password_Last_Changed IS NULL), 0) AS new
            FROM users u
            WHERE u.Account_Status = 'Active' AND {not_deleted('u')}
            """)
        add(row["locked"], "High", "Accounts locked after wrong passwords",
            "/users")
        add(db.fetch_one(
            "SELECT COUNT(*) AS found FROM audit_log a "
            "WHERE a.Action_Timestamp >= NOW() - INTERVAL 1 DAY "
            "AND a.Action_Type = 'LOGIN' AND a.Action_Status = 'Failed'"
            )["found"], "Medium", "Failed logins in the last 24 hours",
            "/audit-log")
        add(row["new"], "Low", "Users who have not logged in yet", "/users")
    if user.can_review_risks and user.doctor_id:
        mine, params = own_patients(user)
        add(db.fetch_one(
            f"""
            SELECT
              (SELECT COUNT(*) FROM disease_risk_predictions r
               WHERE {from_model('r')} AND r.Risk_Level = 'High'
                 AND r.Doctor_Review_Status = 'Pending' AND r.Patient_ID IN
                     (SELECT mine.Patient_ID FROM ({mine}) mine))
              + (SELECT COUNT(*) FROM patient_prediction_sessions_map m
                 WHERE m.Mapping_Number LIKE 'ML-REA-%' AND {from_model('m')}
                   AND m.AI_Risk_Level = 'High' AND m.Doctor_Reviewed = 0
                   AND m.Patient_ID IN
                       (SELECT mine.Patient_ID FROM ({mine}) mine)) AS found
            """, (*params, *params))["found"], "High",
            "High results waiting for your review",
            "/reviews?level=High")
    if user.can_view_patients:
        own, params = ("1 = 1", ()) if user.sees_all_patients else (
            "f.Doctor_ID = %s", (user.doctor_id,))
        row = db.fetch_one(
            f"""
            SELECT COALESCE(SUM(f.Planned_Followup_Date < CURDATE()), 0)
                       AS overdue,
                   COALESCE(SUM(f.Planned_Followup_Date = CURDATE()), 0)
                       AS today
            FROM patient_care_followup_map f
            WHERE f.Followup_Status = 'Scheduled' AND {own}
              AND {not_deleted('f')}
            """, params)
        add(row["overdue"], "High", "Follow-ups whose date has passed", "/")
        add(row["today"], "Medium", "Follow-ups planned for today", "/")
    return found


def count_lab(db) -> dict:
    # Read from an index alone; the names are in another table.
    return {row["id"]: row["found"] for row in db.fetch_all(
        "SELECT l.Lab_Test_ID AS id, COUNT(*) AS found FROM lab_results l "
        "GROUP BY l.Lab_Test_ID")}


@router.get("/lab-tests", response_model=list[LabTest])
def lab_tests(db: DatabaseDep):
    """The tests of the laboratory and how many results each has."""
    counts = kept("lab", db, count_lab)
    return [{**row, "results": counts.get(row["lab_test_id"], 0)}
            for row in db.fetch_all(
                f"""
                SELECT t.Lab_Test_ID AS lab_test_id, t.Test_Name AS name,
                       t.Test_Category AS category,
                       t.Sample_Type AS sample_type, t.Unit AS unit,
                       t.Reference_Range AS reference_range,
                       t.Status AS status
                FROM lab_tests t WHERE {not_deleted('t')}
                ORDER BY t.Test_Name
                """)]


@router.get("/medications", response_model=Page[Medication])
def medications(
    db: DatabaseDep, paging: PageDep,
    search: Annotated[
        str | None,
        Query(min_length=2, max_length=100,
              description="Start of the name or generic name")] = None,
    drug_class: Annotated[str | None, Query(max_length=100)] = None,
):
    conditions, params = [not_deleted("m")], []
    if search:
        conditions.append(
            "(m.Medication_Name LIKE %s OR m.Generic_Name LIKE %s)")
        params += [starts_with(search)] * 2
    if drug_class:
        conditions.append("m.Drug_Class = %s")
        params.append(drug_class)
    return db.fetch_page(
        """
        m.Medication_ID AS medication_id, m.Medication_Name AS name,
        m.Generic_Name AS generic_name, m.Drug_Class AS drug_class,
        m.Used_For AS used_for, m.Dosage_Form AS dosage_form,
        m.Strength AS strength, m.Status AS status
        """,
        f"medications m WHERE {' AND '.join(conditions)}",
        "m.Medication_Name, m.Medication_ID", tuple(params),
        paging.page, paging.page_size)


def count_pharmacy(db) -> dict:
    medicines = {row["id"]: row for row in db.fetch_all(
        "SELECT m.Medication_ID AS id, m.Medication_Name AS name, "
        "COALESCE(m.Drug_Class, 'Other') AS class FROM medications m "
        f"WHERE {not_deleted('m')}")}
    used = db.fetch_all(
        "SELECT x.Medication_ID AS id, COUNT(*) AS found "
        "FROM prescription_medications x GROUP BY x.Medication_ID")
    classes: dict[str, int] = {row["class"]: 0 for row in medicines.values()}
    top = []
    for row in used:
        if medicine := medicines.get(row["id"]):
            classes[medicine["class"]] += row["found"]
            top.append({"name": medicine["name"], "count": row["found"]})
    top.sort(key=lambda row: (-row["count"], row["name"]))
    return {
        "medicines": len(medicines),
        "prescribed": sum(classes.values()), "top": top[:10],
        "classes": most_first(classes),
    }


@router.get("/medications/summary", response_model=PharmacySummary)
def pharmacy_summary(db: DatabaseDep):
    """How often each class of medicine was prescribed."""
    return kept("pharmacy", db, count_pharmacy)
