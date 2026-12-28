"""Clinical decision support: risk estimates, reviews and follow-ups.

Only active results of the trained models are used (Created_By =
'ML_MODEL'), never the synthetic example predictions. A review records the
doctor's opinion of an estimate; it never adds or changes a diagnosis.
"""

import json
import logging
import re
from collections import Counter
from datetime import date
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import (
    AuditDep, CurrentUserDep, PatientViewerDep, RiskReviewerDep, risk_viewer,
)
from ..dependencies import (
    DatabaseDep, PageDep, PatientIdDep, not_deleted, own_patients,
)
from .. import people
from ..notify import tell_patient
from ..schemas import (
    DiseaseKey, Familiarity, FollowUp, NewFollowUp, Page, PatientRisks, Review,
    ReviewList, ReviewSaved, RiskEstimate, RiskKey, UpcomingFollowUp,
    WhatIf,
)


logger = logging.getLogger(__name__)
router = APIRouter(tags=["Clinical decision support"])
CAN_VIEW = [Depends(risk_viewer)]

# API name: ICD-10 code of the saved results, wording, name in the model.
DISEASES = {
    "hypertension": ("I10", "high blood pressure", "Hypertension"),
    "heart_disease": ("I25", "coronary heart disease", "HeartDisease"),
    "stroke": ("I63", "stroke", "Stroke"),
    "diabetes": ("E11", "diabetes", "Diabetes"),
    "copd": ("J44", "COPD", "COPD"),
    "asthma": ("J45", "asthma", "Asthma"),
    "kidney_disease": ("N18", "chronic kidney disease", "KidneyDisease"),
}
BY_CODE = {code: key for key, (code, _, _) in DISEASES.items()}
BY_WORDING = {wording: key for key, (_, wording, _) in DISEASES.items()}
READMISSION = "readmission within 30 days"
# One entry of Prediction_Result, such as "stroke 1.2% (Low)".
ESTIMATE = re.compile(r"(.+) ([\d.]+)% \((Low|Medium|High)\)")
# Written into every explanation by the scoring script.
AVERAGE = re.compile(r"average in the training data is ([\d.]+)%")


def from_model(alias: str) -> str:
    return (f"{alias}.Created_By = 'ML_MODEL' AND {alias}.Is_Active = 1 "
            f"AND {not_deleted(alias)}")


def risk_name(code: str | None) -> tuple[str, str]:
    """API name and wording; readmission results have no disease code."""
    if code is None:
        return "readmission", READMISSION
    return BY_CODE[code], DISEASES[BY_CODE[code]][1]


# Medium and High disease results, and readmission results, in one shape.
DISEASE_RESULTS = f"""
    SELECT r.Risk_Prediction_ID AS result_id,
           LEFT(d.ICD10_Code, 3) AS code, r.Patient_ID AS patient_id,
           r.Prediction_Session_ID AS session_id, r.Disease_ID AS disease_id,
           r.Risk_Level AS level, r.Risk_Probability AS risk_percent,
           r.Prediction_Date AS estimated_at,
           r.AI_Explanation AS explanation,
           r.Important_Features AS contributions,
           r.Doctor_Review_Status AS review_status,
           r.Doctor_Comments AS review_comments, r.Risk_Rank AS position,
           r.Model_Name AS model, r.Model_Version AS model_version
    FROM disease_risk_predictions r
    JOIN diseases d ON d.Disease_ID = r.Disease_ID
    WHERE {from_model('r')}
"""
READMISSION_RESULTS = f"""
    SELECT r.XAI_Result_ID AS result_id, NULL AS code,
           r.Patient_ID AS patient_id, r.Prediction_Session_ID AS session_id,
           NULL AS disease_id, s.Risk_Level AS level,
           s.Prediction_Score AS risk_percent,
           r.Prediction_Date AS estimated_at,
           r.Explanation_Text AS explanation,
           r.Feature_Contribution AS contributions,
           r.Doctor_Approval_Status AS review_status,
           r.Doctor_Feedback AS review_comments, 1 AS position,
           r.Model_Name AS model, r.Model_Version AS model_version
    FROM explainable_ai_results r
    JOIN prediction_sessions s
      ON s.Prediction_Session_ID = r.Prediction_Session_ID
    WHERE {from_model('r')} AND s.Prediction_Type = 'Readmission Risk'
"""


