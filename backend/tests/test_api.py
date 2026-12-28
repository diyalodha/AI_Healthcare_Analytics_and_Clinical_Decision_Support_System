"""API tests that need no database."""

import json
import shutil

import jwt
import mysql.connector
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.auth import Audit, logged_in_user
from backend.app.config import Settings, get_settings
from backend.app.database import DatabaseBusy, get_database
from backend.app.dependencies import has_name, starts_with
from backend.app.main import app
from backend.app.schemas import NewUser
from backend.app.security import (
    create_token, hash_password, read_token, verify_password,
)
from backend.app.website import add_website
from backend.tests.helpers import FakeDatabase, RecordingAudit, make_user


PATIENT = "11111111-1111-4111-8111-111111111111"
SETTINGS = Settings(_env_file=None, auth_secret="x" * 40)
PATIENT_PATHS = [f"/api/v1/patients/{PATIENT}{suffix}" for suffix in (
    "", "/admissions", "/diagnoses", "/prescriptions", "/lab-results",
    "/vital-signs", "/risks", "/risks/stroke", "/what-if", "/familiarity",
    "/follow-ups",
    "/allergies", "/vaccinations", "/discharge-summaries", "/notes",
    "/prediction-history", "/suggestions",
)]
STAFF_ONLY = ("", "/risks", "/risks/stroke", "/what-if", "/familiarity",
              "/notes",
              "/prediction-history", "/suggestions")


@pytest.fixture
def audit():
    return RecordingAudit()


@pytest.fixture
def client_with(audit):
    """Build a client; user=None means nobody is logged in."""
    def build(database, user=make_user("Nurse")):
        app.dependency_overrides[get_database] = lambda: database
        app.dependency_overrides[get_settings] = lambda: SETTINGS
        app.dependency_overrides[Audit] = lambda: audit
        app.dependency_overrides.pop(logged_in_user, None)
        if user:
            app.dependency_overrides[logged_in_user] = lambda: user
        return TestClient(app)
    yield build
    app.dependency_overrides.clear()


def test_health_ok(client_with):
    response = client_with(FakeDatabase()).get("/health")
    assert (response.status_code, response.json()["database"]) == (200, "ok")


@pytest.mark.parametrize("error", [
    mysql.connector.Error("secret-host-detail"), DatabaseBusy(),
])
def test_database_errors_hide_details(client_with, error):
    client = client_with(FakeDatabase(error))
    assert client.get("/health").status_code == 503
    response = client.get("/api/v1/patients")
    assert response.status_code == 503
    assert "secret-host-detail" not in response.text


@pytest.mark.parametrize(
    "path", [*PATIENT_PATHS, f"/api/v1/doctors/{PATIENT}"])
def test_unknown_records_return_404(client_with, path):
    assert client_with(FakeDatabase()).get(path).status_code == 404


@pytest.mark.parametrize("path", [
    "/api/v1/patients/not-an-id",
    "/api/v1/patients?page=0",
    "/api/v1/patients?page_size=101",
    "/api/v1/patients?search=a",
    "/api/v1/patients?gender=Unknown",
    "/api/v1/doctors?department_id=1",
])
def test_invalid_input_returns_422(client_with, path):
    database = FakeDatabase()
    assert client_with(database).get(path).status_code == 422
    assert database.queries == []


def test_user_input_is_never_put_into_sql(client_with):
    database = FakeDatabase()
    attack = "x' OR '1'='1"
    client_with(database).get("/api/v1/patients", params={"search": attack})
    client_with(database).get(
        "/api/v1/doctors",
        params={"search": attack, "specialization": attack},
    )
    assert len(database.queries) == 2
    for sql, params in database.queries:
        assert attack not in sql
        assert any(attack in value for value in params)


