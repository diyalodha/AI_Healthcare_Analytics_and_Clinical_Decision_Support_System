"""Patient and patient-record APIs (read-only)."""

from collections import defaultdict
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query

from ..auth import AuditDep, PatientViewerDep
from ..database import Database
from ..dependencies import (
    DatabaseDep, DateRange, DateRangeDep, PageDep, PageParams, PatientIdDep,
    not_deleted, order_by, own_patients, has_name,
)
from ..schemas import (
    Admission, Diagnosis, LabResult, Page, PatientDetail, PatientSummary,
    Prescription, VitalSigns,
)


router = APIRouter(prefix="/patients", tags=["Patients"])

SUMMARY_COLUMNS = """
    p.Patient_ID AS patient_id, p.First_Name AS first_name,
    p.Last_Name AS last_name, p.Date_of_Birth AS date_of_birth,
    p.Gender AS gender, p.Blood_Group AS blood_group, p.City AS city,
    p.Risk_Category AS risk_category, p.Status AS status
"""

DETAIL_COLUMNS = SUMMARY_COLUMNS + """,
    p.Middle_Name AS middle_name, p.Height_cm AS height_cm,
    p.Weight_kg AS weight_kg, p.BMI AS bmi, p.State AS state,
    p.Marital_Status AS marital_status, p.Occupation AS occupation,
    p.Smoking_Status AS smoking_status,
    p.Alcohol_Consumption AS alcohol_consumption,
    p.Physical_Activity AS physical_activity,
    p.Family_History AS family_history,
    p.Known_Allergies AS known_allergies,
    p.Registration_Date AS registration_date,
    p.Last_Visit_Date AS last_visit_date,
    p.Latest_Health_Score AS latest_health_score
"""

DOCTOR_NAME = "CONCAT(doc.First_Name, ' ', doc.Last_Name) AS doctor_name"

# Without this, MySQL may walk a multi-million-row date index to avoid
# sorting the few records that belong to one patient.
PATIENT_HINT = (
    "/*+ SET_VAR(optimizer_switch = 'prefer_ordering_index=off') */"
)


def patient_page(
    db: Database, patient_id: str, paging: PageParams, dates: DateRange,
    columns: str, table: str, joins: str, date_column: str, key: str,
) -> dict:
    """Return one patient's records from a table, newest first."""
    in_range, params = dates.where(f"r.{date_column}")
    return db.fetch_page(
        columns,
        f"{table} r {joins} WHERE r.Patient_ID = %s "
        f"AND {not_deleted('r')}{in_range}",
        f"r.{date_column} DESC, r.{key}",
        (patient_id, *params), paging.page, paging.page_size, PATIENT_HINT,
    )


@router.get("", response_model=Page[PatientSummary])
def list_patients(
    user: PatientViewerDep,
    audit: AuditDep,
    db: DatabaseDep,
    paging: PageDep,
    search: Annotated[
        str | None,
        Query(min_length=2, max_length=100,
              description="Start of the first name, last name or both"),
    ] = None,
    age: Annotated[int | None, Query(ge=0, le=120)] = None,
    gender: Literal["Male", "Female", "Other"] | None = None,
    risk_category: (
        Literal["Low", "Medium", "High", "Critical"] | None
    ) = None,
    status: Literal["Active", "Inactive", "Deceased"] | None = None,
    sort: Literal["name", "-name", "born", "-born", "city", "-city"] = "name",
):
    """Nurses see all patients; doctors see their own."""
    source, params = "patients p", []
    if not user.sees_all_patients:
        mine, params = own_patients(user)
        source += f" JOIN ({mine}) mine ON mine.Patient_ID = p.Patient_ID"

    conditions = [not_deleted("p")]
    if search:
        condition, names = has_name("p", search)
        conditions.append(condition)
        params += names
    if age is not None:
        conditions.append(
            "TIMESTAMPDIFF(YEAR, p.Date_of_Birth, CURDATE()) = %s")
        params.append(age)
    for column, value in (
        ("Gender", gender),
        ("Risk_Category", risk_category),
        ("Status", status),
    ):
        if value:
            conditions.append(f"p.{column} = %s")
            params.append(value)

    audit.record("VIEW", "Patients", "Listed patients", user,
                 table="patients")
    return db.fetch_page(
        SUMMARY_COLUMNS,
        f"{source} WHERE {' AND '.join(conditions)}",
        order_by(sort, {"name": "p.Last_Name, p.First_Name",
                        "born": "p.Date_of_Birth", "city": "p.City"},
                 "p.Patient_ID"),
        tuple(params), paging.page, paging.page_size,
    )


@router.get("/{patient_id}", response_model=PatientDetail)
def get_patient(patient_id: PatientIdDep, db: DatabaseDep):
    patient = db.fetch_one(
        f"SELECT {DETAIL_COLUMNS} FROM patients p WHERE p.Patient_ID = %s",
        (patient_id,),
    )
    if not patient:
        raise HTTPException(404, "Patient not found.")
    return patient


@router.get("/{patient_id}/admissions", response_model=Page[Admission])
def list_admissions(patient_id: PatientIdDep, db: DatabaseDep,
                    paging: PageDep, dates: DateRangeDep):
    return patient_page(
        db, patient_id, paging, dates,
        f"""
        r.Admission_ID AS admission_id,
        r.Admission_Number AS admission_number,
        r.Admission_Date AS admission_date,
        r.Actual_Discharge_Date AS actual_discharge_date,
        r.Admission_Type AS admission_type,
        r.Current_Status AS current_status,
        r.Length_of_Stay AS length_of_stay,
        r.Room_Number AS room_number,
        r.Is_ICU_Admission AS is_icu_admission,
        dep.Department_Name AS department_name,
        r.Admitting_Doctor_ID AS doctor_id, {DOCTOR_NAME}
        """,
        "admissions",
        """
        JOIN departments dep ON dep.Department_ID = r.Department_ID
        JOIN doctors doc ON doc.Doctor_ID = r.Admitting_Doctor_ID
        """,
        "Admission_Date", "Admission_ID",
    )


