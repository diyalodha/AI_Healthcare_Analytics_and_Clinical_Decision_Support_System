"""
Prepare the database for the admin, doctor and patient portals.

Run once from the project root:
    .venv\\Scripts\\python.exe -m backend.setup_portals

It asks for the MySQL root password, then:
    1. adds the column Patient_ID and the user type "Patient" to the users
       table, so that a login can belong to a patient
    2. adds the role "Patient", which may not open other people's records
    3. lets the API account add appointments, notifications, diagnoses,
       prescriptions, clinical notes and recommendations, and change only
       the columns listed below. It can read which beds are occupied, and
       allergies, vaccinations, discharge summaries and insurance. It
       cannot delete anything.

No existing record is changed. It is safe to run again.
"""

import getpass
import sys

import mysql.connector

from .setup_login import API_ACCOUNT, DATABASE


SIGNED = "Updated_By, Record_Version"
# Everything else in these tables stays as it was written.
GRANTS = (
    "SELECT, INSERT, UPDATE (Appointment_Date, Appointment_Time, Status, "
    f"Appointment_Notes, {SIGNED}) ON appointments",
    "SELECT, INSERT, UPDATE (Is_Read, Read_Time, Read_By, "
    "Notification_Status, Updated_By) ON notifications",
    f"INSERT, UPDATE (Diagnosis_Status, {SIGNED}) ON diagnoses",
    f"INSERT, UPDATE (Prescription_Status, {SIGNED}) ON prescriptions",
    "INSERT ON prescription_medications",
    f"UPDATE (Followup_Status, Outcome, Symptoms_Status, {SIGNED}) "
    "ON patient_care_followup_map",
    "SELECT ON beds", "SELECT ON patient_allergies",
    "SELECT ON vaccination_history", "SELECT ON discharge_summary",
    "SELECT ON insurance_providers", "SELECT ON patient_insurance_map",
    "SELECT, INSERT ON clinical_notes",
    "SELECT, INSERT ON clinical_decision_recommendations",
    "UPDATE (Department_ID, Availability_Status, Status, "
    f"{SIGNED}) ON doctors",
)
PATIENT_ROLE = ("Patient", "Views only their own health record")


def prepare(connection) -> None:
    cursor = connection.cursor()

    def count(sql, params=()):
        cursor.execute(sql, params)
        return cursor.fetchone()[0]

    if count("SELECT COUNT(*) FROM information_schema.COLUMNS "
             "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' "
             "AND COLUMN_NAME = 'Patient_ID'"):
        print("1. Patient link in users: already present")
    else:
        # One statement, so it is either done completely or not at all.
        cursor.execute(
            """
            ALTER TABLE users
                MODIFY User_Type ENUM(
                    'Doctor', 'Admin', 'Nurse', 'Receptionist',
                    'Lab Technician', 'Pharmacist', 'Researcher',
                    'Data Analyst', 'AI_System', 'Patient')
                    COLLATE utf8mb4_unicode_ci DEFAULT 'Doctor',
                ADD COLUMN Patient_ID CHAR(36)
                    COLLATE utf8mb4_unicode_ci DEFAULT NULL
                    AFTER Doctor_ID,
                ADD UNIQUE KEY uq_user_patient (Patient_ID),
                ADD CONSTRAINT fk_user_patient FOREIGN KEY (Patient_ID)
                    REFERENCES patients (Patient_ID)
                    ON DELETE SET NULL ON UPDATE CASCADE
            """)
        print("1. Patient link in users: added")

    if count("SELECT COUNT(*) FROM roles WHERE Role_Name = %s",
             PATIENT_ROLE[:1]):
        print("2. Patient role: already present")
    else:
        # All rights keep their default, which is "no".
        cursor.execute(
            "INSERT INTO roles (Role_Name, Role_Description, Created_By) "
            "VALUES (%s, %s, 'setup')", PATIENT_ROLE)
        connection.commit()
        print("2. Patient role: added")

    for grant in GRANTS:
        cursor.execute(f"GRANT {grant} TO {API_ACCOUNT}")
    print("3. API account permissions: set")


def main() -> int:
    connection = None
    try:
        connection = mysql.connector.connect(
            host="localhost", user="root", database=DATABASE,
            password=getpass.getpass("MySQL root password (hidden): "),
        )
        prepare(connection)
    except mysql.connector.Error as error:
        print(f"STOPPED: {error}\nFix the cause and run this again.")
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nCANCELLED.")
        return 1
    finally:
        if connection and connection.is_connected():
            connection.rollback()
            connection.close()

    print("\nThe portals are ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