# ------------------------------------------------------------
# Risk estimates
# ------------------------------------------------------------

# How a review with another level is saved, for diseases and readmission.
# The level itself is in ai_feedback.
MODIFIED = ("Reviewed", "Needs Review")


def doctor_levels(db, patient_id: str) -> dict:
    """The levels that doctors chose instead of the model's."""
    return {(row["session_id"], row["name"] or READMISSION): row["level"]
            for row in db.fetch_all(
                """
                SELECT f.Prediction_Session_ID AS session_id,
                       f.Predicted_Disease AS name,
                       f.Doctor_Recommendation AS level
                FROM ai_feedback f
                WHERE f.Patient_ID = %s
                  AND f.Feedback_Category = 'Partially Accurate'
                """, (patient_id,))}


def as_estimate(row: dict, levels: dict) -> dict:
    """A saved result with its reasons."""
    risk, name = risk_name(row["code"])
    status = row["review_status"]
    return {
        "risk": risk, "name": name, "risk_percent": row["risk_percent"],
        "level": row["level"], "result_id": row["result_id"],
        "reasons": {"explanation": row["explanation"],
                    "contributions": json.loads(row["contributions"])},
        "review_status": "Modified" if status in MODIFIED else status,
        "review_comments": row["review_comments"],
        "doctor_level": levels.get((row["session_id"], name)),
        "similar": people.with_such_an_estimate(risk, row["risk_percent"]),
    }


def disease_estimates(db, patient_id: str) -> dict | None:
    """All of a patient's disease estimates, most notable first."""
    session = db.fetch_one(
        f"""
        SELECT s.Prediction_Date AS estimated_at,
               CONCAT(s.Model_Name, '_', s.Model_Version) AS model,
               m.Prediction_Result AS result
        FROM prediction_sessions s
        JOIN patient_prediction_sessions_map m
          ON m.Prediction_Session_ID = s.Prediction_Session_ID
        WHERE s.Patient_ID = %s AND {from_model('s')}
          AND s.Prediction_Type = 'Disease Risk'
        ORDER BY s.Prediction_Date DESC, s.Prediction_Session_ID LIMIT 1
        """, (patient_id,))
    if not session:
        return None
    # The session lists every estimate; reasons are in separate rows.
    levels = doctor_levels(db, patient_id)
    detailed = {
        risk_name(row["code"])[0]: as_estimate(row, levels)
        for row in db.fetch_all(
            f"{DISEASE_RESULTS} AND r.Patient_ID = %s", (patient_id,))}
    estimates = []
    for entry in session.pop("result").split("; "):
        wording, percent, level = ESTIMATE.fullmatch(entry).groups()
        key = BY_WORDING[wording]
        estimates.append(detailed.get(key) or {
            "risk": key, "name": wording, "risk_percent": float(percent),
            "level": level,
            "similar": people.with_such_an_estimate(key, float(percent))})
    return {**session, "estimates": estimates}


@router.get("/patients/{patient_id}/risks", response_model=PatientRisks,
            dependencies=CAN_VIEW)
def patient_risks(patient_id: PatientIdDep, db: DatabaseDep):
    """Every current estimate for a patient, with reasons unless Low."""
    return current_risks(db, patient_id)


