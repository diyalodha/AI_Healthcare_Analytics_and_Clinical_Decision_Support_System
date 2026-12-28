"""Fills an empty test database with made-up patients.

Used only by run_all.py and by the Docker demo (docker_start.py), each on
its own MySQL server. Nothing here is real, and it is never used to train a
model or loaded into the project database. The same data is made every time.
"""

import getpass
import random
import sys
from datetime import date, datetime, timedelta
from unittest import mock
from uuid import NAMESPACE_URL, uuid5

from backend import (
    create_api_user, setup_decision_support, setup_login, setup_portals,
)
from backend.app.security import hash_password


# The doctor with the most patients, whom the browser tests log in as.
BUSY_DOCTOR = ("Asha", "Testdoctor")
FIRST_NAMES = ["Anita", "Arjun", "Fatima", "George", "Leela", "Omar",
               "Priya", "Ravi"]
LAST_NAMES = ["Bose", "Das", "Fernandes", "Iyer", "Khan", "Mehta", "Rao"]
DISEASES = {
    "I10": "Hypertension", "I25": "Coronary heart disease", "I63": "Stroke",
    "E10": "Type 1 diabetes", "E11": "Type 2 diabetes", "J44": "COPD",
    "J45": "Asthma", "N18": "Chronic kidney disease", "G40": "Epilepsy",
}
PATIENTS = 400


def new_id(*parts) -> str:
    return str(uuid5(NAMESPACE_URL, "test/" + "/".join(map(str, parts))))


def fill(connection) -> None:
    pick = random.Random(1)
    now = datetime.now().replace(microsecond=0)
    rows: dict[str, list[dict]] = {}

    def add(table: str, key: str, **values) -> str:
        found = rows.setdefault(table, [])
        found.append({key: new_id(table, len(found)), **values})
        return found[-1][key]

    def count(table: str) -> int:
        return len(rows.get(table, []))

    departments = [
        add("departments", "Department_ID", Department_Name=name,
            Department_Code=name[:4].upper(), Department_Type="Clinical",
            Is_24x7=name == "Emergency",
            Opening_Time="08:00", Closing_Time="20:00")
        for name in ("Medicine", "Surgery", "Emergency")]
    names = [BUSY_DOCTOR] + [
        (pick.choice(FIRST_NAMES), pick.choice(LAST_NAMES))
        for _ in range(11)]
    doctors = [
        add("doctors", "Doctor_ID", First_Name=first, Last_Name=last,
            Gender="Female", Medical_License_No=f"TEST-{number}",
            Qualification="MD", Specialization="General medicine",
            Department_ID=pick.choice(departments),
            Joining_Date=date(2015, 1, 1))
        for number, (first, last) in enumerate(names)]
    room = add("hospital_rooms", "Room_ID", Department_ID=departments[0],
               Room_Code="T1", Room_Number="1", Room_Type="General",
               Capacity=10)
    for number in range(10):
        add("beds", "Bed_ID", Room_ID=room, Bed_Number=str(number),
            Bed_Status="Occupied" if number < 7 else "Available")
    diseases = {
        code: add("diseases", "Disease_ID", Disease_Name=name,
                  ICD10_Code=f"{code}.9") for code, name in DISEASES.items()}
    medicine = add("medications", "Medication_ID", Medication_Code="T1",
                   Medication_Name="Testmedicine")
    test = add("lab_tests", "Lab_Test_ID", Test_Code="GLU",
               Test_Name="Blood glucose")
    insurer = add("insurance_providers", "Insurance_ID",
                  Provider_Code="T1", Provider_Name="Test Insurance",
                  Insurance_Type="Private")

    for number in range(PATIENTS):
        # One in three belongs to the busy doctor.
        doctor = doctors[0] if number % 3 == 0 else pick.choice(doctors[1:])
        # The first patients are old and ill, so there is much to review.
        years = 82 if number < 30 else pick.randint(1, 95)
        patient = add(
            "patients", "Patient_ID", First_Name=pick.choice(FIRST_NAMES),
            Last_Name=pick.choice(LAST_NAMES),
            Date_of_Birth=now.date() - timedelta(days=years * 366),
            Gender=pick.choice(["Female", "Male"]),
            Registration_Date=now.date(),
            BMI=None if number % 40 == 39 else round(pick.uniform(18, 42), 2),
            Smoking_Status=pick.choice(["Never", "Former", "Current"]),
            City="Testville", Phone=f"000-{number:04}",
            Emergency_Contact_Name="Test Relative",
            Emergency_Contact_Number="000-1111",
            Emergency_Contact_Relationship="Sister")
        if number % 4 == 0:
            add("patient_allergies", "Allergy_Record_ID", Patient_ID=patient,
                Allergy_Name="Penicillin", Allergy_Category="Drug",
                Allergy_Severity="Severe", Reaction="Rash")
        add("vaccination_history", "Vaccination_Record_ID",
            Patient_ID=patient, Vaccine_Name="Influenza vaccine",
            Vaccine_Category="Influenza", Dose_Number=1,
            Vaccination_Date=now.date() - timedelta(days=100))
        add("patient_insurance_map", "Patient_Insurance_ID",
            Patient_ID=patient, Insurance_ID=insurer,
            Policy_Number=f"TI{number}",
            Policy_Start_Date=now.date() - timedelta(days=100),
            Policy_End_Date=now.date() + timedelta(days=265))
        ill = 4 if number < 30 else pick.randint(0, 2)
        codes = pick.sample(list(DISEASES), ill if years >= 18 else 0)
        for code in codes:
            when = now - timedelta(days=pick.randint(30, 300))
            diagnosis = add(
                "diagnoses", "Diagnosis_ID", Patient_ID=patient,
                Doctor_ID=doctor, Disease_ID=diseases[code],
                Diagnosis_Number=f"TD{count('diagnoses')}",
                Diagnosis_Date=when, Diagnosis_Status="Confirmed")
            prescription = add(
                "prescriptions", "Prescription_ID", Diagnosis_ID=diagnosis,
                Patient_ID=patient, Doctor_ID=doctor,
                Prescription_Number=f"TP{count('prescriptions')}",
                Prescription_Date=when)
            # This table has no ID of its own.
            rows.setdefault("prescription_medications", []).append({
                "Prescription_ID": prescription, "Medication_ID": medicine,
                "Dosage": "5 mg", "Frequency": "Once daily",
                "Duration_Days": 10, "Route": "Oral",
                "Medication_Status": "Active"})
        # Several stays within a year give a higher readmission risk.
        for stay in range(number % 5 if {"E10", "E11"} & set(codes) else 0):
            start = now - timedelta(days=40 + 50 * stay)
            admission = add(
                "admissions", "Admission_ID", Patient_ID=patient,
                Department_ID=pick.choice(departments),
                Admitting_Doctor_ID=doctor,
                Admission_Number=f"TA{count('admissions')}",
                Admission_Date=start, Admission_Type="Emergency",
                Actual_Discharge_Date=(start + timedelta(days=9)).date(),
                Length_of_Stay=9, Current_Status="Discharged")
            add("discharge_summary", "Discharge_ID", Admission_ID=admission,
                Patient_ID=patient, Doctor_ID=doctor,
                Discharge_Number=f"TS{count('discharge_summary')}",
                Discharge_Date=(start + timedelta(days=9)).date(),
                Final_Diagnosis="Test diagnosis", Discharge_Status="Improved",
                AI_Recommendation="synthetic example")
        for back in range(3):
            when = now - timedelta(days=back * 30 + 1)
            add("lab_results", "Lab_Result_ID", Patient_ID=patient,
                Lab_Test_ID=test, Test_Date=when,
                Numeric_Result_Value=pick.randint(70, 180), Unit="mg/dL",
                Reference_Min_Value=70, Reference_Max_Value=120)
            add("vital_signs", "Vital_Record_ID", Patient_ID=patient,
                Recorded_DateTime=when, Heart_Rate_BPM=pick.randint(55, 110),
                Blood_Pressure_Systolic=pick.randint(105, 165),
                Blood_Pressure_Diastolic=pick.randint(60, 95))
        # Stand for the synthetic texts that must never be shown.
        add("clinical_notes", "Clinical_Note_ID", Patient_ID=patient,
            Doctor_ID=doctor, Note_Number=f"SYN-{number}",
            Note_Type="General", Clinical_Note="synthetic example")
        session = add(
            "prediction_sessions", "Prediction_Session_ID",
            Patient_ID=patient, Prediction_Number=f"SYN-{number}",
            Prediction_Type="Disease Risk", Model_Name="synthetic example")
        add("clinical_decision_recommendations", "Recommendation_ID",
            Patient_ID=patient, Prediction_Session_ID=session,
            Recommended_Action="synthetic example")
        add("explainable_ai_results", "XAI_Result_ID",
            Prediction_Session_ID=session, Patient_ID=patient,
            Prediction_Number=f"SYN-{number}",
            Explanation_Text="synthetic example")

    cursor = connection.cursor()
    for table, found in rows.items():
        columns = list(found[0])
        cursor.executemany(
            f"INSERT INTO {table} ({', '.join(columns)}) "
            f"VALUES ({', '.join(['%s'] * len(columns))})",
            [tuple(row[c] for c in columns) for row in found])
    connection.commit()


