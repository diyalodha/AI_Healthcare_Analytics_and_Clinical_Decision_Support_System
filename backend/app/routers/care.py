"""What a doctor adds to a patient's record, and records shown beside it.

A doctor can only write for their own patients. Nothing is ever deleted: a
wrong entry gets another status.
"""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query

from ..auth import AuditDep, CurrentUser, PatientViewerDep, RiskReviewerDep
from ..dependencies import (
    DatabaseDep, DateRangeDep, PageDep, PatientIdDep, not_deleted,
    own_patients,
)
from ..notify import tell_patient
from ..schemas import (
    Allergy, Created, DiagnosisStatus, DischargeSummary, Disease,
    FollowUpOutcome, NewDiagnosis, NewNote, NewPrescription, Note, Page,
    PrescriptionStatus, Vaccination,
)
from .patients import patient_page


router = APIRouter(tags=["Care"])


def new_number(prefix: str, record_id: str) -> str:
    return f"{prefix}-{record_id.replace('-', '')[:24]}"


# ------------------------------------------------------------
# Records that are only read
# ------------------------------------------------------------

@router.get("/patients/{patient_id}/allergies", response_model=list[Allergy])
def list_allergies(patient_id: PatientIdDep, db: DatabaseDep):
    return db.fetch_all(
        f"""
        SELECT a.Allergy_Record_ID AS allergy_id, a.Allergy_Name AS name,
               a.Allergy_Category AS category,
               a.Allergy_Severity AS severity, a.Reaction AS reaction,
               a.First_Observed_Date AS first_observed
        FROM patient_allergies a
        WHERE a.Patient_ID = %s AND a.Is_Active = 1 AND {not_deleted('a')}
        ORDER BY a.Allergy_Severity DESC, a.Allergy_Name
        """, (patient_id,))


@router.get("/patients/{patient_id}/vaccinations",
            response_model=Page[Vaccination])
def list_vaccinations(patient_id: PatientIdDep, db: DatabaseDep,
                      paging: PageDep, dates: DateRangeDep):
    return patient_page(
        db, patient_id, paging, dates,
        "r.Vaccination_Record_ID AS vaccination_id, r.Vaccine_Name AS name, "
        "r.Dose_Number AS dose, r.Vaccination_Date AS date, "
        "r.Vaccination_Status AS status",
        "vaccination_history", "",
        "Vaccination_Date", "Vaccination_Record_ID")


@router.get("/patients/{patient_id}/discharge-summaries",
            response_model=Page[DischargeSummary])
def list_discharge_summaries(patient_id: PatientIdDep, db: DatabaseDep,
                             paging: PageDep, dates: DateRangeDep):
    """Without the example AI values that the table also holds."""
    in_range, days = dates.where("s.Discharge_Date")
    return db.fetch_page(
        """
        s.Discharge_ID AS discharge_id, s.Discharge_Date AS discharge_date,
        s.Final_Diagnosis AS final_diagnosis,
        s.Treatment_Provided AS treatment,
        s.Follow_Up_Instructions AS instructions,
        s.Condition_At_Discharge AS condition_at_discharge,
        CONCAT(doc.First_Name, ' ', doc.Last_Name) AS doctor_name
        """,
        "discharge_summary s "
        "LEFT JOIN doctors doc ON doc.Doctor_ID = s.Doctor_ID "
        "WHERE s.Patient_ID = %s AND COALESCE(s.Is_Active, 1) = 1"
        + in_range,
        "s.Discharge_Date DESC, s.Discharge_ID",
        (patient_id, *days), paging.page, paging.page_size)


@router.get("/diseases", response_model=list[Disease])
def list_diseases(db: DatabaseDep):
    """One entry for each disease, which can have several codes."""
    return db.fetch_all(
        """
        SELECT MIN(s.Disease_ID) AS disease_id, s.Disease_Name AS name,
               LEFT(MIN(s.ICD10_Code), 3) AS code
        FROM diseases s WHERE s.Status = 'Active'
        GROUP BY s.Disease_Name ORDER BY s.Disease_Name
        """)


# ------------------------------------------------------------
# Diagnoses and prescriptions
# ------------------------------------------------------------

@router.post("/patients/{patient_id}/diagnoses", response_model=Created,
             status_code=201)
