"""
Prepare the database for clinical decision support.

Run once from the project root:
    .venv\\Scripts\\python.exe -m backend.setup_decision_support

It asks for the MySQL root password, then:
    1. lets the Nurse role view risk estimates (not review them)
    2. copies the risk level of each readmission prediction into its
       mapping row, where the first version of the scoring script left
       the default "Low"
    3. lets the API account read predictions, save reviews and add
       follow-ups. It cannot change the predictions themselves.

It is safe to run again. No table structure is changed, and nothing is
deleted.
"""

import getpass
import sys

import mysql.connector

from .setup_login import API_ACCOUNT, DATABASE


# Only these columns can be changed by a review.
SIGNED = "Updated_By, Record_Version"
XAI = ("Doctor_Approval_Status, Doctor_Feedback, Reviewed_By_Doctor, "
       "Doctor_Name")
GRANTS = (
    "SELECT ON prediction_sessions",
    "SELECT, UPDATE (Doctor_Review_Status, Doctor_Comments, "
    f"{SIGNED}) ON disease_risk_predictions",
    f"SELECT, UPDATE ({XAI}, {SIGNED}) ON explainable_ai_results",
    f"SELECT, UPDATE ({XAI}, Review_Date, {SIGNED}) "
    "ON patient_explainable_ai_results_map",
    "SELECT, UPDATE (Doctor_ID, Doctor_Reviewed, Doctor_Feedback, "
    f"Review_Date, Prediction_Status, {SIGNED}) "
    "ON patient_prediction_sessions_map",
    "SELECT, INSERT ON ai_feedback",
    "SELECT, INSERT ON patient_care_followup_map",
)


def main() -> int:
    connection = None
    try:
        connection = mysql.connector.connect(
            host="localhost", user="root", database=DATABASE,
            password=getpass.getpass("MySQL root password (hidden): "),
        )
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE roles SET Can_View_AI_Predictions = 1, "
            "Updated_By = 'setup' WHERE Role_Name = 'Nurse' "
            "AND COALESCE(Can_View_AI_Predictions, 0) = 0")
        nurse = cursor.rowcount
        cursor.execute(
            """
            UPDATE patient_explainable_ai_results_map m
            JOIN prediction_sessions s
              ON s.Prediction_Session_ID = m.Prediction_Session_ID
            SET m.AI_Risk_Level = s.Risk_Level, m.Updated_By = 'setup'
            WHERE m.Created_By = 'ML_MODEL' AND s.Created_By = 'ML_MODEL'
              AND NOT m.AI_Risk_Level <=> s.Risk_Level
            """)
        levels = cursor.rowcount
        connection.commit()
        print("1. Nurse role: "
              + ("can now view risk estimates" if nurse
                 else "already allowed"))
        print(f"2. Readmission risk levels: {levels:,} mapping rows "
              "corrected")
        for grant in GRANTS:
            cursor.execute(f"GRANT {grant} TO {API_ACCOUNT}")
        print("3. API account permissions: set")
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

    print("\nClinical decision support is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