def test_search_by_full_name():
    one, params = has_name("p", " Rao ")
    assert one.count("LIKE") == 2 and params == ["Rao%"] * 2
    for text in ("Asha Rao", "Rao, Asha"):
        sql, params = has_name("p", text)
        assert sql.count("%s") == len(params) == 6
        pairs = {tuple(params[i:i + 2]) for i in range(0, 6, 2)}
        assert {("Asha%", "Rao%"), ("Rao%", "Asha%")} <= pairs
    sql, params = has_name("p", ",,")
    assert sql.count("%s") == len(params) == 2


def test_search_treats_wildcards_as_text():
    assert starts_with(" 50%_a\\ ") == "50\\%\\_a\\\\%"


def test_medical_data_can_only_be_read():
    """Except for what this list names. Nothing can be deleted."""
    allowed = {
        "/doctors/{doctor_id}": {"get", "patch"},    # admins only
        "/patients/{patient_id}/suggestions/{key}": {"post"},
        "/patients/{patient_id}/appointments": {"post"},
        **{f"/patients/{{patient_id}}/{name}": {"get", "post"} for name in (
            "follow-ups", "diagnoses", "prescriptions", "notes")},
    }
    for path, operations in app.openapi()["paths"].items():
        assert "delete" not in operations and "put" not in operations
        if "/patients" in path or "/doctors" in path:
            assert set(operations) == allowed.get(
                path.removeprefix("/api/v1"), {"get"}), path


ME = make_user("Patient", patient_id=PATIENT)


@pytest.mark.parametrize("path", [
    f"/api/v1/patients/{PATIENT.replace('1', '3')}", "/api/v1/patients",
    "/api/v1/follow-ups", "/api/v1/users", "/api/v1/overview",
    "/api/v1/alerts", "/api/v1/analytics/totals", "/api/v1/doctors",
    "/api/v1/risk-reviews", "/api/v1/risk-feedback",
    "/api/v1/notifications/summary",
    *(f"/api/v1/patients/{PATIENT}{suffix}" for suffix in STAFF_ONLY[1:]),
])
def test_patients_see_nothing_but_their_own_record(client_with, path):
    class Everyone(FakeDatabase):
        """Finds every patient that is asked for."""

        def fetch_one(self, sql, params=()):
            super().fetch_one(sql, params)
            return {"Patient_ID": params[0]} if "patients p" in sql else None
    response = client_with(Everyone(), ME).get(path)
    assert response.status_code in (403, 404)


@pytest.mark.parametrize("user", [
    make_user("Doctor", "doctor-1"), make_user("Nurse"), make_user("Admin"),
    make_user("Patient")])      # a patient login without a patient
def test_only_patients_open_the_patient_portal(client_with, user):
    client = client_with(FakeDatabase(), user)
    for path in ("profile", "doctors", "insights"):
        assert client.get(f"/api/v1/me/{path}").status_code == 403
    assert client.post("/api/v1/me/refills", json={
        "prescription_id": PATIENT}).status_code == 403


BOOKING = {"date": "2099-01-01", "time": "10:00", "reason": "Check-up"}


@pytest.mark.parametrize("user, method, path, body", [
    (make_user(role), method, path, body)
    for role in ("Nurse", "Admin", "Data Analyst", "Patient")
    for method, path, body in (
        ("POST", f"/patients/{PATIENT}/diagnoses", {"disease_id": PATIENT}),
        ("POST", f"/patients/{PATIENT}/notes", {"text": "x"}),
        ("POST", f"/patients/{PATIENT}/appointments", BOOKING),
        ("PATCH", f"/diagnoses/{PATIENT}", {"status": "Resolved"}),
        ("PATCH", f"/prescriptions/{PATIENT}", {"status": "Completed"}),
        ("PATCH", f"/follow-ups/{PATIENT}", {"status": "Missed"}),
        ("POST", f"/patients/{PATIENT}/suggestions/weight",
         {"decision": "Accepted"}))])
