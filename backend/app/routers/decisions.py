"""The AI Decision Support Centre: history and guideline suggestions."""

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException

from ..auth import AuditDep, RiskReviewerDep, risk_viewer
from ..dependencies import (
    DatabaseDep, PageDep, PatientIdDep, lock, not_deleted,
)
from ..guidelines import Facts, fitting
from ..notify import tell_patient
from ..schemas import (
    Created, Page, PredictionRun, ReviewedResult, Suggestion,
    SuggestionDecision,
)
from .care import new_number
from .risks import (
    BY_CODE, ESTIMATE, READMISSION, current_risks, from_model,
)


router = APIRouter(tags=["Clinical decision support"])
CAN_VIEW = [Depends(risk_viewer)]


@router.get("/risk-feedback", response_model=Page[ReviewedResult])
def my_reviews(user: RiskReviewerDep, db: DatabaseDep, paging: PageDep):
    """What the doctor answered to estimates, newest first."""
    return db.fetch_page(
        f"""
        f.Reviewed_On AS reviewed_at, f.Patient_ID AS patient_id,
        CONCAT(p.First_Name, ' ', p.Last_Name) AS patient_name,
        COALESCE(f.Predicted_Disease, '{READMISSION}') AS name,
        f.Predicted_Result AS result,
        CASE f.Feedback_Category WHEN 'Accurate' THEN 'Approved'
             WHEN 'Incorrect' THEN 'Rejected' ELSE 'Modified' END AS decision,
        f.Doctor_Recommendation AS doctor_level,
        f.Feedback_Comments AS comments
        """,
        "ai_feedback f JOIN patients p ON p.Patient_ID = f.Patient_ID "
        "WHERE f.Doctor_ID = %s AND f.Reviewed_On IS NOT NULL",
        "f.Reviewed_On DESC, f.AI_Feedback_ID",
        (user.doctor_id,), paging.page, paging.page_size)


@router.get("/patients/{patient_id}/prediction-history",
            response_model=list[PredictionRun], dependencies=CAN_VIEW)
def prediction_history(patient_id: PatientIdDep, db: DatabaseDep):
    """Every time a trained model scored the patient, newest first."""
    rows = db.fetch_all(
        f"""
        SELECT s.Prediction_Date AS estimated_at,
               CONCAT(s.Model_Name, '_', s.Model_Version) AS model,
               s.Is_Active AS is_current, s.Prediction_Type AS type,
               s.Prediction_Score AS risk_percent, s.Risk_Level AS level,
               m.Prediction_Result AS result
        FROM prediction_sessions s
        JOIN patient_prediction_sessions_map m
          ON m.Prediction_Session_ID = s.Prediction_Session_ID
        WHERE s.Patient_ID = %s AND s.Created_By = 'ML_MODEL'
          AND {not_deleted('s')}
        ORDER BY s.Prediction_Date DESC, s.Prediction_Session_ID
        """, (patient_id,))
    for row in rows:
        if row["type"] == "Readmission Risk":
            row["estimates"] = [{"name": READMISSION, **row}]
            continue
        found = (ESTIMATE.fullmatch(entry)
                 for entry in row["result"].split("; "))
        row["estimates"] = [
            {"name": match[1], "risk_percent": match[2], "level": match[3]}
            for match in found if match]
    return rows


def patient_facts(db, patient_id: str) -> Facts:
    person = db.fetch_one(
        """
        SELECT TIMESTAMPDIFF(YEAR, p.Date_of_Birth, CURDATE()) AS age,
               p.BMI AS bmi, p.Smoking_Status AS smoking
        FROM patients p WHERE p.Patient_ID = %s
        """, (patient_id,))
    codes = {row["code"] for row in db.fetch_all(
        "SELECT DISTINCT LEFT(dis.ICD10_Code, 3) AS code FROM diagnoses d "
        "JOIN diseases dis ON dis.Disease_ID = d.Disease_ID "
        f"WHERE d.Patient_ID = %s AND {not_deleted('d')} "
        # The same rule as the models use.
        "AND d.Diagnosis_Status IN ('Confirmed', 'Resolved')",
        (patient_id,))}
    risks = current_risks(db, patient_id)
    levels = {
        e["risk"]: e.get("doctor_level") or e["level"]
        for group in (risks["diseases"], risks["readmission"]) if group
        for e in group["estimates"] if e.get("review_status") != "Rejected"}
    return Facts(
        age=person["age"], bmi=person["bmi"] and float(person["bmi"]),
        smokes=person["smoking"] == "Current",
        recorded=frozenset(BY_CODE[c] for c in codes & set(BY_CODE))
        | ({"diabetes"} if "E10" in codes else set()),
        levels={risk: level for risk, level in levels.items()
                if level != "Low"})