def add_diagnosis(patient_id: PatientIdDep, body: NewDiagnosis,
                  doctor: RiskReviewerDep, db: DatabaseDep, audit: AuditDep):
    if not db.fetch_one("SELECT s.Disease_ID FROM diseases s "
                        "WHERE s.Disease_ID = %s", (str(body.disease_id),)):
        raise HTTPException(422, "There is no such disease.")
    diagnosis_id = str(uuid4())
    with db.transaction() as cursor:
        cursor.execute(
            """
            INSERT INTO diagnoses (
                Diagnosis_ID, Patient_ID, Doctor_ID, Disease_ID,
                Diagnosis_Number, Diagnosis_Date, Clinical_Notes, Severity,
                Diagnosis_Status, Diagnosis_Method, Created_By
            ) VALUES (%s, %s, %s, %s, %s, NOW(), %s, %s, %s, %s, %s)
            """,
            (diagnosis_id, patient_id, doctor.doctor_id,
             str(body.disease_id), new_number("DX", diagnosis_id),
             body.notes, body.severity, body.status, body.method,
             doctor.username[:50]))
        audit.record("INSERT", "Diagnoses", "Added a diagnosis", doctor,
                     table="diagnoses", record_id=diagnosis_id,
                     cursor=cursor)
    return {"id": diagnosis_id}


def own_record(db, table: str, key: str, record_id: str,
               doctor: CurrentUser, audit) -> dict:
    """A record of one of the doctor's own patients, or 404."""
    mine, params = own_patients(doctor)
    row = db.fetch_one(
        f"SELECT r.Patient_ID AS patient_id FROM {table} r "
        f"WHERE r.{key} = %s AND {not_deleted('r')} AND r.Patient_ID IN "
        f"(SELECT mine.Patient_ID FROM ({mine}) mine)",
        (record_id, *params))
    if not row:
        audit.record("UPDATE", "Care", "Record refused", doctor,
                     table=table, record_id=record_id, success=False)
        raise HTTPException(404, "Record not found.")
    return row


@router.patch("/diagnoses/{diagnosis_id}", response_model=Created)
def change_diagnosis(diagnosis_id: UUID, body: DiagnosisStatus,
                     doctor: RiskReviewerDep, db: DatabaseDep,
                     audit: AuditDep):
    record_id = str(diagnosis_id)
    own_record(db, "diagnoses", "Diagnosis_ID", record_id, doctor, audit)
    with db.transaction() as cursor:
        cursor.execute(
            "UPDATE diagnoses SET Diagnosis_Status = %s, Updated_By = %s, "
            "Record_Version = Record_Version + 1 WHERE Diagnosis_ID = %s",
            (body.status, doctor.username[:50], record_id))
        audit.record("UPDATE", "Diagnoses",
                     f"Set diagnosis status to {body.status}", doctor,
                     table="diagnoses", record_id=record_id, cursor=cursor)
    return {"id": record_id}


@router.post("/patients/{patient_id}/prescriptions", response_model=Created,
             status_code=201)
def add_prescription(patient_id: PatientIdDep, body: NewPrescription,
                     doctor: RiskReviewerDep, db: DatabaseDep,
                     audit: AuditDep):
    if not db.fetch_one(
        "SELECT g.Diagnosis_ID FROM diagnoses g WHERE g.Diagnosis_ID = %s "
        f"AND g.Patient_ID = %s AND {not_deleted('g')}",
        (str(body.diagnosis_id), patient_id),
    ):
        raise HTTPException(422, "Choose a diagnosis of this patient.")
    ids = [str(m.medication_id) for m in body.medications]
    known = db.fetch_all(
        "SELECT m.Medication_ID AS id FROM medications m "
        f"WHERE m.Medication_ID IN ({', '.join(['%s'] * len(ids))}) "
        f"AND {not_deleted('m')}", tuple(ids))
    if len(known) != len(ids):
        raise HTTPException(422, "There is no such medicine.")

    prescription_id = str(uuid4())
    with db.transaction() as cursor:
        cursor.execute(
            """
            INSERT INTO prescriptions (
                Prescription_ID, Diagnosis_ID, Patient_ID, Doctor_ID,
                Prescription_Number, Prescription_Date, Prescription_Type,
                Advice, Created_By
            ) VALUES (%s, %s, %s, %s, %s, NOW(), 'OPD', %s, %s)
            """,
            (prescription_id, str(body.diagnosis_id), patient_id,
             doctor.doctor_id, new_number("RX", prescription_id),
             body.advice, doctor.username[:50]))
        cursor.executemany(
            """
            INSERT INTO prescription_medications (
                Prescription_ID, Medication_ID, Dosage, Frequency,
                Duration_Days, Route, Medication_Status
            ) VALUES (%s, %s, %s, %s, %s, %s, 'Active')
            """,
            [(prescription_id, str(m.medication_id), m.dosage, m.frequency,
              m.duration_days, m.route) for m in body.medications])
        tell_patient(cursor, patient_id, doctor, "Prescription",
                     "New prescription",
                     f"Dr. {doctor.full_name} prescribed a medicine for you.",
                     "/record?tab=prescriptions", prescription_id)
        audit.record("INSERT", "Prescriptions", "Added a prescription",
                     doctor, table="prescriptions",
                     record_id=prescription_id, cursor=cursor)
    return {"id": prescription_id}