def prepare(connection, port: int, api_password: str, admin: str,
            admin_password: str) -> None:
    """Patients, accounts and estimates in an empty database.

    The server must be a temporary one whose root user has no password.
    """
    assert port != 3306
    fill(connection)

    # The same accounts, roles and permissions as in the project.
    account = setup_login.API_ACCOUNT
    cursor = connection.cursor()
    cursor.execute(f"CREATE USER {account} IDENTIFIED BY %s", (api_password,))
    for table in create_api_user.TABLES:
        cursor.execute(f"GRANT SELECT ON {table} TO {account}")
    for grant in setup_login.GRANTS:
        cursor.execute(f"GRANT {grant} TO {account}")
    cursor.executemany(
        "INSERT INTO roles (Role_Name, Role_Description, "
        "Can_View_Patient_Data, Can_View_AI_Predictions, "
        "Can_Approve_Recommendations, Can_Manage_Users) "
        "VALUES (%s, %s, %s, %s, %s, %s)", setup_login.ROLES)
    cursor.execute(
        "INSERT INTO users (Username, Password_Hash, Full_Name, User_Type, "
        "Role_Name, Password_Last_Changed) VALUES "
        "(%s, %s, 'Test Admin', 'Admin', 'Admin', UTC_TIMESTAMP())",
        (admin, hash_password(admin_password)))
    connection.commit()

    # Loaded here because it is slow and only needed now.
    from backend.ml import predict_patients
    with (mock.patch.object(getpass, "getpass", lambda *_: ""),
          mock.patch.object(sys, "argv", ["", "--apply", "--port",
                                          str(port)])):
        if predict_patients.main():
            raise SystemExit("STOPPED: the predictions were not saved.")
    setup_decision_support.prepare(connection)
    setup_portals.prepare(connection)