def sessions(db, patient_id: str) -> dict[str, str]:
    """The current prediction session of each kind."""
    return {row["type"]: row["id"] for row in db.fetch_all(
        "SELECT s.Prediction_Type AS type, s.Prediction_Session_ID AS id "
        f"FROM prediction_sessions s WHERE s.Patient_ID = %s "
        f"AND {from_model('s')} ORDER BY s.Prediction_Date",
        (patient_id,))}


def session_for(rule, found: dict[str, str]) -> str | None:
    if rule.risk == "readmission":
        return found.get("Readmission Risk")
    return found.get("Disease Risk") or found.get("Readmission Risk")


# Only what doctors decided here, never the generated examples.
DECIDED = """
    FROM clinical_decision_recommendations c
    LEFT JOIN doctors doc ON doc.Doctor_ID = c.Doctor_ID
    WHERE c.Patient_ID = %s AND c.Data_Source = 'Hospital_Records'
      AND c.Model_Name = 'Guideline'
"""


@router.get("/patients/{patient_id}/suggestions",
            response_model=list[Suggestion], dependencies=CAN_VIEW)
def list_suggestions(patient_id: PatientIdDep, db: DatabaseDep):
    """Next steps from published guidelines, and what the doctor decided."""
    found = sessions(db, patient_id)
    if not found:
        return []
    decided = {(row["session_id"], row["key"]): row for row in db.fetch_all(
        f"""
        SELECT c.Prediction_Session_ID AS session_id,
               c.Model_Version AS `key`,
               IF(c.Doctor_Approval_Status = 'Approved', 'Accepted',
                  c.Doctor_Approval_Status) AS status,
               c.Recommended_Action AS action, c.Doctor_Feedback AS comments,
               c.Reviewed_Date AS decided_at,
               CONCAT(doc.First_Name, ' ', doc.Last_Name) AS doctor_name
        {DECIDED}
        """, (patient_id,))}
    answer = []
    for rule in fitting(patient_facts(db, patient_id)):
        row = decided.get((session_for(rule, found), rule.key), {})
        answer.append({
            "key": rule.key, "risk": rule.risk, "kind": rule.kind,
            "action": rule.action, "reason": rule.reason,
            "source": rule.source, "url": rule.url,
            "status": row.get("status", "Open"),
            "doctor_action": (row["action"]
                              if row.get("status") == "Modified" else None),
            "comments": row.get("comments"),
            "decided_at": row.get("decided_at"),
            "doctor_name": row.get("doctor_name")})
    return answer


@router.post("/patients/{patient_id}/suggestions/{key}",
             response_model=Created, status_code=201)
def decide_suggestion(patient_id: PatientIdDep, key: str,
                      body: SuggestionDecision, doctor: RiskReviewerDep,
                      db: DatabaseDep, audit: AuditDep):
    """Accept, change or reject a suggestion once."""
    rule = next((r for r in fitting(patient_facts(db, patient_id))
                 if r.key == key), None)
    session = rule and session_for(rule, sessions(db, patient_id))
    if not session:
        raise HTTPException(404, "This suggestion does not apply.")
    record_id = str(uuid4())
    with db.transaction() as cursor:
        lock(cursor, f"suggest-{patient_id}")
        cursor.execute(
            f"SELECT c.Recommendation_ID AS id {DECIDED} "
            "AND c.Prediction_Session_ID = %s AND c.Model_Version = %s",
            (patient_id, session, key))
        if cursor.fetchall():
            raise HTTPException(409, "This was already decided.")
        cursor.execute(
            """
            INSERT INTO clinical_decision_recommendations (
                Recommendation_ID, Patient_ID, Prediction_Session_ID,
                Doctor_ID, Recommendation_Number, Recommendation_Type,
                Recommended_Action, Clinical_Reason, Recommendation_Status,
                Model_Name, Model_Version, AI_Risk_Level,
                Doctor_Approval_Status, Doctor_Feedback, Reviewed_Date,
                Data_Source, Created_By
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Guideline', %s,
                      NULL, %s, %s, NOW(), 'Hospital_Records', %s)
            """,
            (record_id, patient_id, session, doctor.doctor_id,
             new_number("CR", record_id), rule.kind,
             body.action or rule.action, f"{rule.reason} {rule.source}",
             "Rejected" if body.decision == "Rejected" else "Accepted", key,
             "Approved" if body.decision == "Accepted" else body.decision,
             body.comments, doctor.username[:50]))
        if body.decision != "Rejected":
            tell_patient(cursor, patient_id, doctor, "General",
                         "New next step",
                         f"Dr. {doctor.full_name} added a next step for "
                         "your health.", "/insights", record_id)
        audit.record("INSERT", "Risks",
                     f"{body.decision} the suggestion {key}", doctor,
                     table="clinical_decision_recommendations",
                     record_id=record_id, cursor=cursor)
    return {"id": record_id}