def test_only_doctors_add_to_records(client_with, user, method, path, body):
    # Nurses may open the patient, who does not exist here.
    response = client_with(FakeDatabase(), user).request(
        method, f"/api/v1{path}", json=body)
    assert response.status_code in (403, 404)


@pytest.mark.parametrize("method, path, body", [
    ("POST", f"/patients/{PATIENT}/diagnoses",
     {"disease_id": PATIENT, "method": "AI Prediction"}),
    ("POST", f"/patients/{PATIENT}/prescriptions",
     {"diagnosis_id": PATIENT, "medications": []}),
    ("POST", f"/patients/{PATIENT}/notes", {"text": "  "}),
    ("POST", f"/patients/{PATIENT}/appointments", BOOKING | {"time": "25:00"}),
    ("PATCH", f"/appointments/{PATIENT}", {}),
    ("PATCH", f"/appointments/{PATIENT}", {"date": "2099-01-01"}),
    ("PATCH", f"/appointments/{PATIENT}",
     {"date": "2099-01-01", "time": "10:00", "status": "Cancelled"}),
    ("PATCH", f"/follow-ups/{PATIENT}", {"status": "Completed"}),
    ("POST", f"/patients/{PATIENT}/suggestions/weight",
     {"decision": "Rejected"}),
    ("POST", f"/patients/{PATIENT}/suggestions/weight",
     {"decision": "Modified"}),
])
def test_incomplete_entries_are_refused(client_with, method, path, body):
    class Own(FakeDatabase):
        def fetch_one(self, sql, params=()):
            return {"Patient_ID": PATIENT}
    assert client_with(Own(), make_user("Doctor", "doctor-1")).request(
        method, f"/api/v1{path}", json=body).status_code == 422


def test_missing_permissions_say_what_to_do(client_with):
    denied = mysql.connector.Error("secret", errno=1142)
    response = client_with(FakeDatabase(denied), make_user("Nurse")).get(
        "/api/v1/appointments")
    assert response.status_code == 503
    assert "setup_portals" in response.json()["detail"]
    assert "secret" not in response.text


def test_sensitive_fields_are_not_exposed():
    schemas = app.openapi()["components"]["schemas"]
    fields = {name for title, schema in schemas.items()
              for name in schema.get("properties", {})
              if title.startswith(("Patient", "Doctor"))}
    assert not fields & {
        "government_id", "phone", "email", "address_line",
        "emergency_contact_number", "medical_license_no",
    }


def test_every_route_needs_a_login(client_with):
    client = client_with(FakeDatabase(), user=None)
    open_paths = {"/health", "/api/v1/auth/login"}
    checked = 0
    for path, operations in app.openapi()["paths"].items():
        if path in open_paths:
            continue
        for method in operations:
            url = path.replace("{", "").replace("}", "")
            assert client.request(method, url).status_code == 401, path
            checked += 1
    assert checked >= 15


@pytest.mark.parametrize("role", ["Admin", "Data Analyst"])
@pytest.mark.parametrize(
    "path", ["/api/v1/patients", "/api/v1/follow-ups", *PATIENT_PATHS])
def test_roles_without_patient_access(client_with, audit, role, path):
    database = FakeDatabase()
    response = client_with(database, make_user(role)).get(path)
    assert response.status_code == 403
    assert not any("patients p" in sql for sql, _ in database.queries)
    assert audit.entries[-1][2] is False


@pytest.mark.parametrize("role", ["Doctor", "Nurse", "Data Analyst"])
def test_only_admins_manage_users(client_with, role):
    client = client_with(FakeDatabase(), make_user(role))
    for method, path in (
        ("GET", "/users"), ("GET", "/users/summary"), ("POST", "/users"),
        ("GET", "/audit-log"), ("GET", "/roles"), ("GET", "/system"),
        ("GET", "/patient-directory"), ("GET", "/notifications/summary"),
        ("PATCH", f"/doctors/{PATIENT}"),
        ("PATCH", f"/users/{PATIENT}"),
        ("PATCH", f"/users/{PATIENT}/status"),
        ("POST", f"/users/{PATIENT}/reset-password"),
    ):
        assert client.request(method, f"/api/v1{path}",
                              json={}).status_code == 403


