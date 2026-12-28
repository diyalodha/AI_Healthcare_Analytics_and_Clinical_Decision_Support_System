"""The patient portal. Every route is about the logged-in patient only."""

import mysql.connector
from fastapi import APIRouter, HTTPException
from mysql.connector import errorcode

from ..auth import AuditDep, PatientDep
from ..dependencies import DatabaseDep, lock, not_deleted
from ..guidelines import RULES
from ..notify import tell
from ..schemas import (
    Created, Insights, Profile, RefillRequest, TreatingDoctor,
)
from .appointments import treating_doctors
from .decisions import DECIDED
from .risks import AVERAGE, current_risks


router = APIRouter(prefix="/me", tags=["Patient portal"])


@router.get("/profile", response_model=Profile)
def my_profile(patient: PatientDep, db: DatabaseDep):
    person = db.fetch_one(
        f"""
        SELECT p.Phone AS phone, p.Email AS email,
               CONCAT_WS(', ', p.Address_Line, p.City, p.State) AS address,
               p.Emergency_Contact_Name AS emergency_name,
               p.Emergency_Contact_Number AS emergency_number,
               p.Emergency_Contact_Relationship AS emergency_relationship
        FROM patients p WHERE p.Patient_ID = %s AND {not_deleted('p')}
        """, (patient.patient_id,))
    if not person:
        raise HTTPException(404, "Your record was not found.")
    try:
        insurance = db.fetch_all(
            """
            SELECT i.Provider_Name AS provider,
                   m.Policy_Number AS policy_number,
                   m.Policy_Type AS policy_type,
                   m.Policy_Start_Date AS starts, m.Policy_End_Date AS ends,
                   m.Policy_Status AS status
            FROM patient_insurance_map m
            JOIN insurance_providers i ON i.Insurance_ID = m.Insurance_ID
            WHERE m.Patient_ID = %s
            ORDER BY m.Policy_End_Date DESC, m.Policy_Number
            """, (patient.patient_id,))
    except mysql.connector.Error as error:
        if error.errno != errorcode.ER_TABLEACCESS_DENIED_ERROR:
            raise
        insurance = None
    return {**person, "insurance": insurance}


@router.get("/doctors", response_model=list[TreatingDoctor])
def my_doctors(patient: PatientDep, db: DatabaseDep):
    """The doctors who admitted, diagnosed or treated the patient."""
    return treating_doctors(db, patient.patient_id)


@router.get("/insights", response_model=Insights)
def my_insights(patient: PatientDep, db: DatabaseDep, audit: AuditDep):
    """Estimates that a doctor agreed with or corrected, and next steps.

    Estimates without a review and rejected ones are not mentioned.
    """
    risks = current_risks(db, patient.patient_id)
    insights = []
    for group in (risks["diseases"], risks["readmission"]):
        for found in group["estimates"] if group else ():
            if found.get("review_status") not in ("Approved", "Modified"):
                continue
            changed = found["doctor_level"]
            insights.append({
                "risk": found["risk"], "name": found["name"],
                "level": changed or found["level"],
                "risk_percent": None if changed else found["risk_percent"],
                "average_percent": AVERAGE.search(
                    found["reasons"]["explanation"]).group(1),
                "changed_by_doctor": bool(changed),
                "estimated_at": group["estimated_at"],
                "similar": None if changed else found["similar"]})
    rules = {rule.key: rule for rule in RULES}
    steps = [
        {**row, "source": rules[row["key"]].source,
         "url": rules[row["key"]].url}
        for row in db.fetch_all(
            f"""
            SELECT c.Model_Version AS `key`, c.Recommended_Action AS action,
                   c.Reviewed_Date AS decided_at,
                   CONCAT(doc.First_Name, ' ', doc.Last_Name) AS doctor_name
            {DECIDED} AND c.Recommendation_Status = 'Accepted'
            ORDER BY c.Reviewed_Date DESC, c.Recommendation_ID
            """, (patient.patient_id,)) if row["key"] in rules]
    audit.record("VIEW", "Risks", "Opened own health insights", patient,
                 table="prediction_sessions", record_id=patient.patient_id)
    return {"insights": insights, "steps": steps}


@router.post("/refills", response_model=Created, status_code=201)
def ask_for_refill(body: RefillRequest, patient: PatientDep,
                   db: DatabaseDep, audit: AuditDep):
    """Ask the doctor who prescribed a medicine for more of it."""
    prescription_id = str(body.prescription_id)
    found = db.fetch_one(
        f"""
        SELECT r.Doctor_ID AS doctor_id, r.Prescription_Status AS status
        FROM prescriptions r
        WHERE r.Prescription_ID = %s AND r.Patient_ID = %s
          AND {not_deleted('r')}
        """, (prescription_id, patient.patient_id))
    if not found:
        raise HTTPException(404, "Prescription not found.")
    if found["status"] in ("Cancelled", "Discontinued"):
        raise HTTPException(
            422, "Your doctor stopped this prescription. Please book an "
                 "appointment instead.")
    with db.transaction() as cursor:
        lock(cursor, f"refill-{prescription_id}")
        cursor.execute(
            "SELECT n.Notification_ID AS id FROM notifications n "
            "WHERE n.Doctor_ID = %s AND n.Related_Record_ID = %s "
            "AND n.Notification_Title = 'Refill request' AND n.Is_Read = 0",
            (found["doctor_id"], prescription_id))
        if cursor.fetchall():
            raise HTTPException(
                409, "You already asked. Your doctor has not read it yet.")
        tell(cursor, patient, "Prescription", "Refill request",
             f"{patient.full_name} asks for more of a prescribed medicine.",
             f"/patients/{patient.patient_id}?tab=prescriptions",
             prescription_id, doctor_id=found["doctor_id"])
        audit.record("INSERT", "Prescriptions", "Asked for a refill",
                     patient, table="notifications",
                     record_id=prescription_id, cursor=cursor)
    return {"id": prescription_id}