def current_risks(db, patient_id: str) -> dict:
    stay = db.fetch_one(
        f"{READMISSION_RESULTS} AND r.Patient_ID = %s "
        "ORDER BY r.Prediction_Date DESC, r.XAI_Result_ID LIMIT 1",
        (patient_id,))
    return {
        "patient_id": patient_id,
        "diseases": disease_estimates(db, patient_id),
        "readmission": stay and {
            "model": f"{stay['model']}_{stay['model_version']}",
            "estimated_at": stay["estimated_at"],
            "estimates": [as_estimate(
                stay, doctor_levels(db, patient_id))]},
    }


def scoring_tools():
    """The trained models, loaded on first use: the libraries are large."""
    try:
        from ...ml import predict_patients as scoring
        scoring.saved_models()
    except (ImportError, OSError, SystemExit) as error:
        logger.error("The models cannot be used: %s", error)
        raise HTTPException(503, "The model is not available.") from None
    return scoring


def model_inputs(db, patient_id: str, scoring) -> tuple:
    """What the disease models need to know about one patient."""
    import pandas as pd

    patients = pd.DataFrame(
        db.fetch_all(scoring.PATIENTS_SQL.format(
            one="AND p.Patient_ID = %s"), (patient_id,)),
        columns=["id", "born", "gender", "BMI", "smoking"])
    known = pd.DataFrame(
        db.fetch_all(scoring.KNOWN_SQL.format(
            one="AND d.Patient_ID = %s"), (patient_id,)),
        columns=["id", "code"])
    patients["born"] = pd.to_datetime(patients["born"])
    patients["BMI"] = patients["BMI"].astype(float)
    return patients, known


def low_reasons(db, patient_id: str, disease: str, group: dict,
                estimate: dict) -> dict:
    """Work out the reasons of a Low estimate, which are not saved.

    The model repeats the estimate from the patient's record. The reasons
    are only given if this matches the saved estimate exactly.
    """
    scoring = scoring_tools()
    if group["model"] != scoring.MULTI:
        logger.error("The estimate is from another model version.")
        raise HTTPException(503, "The model is not available.")
    patients, known = model_inputs(db, patient_id, scoring)
    found = scoring.explain_one(
        patients, known, DISEASES[disease][2], group["estimated_at"].date())
    if not found or f"{found[0].risk:.1%}" != (
            f"{estimate['risk_percent']:.1f}%"):
        raise HTTPException(
            409, "The patient's record has changed since this estimate, so "
                 "its reasons can no longer be shown.")
    row, average = found
    return {"explanation": scoring.explanation(
                estimate["name"], row, average),
            "contributions": json.loads(row.shap)}


@router.get("/patients/{patient_id}/risks/{disease}",
            response_model=RiskEstimate, dependencies=CAN_VIEW)
def disease_risk(patient_id: PatientIdDep, disease: DiseaseKey,
                 db: DatabaseDep):
    """One disease estimate with its reasons, including Low estimates."""
    group = disease_estimates(db, patient_id)
    estimate = next((e for e in group["estimates"] if e["risk"] == disease),
                    None) if group else None
    if not estimate:
        raise HTTPException(
            404, "There is no estimate: the disease is already recorded, or "
                 "the patient could not be scored.")
    if not estimate.get("reasons"):
        estimate["reasons"] = low_reasons(
            db, patient_id, disease, group, estimate)
    return estimate


@router.get("/patients/{patient_id}/familiarity",
            response_model=Familiarity, dependencies=CAN_VIEW)
def familiarity(patient_id: PatientIdDep, db: DatabaseDep):
    """How many people like this patient the disease models learned from."""
    scoring = scoring_tools()
    patients, known = model_inputs(db, patient_id, scoring)
    x, _ = scoring.disease_inputs(
        scoring.with_diseases(patients, known), date.today(),
        scoring.saved_models()[1])
    if x.empty:
        raise HTTPException(404, "The models cannot score this patient.")
    row = x.iloc[0]
    found = people.like_this_patient(row, list(scoring.DISEASES))
    if not found:
        raise HTTPException(
            503, "Not available yet: run backend.ml.compare_people.")
    same, tested = found.pop("same_diseases"), found.pop("tested")
    return {
        **found, "smoking": row["Smoking"],
        "same_diseases": [
            {"risk": key, "name": wording, "people": same[name]}
            for key, (_, wording, name) in DISEASES.items() if name in same],
        "tested_few": tested["few"], "tested_enough": tested["enough"],
    }