def test_doctor_list_is_limited_to_own_patients(client_with):
    database = FakeDatabase()
    client_with(database, make_user("Doctor", "doctor-1")).get(
        "/api/v1/patients")
    sql, params = database.queries[-1]
    assert "Admitting_Doctor_ID" in sql
    assert params == ("doctor-1",) * 3


@pytest.mark.parametrize("change", [
    {"username": "a"}, {"username": "has space"}, {"role": "Superuser"},
    {"password": "short"}, {"role": "Doctor"},
    {"doctor_id": PATIENT}, {"email": "not-an-email"},
    {"role": "Patient"}, {"patient_id": PATIENT},
    {"full_name": "   "},
])
def test_invalid_new_users(client_with, change):
    body = {"username": "nurse1", "full_name": "N", "role": "Nurse",
            "password": "long-enough-password"}
    response = client_with(FakeDatabase(), make_user("Admin")).post(
        "/api/v1/users", json=body | change)
    assert response.status_code == 422


@pytest.mark.parametrize("body", [
    {}, {"username": "has space"}, {"full_name": "  "}])
def test_invalid_new_names(client_with, body):
    assert client_with(FakeDatabase(), make_user("Admin")).patch(
        f"/api/v1/users/{PATIENT}", json=body).status_code == 422


@pytest.mark.parametrize("role", ["Admin", "Doctor", "Nurse", "Data Analyst"])
def test_every_role_sees_totals_and_model_results(client_with, role):
    client = client_with(FakeDatabase(), make_user(role))
    assert client.get("/api/v1/analytics/totals").json()["patients"] == 0
    models = client.get("/api/v1/analytics/models").json()
    assert len(models) == 8
    assert all(m["auc_low"] < m["auc"] < m["auc_high"] for m in models)
    for m in models:
        c = m["confusion"]
        assert sum(c.values()) == m["test_records"]
        # The published measures follow from the four counts.
        found = c["true_positive"]
        errors = c["false_positive"] + c["false_negative"]
        assert m["f1"] == pytest.approx(2 * found / (2 * found + errors))
        assert m["accuracy_percent"] == pytest.approx(
            100 * (found + c["true_negative"]) / m["test_records"])
    for path in ("stays", "lab", "predictions", "high-by-age"):
        assert client.get(f"/api/v1/analytics/{path}").status_code == 200


def test_methods_are_compared_on_the_models_in_use(client_with):
    client = client_with(FakeDatabase(), make_user("Doctor"))
    in_use = {m["name"]: m for m in client.get(
        "/api/v1/analytics/models").json()}
    compared = client.get("/api/v1/analytics/comparison").json()
    assert {row["name"] for row in compared} == set(in_use)
    for row in compared:
        methods = {m["method"]: m for m in row["methods"]}
        assert len(methods) == 3 and len(row["network_layers"]) in (2, 3)
        ours = methods["logistic_regression"]
        for key in ("auc", "f1", "accuracy_percent"):
            assert ours[key] == pytest.approx(
                in_use[row["name"]][key], abs=1e-3)


def test_an_old_comparison_is_not_shown(client_with, monkeypatch, tmp_path):
    from backend.app.routers import analytics
    shutil.copytree(analytics.MODEL_DIR, tmp_path / "models")
    path = tmp_path / "models/comparison.json"
    found = json.loads(path.read_text("utf-8"))
    found["models"]["copd"] = "another model"
    path.write_text(json.dumps(found), "utf-8")
    monkeypatch.setattr(analytics, "MODEL_DIR", tmp_path / "models")
    analytics.read_comparison.cache_clear()
    try:
        assert client_with(FakeDatabase(), make_user("Doctor")).get(
            "/api/v1/analytics/comparison").status_code == 503
    finally:
        analytics.read_comparison.cache_clear()


