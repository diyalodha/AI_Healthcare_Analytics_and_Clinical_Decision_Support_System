"""Complete review tests. Like test_login_flow.py, they change data, so
they only run on a separate test server that has saved predictions."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest

from backend.app.database import get_database
from backend.tests.test_login_flow import (  # noqa: F401 (fixtures)
    FINAL, admin, client, headers, new_user, pytestmark,
)


ACTIVE = "Created_By = 'ML_MODEL' AND Is_Active = 1"
REVIEWS = "/api/v1/risk-reviews"


def one(sql, *params):
    return get_database().fetch_one(sql, params)


@pytest.fixture
def doctor(new_user):  # noqa: F811
    """A doctor who has diagnosed a patient with results to review."""
    row = one(
        "SELECT d.Doctor_ID AS doctor FROM diagnoses d "
        "JOIN disease_risk_predictions r ON r.Patient_ID = d.Patient_ID "
        "WHERE r.Created_By = 'ML_MODEL' AND r.Is_Active = 1 "
        "AND r.Doctor_Review_Status = 'Pending' "
        "GROUP BY d.Doctor_ID ORDER BY COUNT(*) DESC LIMIT 1")
    name, _ = new_user("Doctor", row["doctor"])
    return headers(name, FINAL), row["doctor"]


def waiting(token, **filters):
    response = client.get(REVIEWS, headers=token,
                          params={"page_size": 100, **filters})
    assert response.status_code == 200, response.text
    return response.json()


def test_list_order_filters_and_ownership(doctor, new_user):  # noqa: F811
    token, doctor_id = doctor
    page = waiting(token)
    rows = page["items"]
    keys = [(r["level"] != "High", -r["risk_percent"] / r["average_percent"])
            for r in rows]
    assert rows and keys == sorted(keys)
    assert {r["level"] for r in rows} <= {"Medium", "High"}
    split = [waiting(token, level=v)["total"] for v in ("Medium", "High")]
    assert sum(split) == page["total"]
    assert {r["risk"] for r in waiting(token, risk="stroke")["items"]} <= {
        "stroke"}
    assert {r["risk"] for r in waiting(
        token, risk="readmission")["items"]} <= {"readmission"}
    assert sum(c["count"] for c in page["counts"]) == page["total"]
    for patient in {r["patient_id"] for r in rows}:
        assert client.get(f"/api/v1/patients/{patient}/risks",
                          headers=token).status_code == 200


def test_reviewing_a_disease_result(doctor):
    token, doctor_id = doctor
    row = next(r for r in waiting(token)["items"]
               if r["risk"] != "readmission")
    url = f"{REVIEWS}/{row['result_id']}"
    before = one("SELECT COUNT(*) AS n FROM diagnoses")["n"]
    old = one("SELECT Risk_Probability AS p, AI_Explanation AS e FROM "
              "disease_risk_predictions WHERE Risk_Prediction_ID = %s",
              row["result_id"])
    body = {"decision": "Rejected", "comments": "Test: not convincing"}
    assert client.post(url, headers=token, json=body).status_code == 200
    assert client.post(url, headers=token, json=body).status_code == 409

    saved = one("SELECT Doctor_Review_Status AS s, Doctor_Comments AS c, "
                "Risk_Probability AS p, AI_Explanation AS e FROM "
                "disease_risk_predictions WHERE Risk_Prediction_ID = %s",
                row["result_id"])
    assert (saved.pop("s"), saved.pop("c")) == (
        "Rejected", "Test: not convincing")
    assert saved == old         # the prediction itself is unchanged
    assert one("SELECT COUNT(*) AS n FROM diagnoses")["n"] == before
    feedback = one(
        "SELECT Doctor_ID AS d, Feedback_Category AS c, "
        "Prediction_Correct AS p FROM ai_feedback WHERE Patient_ID = %s "
        "ORDER BY Created_At DESC LIMIT 1", row["patient_id"])
    assert feedback == {"d": doctor_id, "c": "Incorrect", "p": None}
    assert row["result_id"] not in {
        r["result_id"] for r in waiting(token)["items"]}


def test_session_is_reviewed_after_its_last_result(doctor):
    token, _ = doctor
    patient = next(r for r in waiting(token)["items"]
                   if r["risk"] != "readmission")["patient_id"]
    status = ("SELECT Prediction_Status AS s, Doctor_Reviewed AS d FROM "
              "patient_prediction_sessions_map WHERE Patient_ID = %s "
              f"AND Prediction_Type = 'Disease Risk' AND {ACTIVE}")
    risks = client.get(f"/api/v1/patients/{patient}/risks",
                       headers=token).json()["diseases"]["estimates"]
    ids = [r["result_id"] for r in risks if r["review_status"] == "Pending"]
    for number, result in enumerate(ids, start=1):
        assert client.post(f"{REVIEWS}/{result}", headers=token, json={
            "decision": "Approved"}).status_code == 200
        done = number == len(ids)
        assert one(status, patient) == {
            "s": "Reviewed" if done else "Generated", "d": int(done)}


def readmission(level):
    return one(
        "SELECT x.XAI_Result_ID AS id, d.Doctor_ID AS doctor "
        "FROM explainable_ai_results x "
        "JOIN diagnoses d ON d.Patient_ID = x.Patient_ID "
        "JOIN prediction_sessions s "
        "ON s.Prediction_Session_ID = x.Prediction_Session_ID "
        "WHERE x.Created_By = 'ML_MODEL' AND s.Risk_Level = %s "
        "AND x.Doctor_Approval_Status = 'Pending' LIMIT 1", level)


def test_low_results_need_no_review(new_user):  # noqa: F811
    row = readmission("Low")
    token = headers(new_user("Doctor", row["doctor"])[0], FINAL)
    assert client.post(f"{REVIEWS}/{row['id']}", headers=token, json={
        "decision": "Approved"}).status_code == 422


def test_reviewing_a_readmission_result(new_user):  # noqa: F811
    row = readmission("Medium")
    token = headers(new_user("Doctor", row["doctor"])[0], FINAL)
    assert client.post(f"{REVIEWS}/{row['id']}", headers=token, json={
        "decision": "Approved", "explanation_helpful": True,
    }).status_code == 200
    for table in ("explainable_ai_results",
                  "patient_explainable_ai_results_map"):
        assert one(f"SELECT Doctor_Approval_Status AS s FROM {table} "
                   "WHERE XAI_Result_ID = %s", row["id"])["s"] == "Approved"


def test_simultaneous_reviews_save_one_decision(doctor):
    token, _ = doctor
    row = waiting(token)["items"][0]
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: client.post(
            f"{REVIEWS}/{row['result_id']}", headers=token,
            json={"decision": "Approved"}).status_code, range(8)))
    assert sorted(codes) == [200] + [409] * 7


def test_other_doctors_and_synthetic_results_are_refused(
        doctor, new_user):  # noqa: F811
    token, doctor_id = doctor
    row = waiting(token)["items"][0]
    stranger = one(
        "SELECT d.Doctor_ID AS id FROM doctors d WHERE d.Doctor_ID NOT IN ("
        "SELECT Doctor_ID FROM diagnoses WHERE Patient_ID = %s UNION "
        "SELECT Doctor_ID FROM prescriptions WHERE Patient_ID = %s UNION "
        "SELECT Admitting_Doctor_ID FROM admissions WHERE Patient_ID = %s) "
        "LIMIT 1", *[row["patient_id"]] * 3)["id"]
    other = headers(new_user("Doctor", stranger)[0], FINAL)
    approve = {"decision": "Approved"}
    assert client.post(f"{REVIEWS}/{row['result_id']}", headers=other,
                       json=approve).status_code == 404
    synthetic = one(
        "SELECT x.XAI_Result_ID AS id FROM explainable_ai_results x "
        "JOIN diagnoses d ON d.Patient_ID = x.Patient_ID "
        "WHERE d.Doctor_ID = %s AND COALESCE(x.Created_By, '') <> "
        "'ML_MODEL' LIMIT 1", doctor_id)
    assert client.post(f"{REVIEWS}/{synthetic['id']}", headers=token,
                       json=approve).status_code == 404


def test_low_estimates_can_be_explained(doctor):
    token, _ = doctor
    checked = 0
    for patient in {r["patient_id"] for r in waiting(token)["items"]}:
        base = f"/api/v1/patients/{patient}/risks"
        # Someone without a BMI has a readmission risk only.
        diseases = client.get(base, headers=token).json()["diseases"]
        for estimate in diseases["estimates"] if diseases else []:
            response = client.get(f"{base}/{estimate['risk']}",
                                  headers=token)
            assert response.status_code == 200, response.text
            found = response.json()
            text = f"{estimate['risk_percent']:.1f}%"
            assert text in found["reasons"]["explanation"] or (
                estimate["level"] != "Low")
            checked += estimate["level"] == "Low"
    assert checked


def test_what_if_repeats_the_saved_estimates(doctor):
    token, _ = doctor
    checked = 0
    for patient in {r["patient_id"] for r in waiting(token)["items"]}:
        base = f"/api/v1/patients/{patient}"
        saved = client.get(f"{base}/risks", headers=token).json()["diseases"]
        if not saved:
            continue
        same = client.get(f"{base}/what-if", headers=token).json()
        now = {e["risk"]: e for e in same["estimates"]
               if e["now_percent"] is not None}
        assert set(now) == {e["risk"] for e in saved["estimates"]}
        assert set(now).isdisjoint(same["recorded"]["recorded"])
        for estimate in saved["estimates"]:
            found = now[estimate["risk"]]
            assert abs(found["now_percent"]
                       - estimate["risk_percent"]) < 0.06
            assert found["now_level"] == estimate["level"]
            # Without a change, nothing may differ.
            assert found["then_percent"] == found["now_percent"]

        # A disease that counts as recorded is no longer estimated.
        first = saved["estimates"][0]["risk"]
        changed = {e["risk"]: e for e in client.get(
            f"{base}/what-if", headers=token,
            params={"switched": [first], "age": 18}).json()["estimates"]}
        assert changed[first]["then_percent"] is None
        assert changed[first]["now_percent"] is not None
        checked += 1
    assert checked


def test_follow_up(doctor, new_user):  # noqa: F811
    token, doctor_id = doctor
    row = waiting(token)["items"][0]
    url = f"/api/v1/patients/{row['patient_id']}/follow-ups"
    day = (date.today() + timedelta(days=14)).isoformat()
    made = client.post(url, headers=token, json={
        "planned_date": day, "purpose": "Check blood pressure",
        "followup_type": "Preventive Care", "result_id": row["result_id"]})
    assert made.status_code == 201, made.text
    made = made.json()
    assert (made["planned_date"], made["risk_level"], made["doctor_id"]) == (
        day, row["level"], doctor_id)
    assert made in client.get(url, headers=token).json()["items"]

    def upcoming(who):
        return {f["followup_id"]: f["patient_id"] for f in client.get(
            "/api/v1/follow-ups", headers=who,
            params={"page_size": 100}).json()["items"]}
    assert upcoming(token)[made["followup_id"]] == row["patient_id"]
    # Another doctor does not see it; a nurse does.
    stranger = one("SELECT Doctor_ID AS id FROM doctors WHERE Doctor_ID <> "
                   "%s LIMIT 1", doctor_id)["id"]
    other = headers(new_user("Doctor", stranger)[0], FINAL)
    assert made["followup_id"] not in upcoming(other)
    assert made["followup_id"] in upcoming(headers(new_user()[0], FINAL))


def test_predictions_cannot_be_changed():
    for statement in (
        "UPDATE disease_risk_predictions SET Risk_Probability = 1 "
        "WHERE 1 = 0",
        "UPDATE explainable_ai_results SET Explanation_Text = 'x' "
        "WHERE 1 = 0",
        "UPDATE prediction_sessions SET Prediction_Score = 1 WHERE 1 = 0",
        "DELETE FROM disease_risk_predictions WHERE 1 = 0",
        "UPDATE ai_feedback SET Feedback_Comments = 'x' WHERE 1 = 0",
        "DELETE FROM ai_feedback WHERE 1 = 0",
        "UPDATE diagnoses SET Disease_ID = 'x' WHERE 1 = 0",
        "DELETE FROM diagnoses WHERE 1 = 0",
        "UPDATE clinical_notes SET Clinical_Note = 'x' WHERE 1 = 0",
        "DELETE FROM notifications WHERE 1 = 0",
        "INSERT INTO patients (First_Name) VALUES ('x')",
        "UPDATE roles SET Can_Manage_Users = 1 WHERE 1 = 0",
    ):
        with pytest.raises(Exception) as caught:
            with get_database().transaction() as cursor:
                cursor.execute(statement)
        assert caught.value.errno in (1142, 1143)  # command denied