@router.get("/patients/{patient_id}/what-if", response_model=WhatIf,
            dependencies=CAN_VIEW)
def what_if(
    patient_id: PatientIdDep, db: DatabaseDep,
    age: Annotated[int | None, Query(ge=18, le=110)] = None,
    bmi: Annotated[float | None, Query(ge=13, le=99)] = None,
    smoking: Literal["Never", "Former", "Current"] | None = None,
    switched: Annotated[list[DiseaseKey], Query(
        max_length=7,
        description="Count these as recorded if they are not, and as not "
                    "recorded if they are")] = [],
):
    """The disease estimates today, and with other inputs. Saves nothing."""
    scoring = scoring_tools()
    today = date.today()
    patients, known = model_inputs(db, patient_id, scoring)
    found = scoring.what_if(
        patients, known, today, age, bmi, smoking,
        {DISEASES[key][2] for key in switched})
    if not found:
        raise HTTPException(
            404, "The models cannot score this patient. They need an adult "
                 "with a BMI, a smoking status and at least one disease "
                 "that is not recorded.")
    inputs, results = found

    def shown(prefix: str, result) -> dict:
        risk, level = result or (None, None)
        return {f"{prefix}_percent": risk and 100 * risk,
                f"{prefix}_level": level}

    return {
        "recorded": {
            "age": inputs["years"], "bmi": inputs["BMI"],
            "smoking": inputs["Smoking"],
            "recorded": [key for key, (_, _, name) in DISEASES.items()
                         if inputs[name]]},
        "estimates": [{
            "risk": key, "name": wording,
            "average_percent": 100 * results[name][2],
            **shown("now", results[name][0]),
            **shown("then", results[name][1])}
            for key, (_, wording, name) in DISEASES.items()],
    }


# ------------------------------------------------------------
# Reviews
# ------------------------------------------------------------

@router.get("/risk-reviews", response_model=ReviewList)
def pending_reviews(
    user: RiskReviewerDep, db: DatabaseDep, audit: AuditDep, paging: PageDep,
    risk: Annotated[
        RiskKey | None, Query(description="Only this risk")] = None,
    level: Literal["Medium", "High"] | None = None,
):
    """Medium and High results of the doctor's own patients that wait for a
    review: High first, then by how far the risk is above average."""
    mine, params = own_patients(user)
    waiting = " UNION ALL ".join(
        f"{sql} AND {column} = 'Pending' AND r.Patient_ID IN "
        f"(SELECT mine.Patient_ID FROM ({mine}) mine)"
        for sql, column in (
            (DISEASE_RESULTS, "r.Doctor_Review_Status"),
            (READMISSION_RESULTS, "r.Doctor_Approval_Status")))
    audit.record("VIEW", "Risks", "Listed results waiting for review", user,
                 table="disease_risk_predictions")
    # One doctor has at most a few thousand results. Reading them once is
    # faster than separate queries for the page, its total and the counts.
    rows = db.fetch_all(
        f"""
        SELECT q.*, CONCAT(p.First_Name, ' ', p.Last_Name) AS patient_name
        FROM ({waiting}) q JOIN patients p ON p.Patient_ID = q.patient_id
        WHERE {not_deleted('p')} AND q.level IN ('Medium', 'High')
        """, (*params, *params))
    for row in rows:
        row["risk"], row["name"] = risk_name(row["code"])
        row["average_percent"] = float(
            AVERAGE.search(row["explanation"]).group(1))
    counts = Counter((row["risk"], row["level"]) for row in rows)

    rows = [row for row in rows if risk in (None, row["risk"])
            and level in (None, row["level"])]
    rows.sort(key=lambda row: (
        row["level"] != "High",
        -float(row["risk_percent"]) / row["average_percent"],
        row["result_id"]))
    start = (paging.page - 1) * paging.page_size
    return {
        "items": rows[start:start + paging.page_size], "total": len(rows),
        "page": paging.page, "page_size": paging.page_size,
        "counts": [{"risk": key, "level": found, "count": count}
                   for (key, found), count in sorted(counts.items())],
    }