def test_the_real_data_adds_up(client_with):
    found = client_with(FakeDatabase(), make_user("Data Analyst")).get(
        "/api/v1/analytics/exploration").json()
    survey, hospital = found["survey"], found["hospital"]
    assert survey["used"] == 370_273 < survey["took_part"]
    assert sum(survey["number_of_diseases"]) == survey["used"]
    assert len(survey["by_age"]) == 13 and len(found["names"]) == 7
    for groups in ("by_age", "by_sex", "by_smoking", "by_bmi"):
        assert sum(g["people"] for g in survey[groups]) == survey["used"]
        for disease, cases in survey["cases"].items():
            assert sum(g["cases"][disease] for g in survey[groups]) == cases
    # Everyone counts once for each disease they have.
    assert sum(survey["cases"].values()) == sum(
        n * people for n, people in enumerate(survey["number_of_diseases"]))
    for groups in ("by_prior_stays", "by_age", "by_days"):
        assert sum(g["stays"] for g in hospital[groups]) == hospital["stays"]
        assert sum(g["readmitted"] for g in hospital[groups]
                   ) == hospital["readmitted"]


def test_analytics_are_not_for_patients(client_with):
    client = client_with(FakeDatabase(), make_user(
        "Patient", patient_id=PATIENT))
    for path in ("comparison", "exploration", "high-by-age"):
        assert client.get(f"/api/v1/analytics/{path}").status_code == 403


def test_website_never_answers_for_the_api(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<p>site</p>")
    site = FastAPI()
    add_website(site, tmp_path)
    client = TestClient(site)
    for path in ("/", "/patients/1", "/../../.env", "/%2e%2e/.env"):
        response = client.get(path)
        assert response.text == "<p>site</p>"
        assert "default-src 'self'" in response.headers[
            "Content-Security-Policy"]
    assert client.get("/api/v1/unknown").status_code == 404
    assert client.get("/assets/%2e%2e/index.html").status_code == 404


def test_full_name_is_trimmed():
    user = NewUser(username="nurse1", full_name="  Priya Sharma ",
                   role="Nurse", password="long-enough-password")
    assert user.full_name == "Priya Sharma"


@pytest.mark.parametrize("user, path, status", [
    (make_user("Nurse"), "/api/v1/patients", 200),
    (make_user("Admin"), "/api/v1/patients", 403),
    (None, "/api/v1/patients", 401),
    (make_user("Nurse"), f"/api/v1/patients/{PATIENT}", 404),
])
def test_browsers_must_not_store_responses(client_with, user, path, status):
    response = client_with(FakeDatabase(), user).get(path)
    assert response.status_code == status
    assert response.headers["Cache-Control"] == "no-store"


def test_passwords_are_hashed():
    stored = hash_password("correct horse battery")
    assert "correct" not in stored and stored.startswith("$argon2id$")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("no account has this password", None)


def test_tokens_cannot_be_forged_or_reused_after_expiry():
    token = create_token(SETTINGS, "user", 3)
    assert read_token(SETTINGS, token) == ("user", 3)
    other = Settings(_env_file=None, auth_secret="y" * 40)
    expired = Settings(_env_file=None, auth_secret="x" * 40, token_minutes=-1)
    unsigned = jwt.encode({"sub": "user", "ver": 3, "exp": 9999999999}, None,
                          algorithm="none")
    for bad in (create_token(other, "user", 3),
                create_token(expired, "user", 3), unsigned, "rubbish"):
        assert read_token(SETTINGS, bad) is None


def test_login_without_a_secret_is_refused(client_with):
    client = client_with(FakeDatabase(), user=None)
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, auth_secret="")
    response = client.get("/api/v1/auth/me",
                          headers={"Authorization": "Bearer x"})
    assert response.status_code == 503