@router.get("/{patient_id}/diagnoses", response_model=Page[Diagnosis])
def list_diagnoses(patient_id: PatientIdDep, db: DatabaseDep,
                   paging: PageDep, dates: DateRangeDep):
    return patient_page(
        db, patient_id, paging, dates,
        f"""
        r.Diagnosis_ID AS diagnosis_id,
        r.Diagnosis_Number AS diagnosis_number,
        r.Diagnosis_Date AS diagnosis_date,
        r.Disease_ID AS disease_id, dis.Disease_Name AS disease_name,
        dis.ICD10_Code AS icd10_code, r.Severity AS severity,
        r.Diagnosis_Status AS diagnosis_status,
        r.Admission_ID AS admission_id,
        r.Doctor_ID AS doctor_id, {DOCTOR_NAME}
        """,
        "diagnoses",
        """
        JOIN diseases dis ON dis.Disease_ID = r.Disease_ID
        JOIN doctors doc ON doc.Doctor_ID = r.Doctor_ID
        """,
        "Diagnosis_Date", "Diagnosis_ID",
    )


@router.get("/{patient_id}/prescriptions", response_model=Page[Prescription])
def list_prescriptions(patient_id: PatientIdDep, db: DatabaseDep,
                       paging: PageDep, dates: DateRangeDep):
    """Prescriptions with their medicines.

    Medicines and dosages are random synthetic data, not clinical advice.
    """
    result = patient_page(
        db, patient_id, paging, dates,
        f"""
        r.Prescription_ID AS prescription_id,
        r.Prescription_Number AS prescription_number,
        r.Prescription_Date AS prescription_date,
        r.Prescription_Type AS prescription_type,
        r.Prescription_Status AS prescription_status,
        r.Diagnosis_ID AS diagnosis_id, dis.Disease_Name AS disease_name,
        r.Admission_ID AS admission_id,
        r.Doctor_ID AS doctor_id, {DOCTOR_NAME}
        """,
        "prescriptions",
        """
        JOIN diagnoses dia ON dia.Diagnosis_ID = r.Diagnosis_ID
        JOIN diseases dis ON dis.Disease_ID = dia.Disease_ID
        JOIN doctors doc ON doc.Doctor_ID = r.Doctor_ID
        """,
        "Prescription_Date", "Prescription_ID",
    )

    medications = defaultdict(list)
    ids = tuple(row["prescription_id"] for row in result["items"])
    if ids:
        placeholders = ", ".join(["%s"] * len(ids))
        for row in db.fetch_all(
            f"""
            SELECT pm.Prescription_ID AS prescription_id,
                   pm.Medication_ID AS medication_id,
                   med.Medication_Name AS medication_name,
                   pm.Dosage AS dosage, pm.Frequency AS frequency,
                   pm.Duration_Days AS duration_days, pm.Route AS route,
                   pm.Medication_Status AS medication_status
            FROM prescription_medications pm
            JOIN medications med ON med.Medication_ID = pm.Medication_ID
            WHERE pm.Prescription_ID IN ({placeholders})
            ORDER BY med.Medication_Name
            """,
            ids,
        ):
            medications[row["prescription_id"]].append(row)

    for row in result["items"]:
        row["medications"] = medications[row["prescription_id"]]
    return result


@router.get("/{patient_id}/lab-results", response_model=Page[LabResult])
def list_lab_results(patient_id: PatientIdDep, db: DatabaseDep,
                     paging: PageDep, dates: DateRangeDep):
    return patient_page(
        db, patient_id, paging, dates,
        """
        r.Lab_Result_ID AS lab_result_id, r.Test_Date AS test_date,
        r.Result_Date AS result_date, test.Test_Name AS test_name,
        r.Result_Value AS result_value,
        r.Numeric_Result_Value AS numeric_result_value, r.Unit AS unit,
        r.Reference_Min_Value AS reference_min_value,
        r.Reference_Max_Value AS reference_max_value,
        r.Result_Status AS result_status, r.Abnormal_Flag AS abnormal_flag,
        r.Admission_ID AS admission_id
        """,
        "lab_results",
        "JOIN lab_tests test ON test.Lab_Test_ID = r.Lab_Test_ID",
        "Test_Date", "Lab_Result_ID",
    )


@router.get("/{patient_id}/vital-signs", response_model=Page[VitalSigns])
def list_vital_signs(patient_id: PatientIdDep, db: DatabaseDep,
                     paging: PageDep, dates: DateRangeDep):
    return patient_page(
        db, patient_id, paging, dates,
        """
        r.Vital_Record_ID AS vital_record_id,
        r.Recorded_DateTime AS recorded_datetime,
        r.Temperature_C AS temperature_c,
        r.Heart_Rate_BPM AS heart_rate_bpm,
        r.Respiratory_Rate AS respiratory_rate,
        r.Oxygen_Saturation AS oxygen_saturation,
        r.Blood_Pressure_Systolic AS blood_pressure_systolic,
        r.Blood_Pressure_Diastolic AS blood_pressure_diastolic,
        r.Blood_Glucose AS blood_glucose, r.BMI AS bmi,
        r.Pain_Score AS pain_score,
        r.Early_Warning_Score AS early_warning_score,
        r.Abnormal_Flag AS abnormal_flag
        """,
        "vital_signs", "",
        "Recorded_DateTime", "Vital_Record_ID",
    )