def own_result(db, user, audit, result_id: str) -> dict:
    """Find a result; another doctor's patient gives the same 404."""
    row = (db.fetch_one(
               f"{DISEASE_RESULTS} AND r.Risk_Prediction_ID = %s",
               (result_id,))
           or db.fetch_one(f"{READMISSION_RESULTS} AND r.XAI_Result_ID = %s",
                           (result_id,)))
    if row:
        mine, params = own_patients(user)
        if db.fetch_one(
            "SELECT p.Patient_ID FROM patients p "
            f"JOIN ({mine}) mine ON mine.Patient_ID = p.Patient_ID "
            f"WHERE p.Patient_ID = %s AND {not_deleted('p')}",
            (*params, row["patient_id"]),
        ):
            return row
    audit.record("UPDATE", "Risks", "Risk result refused", user,
                 table="disease_risk_predictions", record_id=result_id,
                 success=False)
    raise HTTPException(404, "Result not found.")


@router.post("/risk-reviews/{result_id}", response_model=ReviewSaved)
def review_result(result_id: UUID, body: Review, user: RiskReviewerDep,
                  db: DatabaseDep, audit: AuditDep):
    """Approve, change or reject a result once. The estimate itself stays
    as it is, and this never adds a diagnosis."""
    row = own_result(db, user, audit, str(result_id))
    if row["level"] == "Low":
        raise HTTPException(422, "Low results need no review.")
    if body.level == row["level"]:
        raise HTTPException(422, "Choose another level, or approve.")
    disease, name = row["code"] is not None, risk_name(row["code"])[1]
    modified = body.decision == "Modified"
    saved = MODIFIED[not disease] if modified else body.decision
    by, session = user.username[:50], row["session_id"]

    with db.transaction() as cursor:
        # First, so that two reviews of one patient wait for each other.
        cursor.execute(
            "UPDATE patient_prediction_sessions_map SET Doctor_ID = %s, "
            "Updated_By = %s, Record_Version = Record_Version + 1 "
            "WHERE Prediction_Session_ID = %s",
            (user.doctor_id, by, session))
        if disease:
            cursor.execute(
                "UPDATE disease_risk_predictions "
                "SET Doctor_Review_Status = %s, Doctor_Comments = %s, "
                "Updated_By = %s, Record_Version = Record_Version + 1 "
                "WHERE Risk_Prediction_ID = %s "
                "AND Doctor_Review_Status = 'Pending'",
                (saved, body.comments, by, row["result_id"]))
        else:
            cursor.execute(
                "UPDATE explainable_ai_results "
                "SET Doctor_Approval_Status = %s, Doctor_Feedback = %s, "
                "Reviewed_By_Doctor = 1, Doctor_Name = %s, Updated_By = %s, "
                "Record_Version = Record_Version + 1 "
                "WHERE XAI_Result_ID = %s "
                "AND Doctor_Approval_Status = 'Pending'",
                (saved, body.comments, user.full_name[:100], by,
                 row["result_id"]))
        if cursor.rowcount != 1:
            raise HTTPException(409, "This result was already reviewed.")

        if disease:
            # The session is reviewed when none of its results is waiting.
            cursor.execute(
                "UPDATE patient_prediction_sessions_map m "
                "SET m.Prediction_Status = 'Reviewed', "
                "m.Doctor_Reviewed = 1, m.Review_Date = NOW() "
                "WHERE m.Prediction_Session_ID = %s AND NOT EXISTS ("
                "SELECT 1 FROM disease_risk_predictions r "
                "WHERE r.Prediction_Session_ID = %s "
                "AND r.Doctor_Review_Status = 'Pending')",
                (session, session))
        else:
            cursor.execute(
                "UPDATE patient_explainable_ai_results_map "
                "SET Doctor_Approval_Status = %s, Doctor_Feedback = %s, "
                "Reviewed_By_Doctor = 1, Doctor_Name = %s, "
                "Review_Date = NOW(), Updated_By = %s, "
                "Record_Version = Record_Version + 1 "
                "WHERE XAI_Result_ID = %s",
                (saved, body.comments, user.full_name[:100], by,
                 row["result_id"]))
            cursor.execute(
                "UPDATE patient_prediction_sessions_map "
                "SET Prediction_Status = %s, Doctor_Feedback = %s, "
                "Doctor_Reviewed = 1, Review_Date = NOW() "
                "WHERE Prediction_Session_ID = %s",
                ("Reviewed" if modified else body.decision, body.comments,
                 session))

        # Unknown answers are saved as NULL, not as the table's defaults.
        cursor.execute(
            """
            INSERT INTO ai_feedback (
                AI_Feedback_ID, Patient_ID, Doctor_ID, Prediction_Session_ID,
                AI_Model_Name, Model_Version, Prediction_Type,
                Predicted_Disease, Predicted_Result, Prediction_Correct,
                Feedback_Category, Feedback_Comments, Doctor_Recommendation,
                Retraining_Required, Explainability_Satisfactory,
                Bias_Detected, Reviewed_On, Data_Source, Created_By
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, %s, %s, %s,
                      NULL, %s, NULL, NOW(), 'Hospital_Records', %s)
            """,
            (str(uuid4()), row["patient_id"], user.doctor_id, session,
             row["model"], row["model_version"],
             "Disease Risk" if disease else "Readmission Risk",
             name if disease else None,
             f"{row['level']} risk of {name} ({row['risk_percent']}%)",
             {"Approved": "Accurate", "Modified": "Partially Accurate",
              "Rejected": "Incorrect"}[body.decision],
             body.comments, body.level, body.explanation_helpful, by))
        if body.decision != "Rejected":
            tell_patient(
                cursor, row["patient_id"], user, "AI Alert",
                "New health insight",
                f"Dr. {user.full_name} reviewed an estimate about your "
                "health. It is not a diagnosis.",
                "/insights", row["result_id"])
        audit.record(
            "UPDATE", "Risks", f"{body.decision} estimated risk of {name}",
            user, table=("disease_risk_predictions" if disease
                         else "explainable_ai_results"),
            record_id=row["result_id"], cursor=cursor)
    return {"result_id": row["result_id"], "review_status": body.decision}


