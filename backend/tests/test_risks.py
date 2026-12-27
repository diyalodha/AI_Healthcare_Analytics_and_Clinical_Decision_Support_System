"""Decision support tests that need no database."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.app.auth import Audit, logged_in_user
from backend.app.database import get_database
from backend.app.guidelines import RULES, Facts, fitting
from backend.app.main import app
from backend.app.routers import risks
from backend.ml import predict_patients, train_multi_disease_risk
from backend.tests.helpers import FakeDatabase, RecordingAudit, make_user


ID = "11111111-1111-4111-8111-111111111111"
DOCTOR = make_user("Doctor", "33333333-3333-4333-8333-333333333333")


class Records(FakeDatabase):
    """One patient with a stored stroke (High) and asthma (Low) estimate."""

    def fetch_all(self, sql, params=()):
        super().fetch_all(sql, params)
        if "Prediction_Result" in sql:
            return [{"estimated_at": datetime(2026, 12, 25),
                     "model": "multi_disease_risk_v1",
                     "result": "stroke 20.0% (High); asthma 5.0% (Low)"}]
        if "FROM disease_risk_predictions" in sql:
            return [{"code": "I63", "risk_percent": 20, "level": "High",
                     "session_id": "s1",
                     "result_id": ID, "explanation": "why",
                     "contributions": '{"Age": 0.5}',
                     "review_status": "Pending", "review_comments": None}]
        if ("FROM patients p WHERE p.Patient_ID" in sql
                or "mine WHERE mine.Patient_ID" in sql):
            return [{"Patient_ID": ID}]
        return []


@pytest.fixture
def client_for():
    def build(user, database=None):
        app.dependency_overrides[get_database] = (
            lambda: database or FakeDatabase())
        app.dependency_overrides[Audit] = lambda: RecordingAudit()
        app.dependency_overrides[logged_in_user] = lambda: user
        return TestClient(app)
    yield build
    app.dependency_overrides.clear()


def test_names_match_the_models():
    for key, (code, wording, name) in risks.DISEASES.items():
        assert train_multi_disease_risk.FILES[name] == key
        assert predict_patients.CONDITIONS[name][0][0] == code
        assert predict_patients.CONDITIONS[name][1] == wording
    assert len(risks.DISEASES) == len(train_multi_disease_risk.DISEASES)


def test_only_active_model_results_are_used():
    for sql in (risks.DISEASE_RESULTS, risks.READMISSION_RESULTS):
        assert "r.Created_By = 'ML_MODEL' AND r.Is_Active = 1" in sql


def test_patient_risks(client_for):
    body = client_for(make_user("Nurse"), Records()).get(
        f"/api/v1/patients/{ID}/risks").json()
    high, low = body["diseases"]["estimates"]
    assert (high["risk"], high["result_id"]) == ("stroke", ID)
    assert high["reasons"]["contributions"] == {"Age": 0.5}
    assert low["risk"] == "asthma" and low["risk_percent"] == 5
    assert low["reasons"] is None and low["result_id"] is None
    assert body["readmission"] is None
    assert "not a diagnosis" in body["note"]


@pytest.mark.parametrize("path, status", [
    ("risks/diabetes", 404), ("risks/flu", 422), ("risks/stroke", 200)])
def test_one_disease(client_for, path, status):
    assert client_for(DOCTOR, Records()).get(
        f"/api/v1/patients/{ID}/{path}").status_code == status


@pytest.mark.parametrize("query", [
    "age=17", "bmi=5", "smoking=Sometimes", "switched=flu", "age=x"])
def test_invalid_what_if(client_for, query):
    assert client_for(DOCTOR, Records()).get(
        f"/api/v1/patients/{ID}/what-if?{query}").status_code == 422


@pytest.mark.parametrize("role", ["Nurse", "Admin", "Data Analyst"])
def test_only_doctors_review_and_plan(client_for, role):
    client = client_for(make_user(role), Records())
    assert client.get("/api/v1/risk-reviews").status_code == 403
    assert client.post(f"/api/v1/risk-reviews/{ID}", json={
        "decision": "Approved"}).status_code == 403
    assert client.post(f"/api/v1/patients/{ID}/follow-ups", json={
        "planned_date": "2099-01-01", "purpose": "x"}).status_code == 403


def test_a_doctor_account_without_a_doctor_cannot_review(client_for):
    client = client_for(make_user("Doctor"))
    assert client.get("/api/v1/risk-reviews").status_code == 403


@pytest.mark.parametrize("body", [
    {}, {"decision": "Pending"}, {"decision": "Rejected"},
    {"decision": "Rejected", "comments": "  "},
    {"decision": "Modified", "comments": "x"},
    {"decision": "Modified", "level": "Low"},
    {"decision": "Approved", "level": "Low"},
    {"decision": "Approved", "comments": "x" * 2001}])
def test_invalid_reviews(client_for, body):
    assert client_for(DOCTOR).post(
        f"/api/v1/risk-reviews/{ID}", json=body).status_code == 422


def test_unknown_result(client_for):
    assert client_for(DOCTOR).post(f"/api/v1/risk-reviews/{ID}", json={
        "decision": "Approved"}).status_code == 404


def suggested(**facts):
    values = {"age": 50, "bmi": 22.0, "smokes": False, "recorded": (),
              "levels": {}} | facts
    return {rule.key for rule in fitting(Facts(
        **values | {"recorded": frozenset(values["recorded"])}))}


def test_suggestions_follow_the_limits_of_their_guidelines():
    assert suggested() == set()
    assert suggested(bmi=30.0, smokes=True) == {"weight", "tobacco"}
    assert suggested(bmi=None) == set()
    diabetes = {"levels": {"diabetes": "High"}}
    assert suggested(**diabetes, bmi=25.0) == {"blood-sugar"}
    assert suggested(**diabetes) == set()                   # BMI below 25
    assert suggested(**diabetes, bmi=25.0, age=71) == set()
    heart = {"levels": {"heart_disease": "Medium"}}
    assert suggested(**heart) == set()                      # no risk factor
    assert suggested(**heart, recorded=("diabetes",)) == {"statin"}
    assert suggested(**heart, recorded=("diabetes", "stroke")) == set()
    assert suggested(**heart, recorded=("diabetes",), age=76) == set()
    assert suggested(age=17, smokes=True, bmi=40.0) == set()


def test_every_suggestion_names_an_official_source():
    assert len({rule.key for rule in RULES}) == len(RULES)
    assert {rule.risk for rule in RULES} == {
        None, "readmission", *risks.DISEASES}
    for rule in RULES:
        assert rule.url.startswith((
            "https://www.uspreventiveservicestaskforce.org/",
            "https://www.ahajournals.org/", "https://goldcopd.org/",
            "https://ginasthma.org/", "https://kdigo.org/",
            "https://www.ahrq.gov/"))


@pytest.mark.parametrize("change", [
    {"planned_date": "2020-01-01"}, {"purpose": " "},
    {"followup_type": "Party"}, {"result_id": "x"}])
def test_invalid_follow_ups(client_for, change):
    body = {"planned_date": "2099-01-01", "purpose": "Check"} | change
    assert client_for(DOCTOR, Records()).post(
        f"/api/v1/patients/{ID}/follow-ups", json=body).status_code == 422


class Waiting(FakeDatabase):
    def fetch_all(self, sql, params=()):
        super().fetch_all(sql, params)
        why = "The average in the training data is {}%."
        return [{"result_id": key, "code": code, "patient_id": ID,
                 "patient_name": "A B", "level": level, "risk_percent": risk,
                 "estimated_at": datetime(2026, 12, 25),
                 "explanation": why.format(average)}
                for key, code, level, risk, average in (
                    ("a", "I10", "Medium", 60, 40.9),
                    ("b", "I10", "High", 80, 40.9),
                    ("c", "I63", "High", 20, 4.2),
                    ("d", None, "Medium", 15, 11.4))]


def test_review_list_order_filters_and_counts(client_for):
    client = client_for(DOCTOR, Waiting())

    def ids(**params):
        body = client.get("/api/v1/risk-reviews", params=params).json()
        assert sum(c["count"] for c in body["counts"]) == 4
        assert body["total"] >= len(body["items"])
        return "".join(row["result_id"] for row in body["items"])

    # High first, then by how many times above average.
    assert ids() == "cbad"
    assert ids(level="High") == "cb"
    assert ids(risk="hypertension") == "ba"
    assert ids(risk="readmission") == "d"
    assert ids(page=2, page_size=3) == "d"