@router.patch("/prescriptions/{prescription_id}", response_model=Created)
def change_prescription(prescription_id: UUID, body: PrescriptionStatus,
                        doctor: RiskReviewerDep, db: DatabaseDep,
                        audit: AuditDep):
    record_id = str(prescription_id)
    row = own_record(db, "prescriptions", "Prescription_ID", record_id,
                     doctor, audit)
    with db.transaction() as cursor:
        cursor.execute(
            "UPDATE prescriptions SET Prescription_Status = %s, "
            "Updated_By = %s, Record_Version = Record_Version + 1 "
            "WHERE Prescription_ID = %s",
            (body.status, doctor.username[:50], record_id))
        tell_patient(cursor, row["patient_id"], doctor, "Prescription",
                     "Prescription changed",
                     f"Dr. {doctor.full_name} set a prescription to "
                     f"{body.status}.",
                     "/record?tab=prescriptions", record_id)
        audit.record("UPDATE", "Prescriptions",
                     f"Set prescription status to {body.status}", doctor,
                     table="prescriptions", record_id=record_id,
                     cursor=cursor)
    return {"id": record_id}


# ------------------------------------------------------------
# Notes and follow-ups
# ------------------------------------------------------------

@router.get("/patients/{patient_id}/notes", response_model=Page[Note])
def list_notes(patient_id: PatientIdDep, user: PatientViewerDep,
               db: DatabaseDep, paging: PageDep):
    """Notes written in this system, not the generated example notes.

    For doctors and nurses only; a patient does not see them.
    """
    return db.fetch_page(
        """
        n.Clinical_Note_ID AS note_id, n.Note_Type AS note_type,
        n.Clinical_Note AS text, n.Created_At AS written_at,
        CONCAT(doc.First_Name, ' ', doc.Last_Name) AS doctor_name
        """,
        "clinical_notes n JOIN doctors doc ON doc.Doctor_ID = n.Doctor_ID "
        "WHERE n.Patient_ID = %s AND n.Data_Source = 'Hospital_Records' "
        f"AND {not_deleted('n')}",
        "n.Created_At DESC, n.Clinical_Note_ID",
        (patient_id,), paging.page, paging.page_size)


@router.post("/patients/{patient_id}/notes", response_model=Created,
             status_code=201)
def add_note(patient_id: PatientIdDep, body: NewNote,
             doctor: RiskReviewerDep, db: DatabaseDep, audit: AuditDep):
    note_id = str(uuid4())
    with db.transaction() as cursor:
        cursor.execute(
            """
            INSERT INTO clinical_notes (
                Clinical_Note_ID, Patient_ID, Doctor_ID, Note_Number,
                Note_Type, Clinical_Note, Confidential, Note_Status,
                AI_Risk_Level, Data_Source, Created_By
            ) VALUES (%s, %s, %s, %s, %s, %s, 1, 'Approved', NULL,
                      'Hospital_Records', %s)
            """,
            (note_id, patient_id, doctor.doctor_id,
             new_number("NT", note_id), body.note_type, body.text,
             doctor.username[:50]))
        audit.record("INSERT", "Notes", "Added a clinical note", doctor,
                     table="clinical_notes", record_id=note_id,
                     cursor=cursor)
    return {"id": note_id}


@router.patch("/follow-ups/{followup_id}", response_model=Created)
def finish_follow_up(followup_id: UUID, body: FollowUpOutcome,
                     doctor: RiskReviewerDep, db: DatabaseDep,
                     audit: AuditDep):
    """Record what came of a planned follow-up, once."""
    record_id = str(followup_id)
    own_record(db, "patient_care_followup_map", "Care_Followup_Map_ID",
               record_id, doctor, audit)
    with db.transaction() as cursor:
        cursor.execute(
            "UPDATE patient_care_followup_map SET Followup_Status = %s, "
            "Outcome = %s, Symptoms_Status = %s, Updated_By = %s, "
            "Record_Version = Record_Version + 1 "
            "WHERE Care_Followup_Map_ID = %s "
            "AND Followup_Status = 'Scheduled'",
            (body.status, body.outcome, body.symptoms,
             doctor.username[:50], record_id))
        if cursor.rowcount != 1:
            raise HTTPException(409, "This follow-up is already finished.")
        audit.record("UPDATE", "Follow-ups",
                     f"Set follow-up to {body.status}", doctor,
                     table="patient_care_followup_map", record_id=record_id,
                     cursor=cursor)
    return {"id": record_id}