# ------------------------------------------------------------
# Follow-ups
# ------------------------------------------------------------

FOLLOW_UP_COLUMNS = """
    f.Care_Followup_Map_ID AS followup_id,
    f.Followup_Number AS followup_number,
    f.Planned_Followup_Date AS planned_date,
    f.Followup_Type AS followup_type, f.Care_Purpose AS purpose,
    f.Patient_Instructions AS patient_instructions,
    f.Followup_Status AS status, f.AI_Risk_Level AS risk_level,
    f.Outcome AS outcome,
    IF(f.Followup_Status = 'Scheduled', NULL, f.Symptoms_Status) AS symptoms,
    f.Doctor_ID AS doctor_id, f.Created_At AS created_at,
    CONCAT(doc.First_Name, ' ', doc.Last_Name) AS doctor_name
"""
FOLLOW_UP_SOURCE = ("patient_care_followup_map f "
                    "LEFT JOIN doctors doc ON doc.Doctor_ID = f.Doctor_ID")


@router.get("/follow-ups", response_model=Page[UpcomingFollowUp])
def upcoming_follow_ups(user: PatientViewerDep, db: DatabaseDep,
                        audit: AuditDep, paging: PageDep,
                        overdue: bool = False):
    """From today on, or those whose date has passed. Doctors see those they
    planned."""
    conditions = ["f.Followup_Status = 'Scheduled'",
                  "f.Planned_Followup_Date "
                  f"{'<' if overdue else '>='} CURDATE()",
                  not_deleted("f"), not_deleted("p")]
    params = ()
    if not user.sees_all_patients:
        conditions.append("f.Doctor_ID = %s")
        params = (user.doctor_id,)
    audit.record("VIEW", "Follow-ups", "Listed upcoming follow-ups", user,
                 table="patient_care_followup_map")
    return db.fetch_page(
        f"{FOLLOW_UP_COLUMNS}, f.Patient_ID AS patient_id, "
        "CONCAT(p.First_Name, ' ', p.Last_Name) AS patient_name",
        f"{FOLLOW_UP_SOURCE} JOIN patients p ON p.Patient_ID = f.Patient_ID "
        f"WHERE {' AND '.join(conditions)}",
        "f.Planned_Followup_Date, f.Care_Followup_Map_ID",
        params, paging.page, paging.page_size)


@router.get("/patients/{patient_id}/follow-ups",
            response_model=Page[FollowUp])
def list_follow_ups(patient_id: PatientIdDep, user: CurrentUserDep,
                    db: DatabaseDep, paging: PageDep):
    found = db.fetch_page(
        FOLLOW_UP_COLUMNS,
        f"{FOLLOW_UP_SOURCE} WHERE f.Patient_ID = %s "
        f"AND {not_deleted('f')}",
        "f.Planned_Followup_Date DESC, f.Care_Followup_Map_ID",
        (patient_id,), paging.page, paging.page_size)
    if user.patient_id:
        # An estimate reaches patients only after a doctor's review.
        for row in found["items"]:
            row.update(risk_level=None, outcome=None)
    return found


@router.post("/patients/{patient_id}/follow-ups", response_model=FollowUp,
             status_code=201)
def plan_follow_up(patient_id: PatientIdDep, body: NewFollowUp,
                   user: RiskReviewerDep, db: DatabaseDep, audit: AuditDep):
    if body.planned_date < date.today():
        raise HTTPException(422, "planned_date is in the past.")
    result = {}
    if body.result_id:
        result = own_result(db, user, audit, str(body.result_id))
        if result["patient_id"] != patient_id:
            raise HTTPException(422, "result_id is about another patient.")

    followup_id = str(uuid4())
    with db.transaction() as cursor:
        cursor.execute(
            """
            INSERT INTO patient_care_followup_map (
                Care_Followup_Map_ID, Patient_ID, Doctor_ID, Disease_ID,
                Prediction_Session_ID, Followup_Number,
                Planned_Followup_Date, Followup_Type, Care_Purpose,
                Patient_Instructions, AI_Risk_Level, Readmission_Risk,
                Data_Source, Created_By
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                      'Hospital_Records', %s)
            """,
            (followup_id, patient_id, user.doctor_id,
             result.get("disease_id"), result.get("session_id"),
             f"FU-{followup_id.replace('-', '')[:24]}", body.planned_date,
             body.followup_type, body.purpose, body.patient_instructions,
             result.get("level"),
             result["risk_percent"] if result and result["code"] is None
             else None,
             user.username[:50]))
        tell_patient(
            cursor, patient_id, user, "Appointment", "New follow-up",
            f"Dr. {user.full_name} planned a follow-up for "
            f"{body.planned_date:%d %b %Y}.",
            "/record?tab=follow-ups", followup_id)
        audit.record("INSERT", "Follow-ups", "Planned a follow-up", user,
                     table="patient_care_followup_map",
                     record_id=followup_id, cursor=cursor)
    return db.fetch_one(
        f"SELECT {FOLLOW_UP_COLUMNS} FROM {FOLLOW_UP_SOURCE} "
        "WHERE f.Care_Followup_Map_ID = %s", (followup_id,))
