"""Read-only checks against the real database.

A stand-in user and audit log are used, so nothing is written.

Skipped until backend/create_api_user.py has created .env.
"""

import time

import mysql.connector
import mysql.connector.errorcode
import pytest
from fastapi.testclient import TestClient

from backend.app.auth import Audit, logged_in_user
from backend.app.config import get_settings
from backend.app.database import get_database
from backend.app.main import app
from backend.tests.helpers import RecordingAudit, make_user


pytestmark = pytest.mark.skipif(
    not get_settings().db_password.get_secret_value(),
    reason="no database account configured in .env",
)

RECORDS = {
    "admissions": "admissions",
    "diagnoses": "diagnoses",
    "prescriptions": "prescriptions",
    "lab-results": "lab_results",
    "vital-signs": "vital_signs",
}
DATE_FIELDS = {
    "admissions": "admission_date",
    "diagnoses": "diagnosis_date",
    "prescriptions": "prescription_date",
    "lab-results": "test_date",
    "vital-signs": "recorded_datetime",
}


@pytest.fixture(scope="module")
def client():
    app.dependency_overrides[Audit] = RecordingAudit
    app.dependency_overrides[logged_in_user] = lambda: make_user("Nurse")
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture(scope="module")
def patient_id():
    """A patient who has prescriptions, and so has a full history."""
    return get_database().fetch_one(
        "SELECT Patient_ID AS id FROM prescriptions LIMIT 1"
    )["id"]


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}


def test_patient_list_pages_do_not_overlap(client):
    pages = [
        client.get("/api/v1/patients", params={"page": n, "page_size": 50})
        for n in (1, 2)
    ]
    first, second = (
        {p["patient_id"] for p in page.json()["items"]} for page in pages
    )
    assert len(first) == len(second) == 50
    assert not first & second


def test_patient_detail_and_search(client, patient_id):
    patient = client.get(f"/api/v1/patients/{patient_id}").json()
    assert patient["patient_id"] == patient_id
    found = client.get("/api/v1/patients",
                       params={"search": patient["last_name"]}).json()
    assert found["total"] >= 1


@pytest.mark.parametrize("path", RECORDS)
def test_patient_records(client, patient_id, path):
    started = time.perf_counter()
    response = client.get(f"/api/v1/patients/{patient_id}/{path}",
                          params={"page_size": 100})
    seconds = time.perf_counter() - started

    assert response.status_code == 200
    body = response.json()
    expected = get_database().fetch_one(
        f"SELECT COUNT(*) AS n FROM {RECORDS[path]} "
        "WHERE Patient_ID = %s AND COALESCE(Is_Deleted, 0) = 0",
        (patient_id,),
    )["n"]
    # Also proves that the joins neither drop nor repeat records.
    assert body["total"] == expected
    assert len(body["items"]) == min(expected, 100)

    dates = [item[DATE_FIELDS[path]] for item in body["items"]]
    assert dates == sorted(dates, reverse=True)
    assert seconds < 3, f"took {seconds:.1f} seconds"


def test_prescriptions_include_medicines(client, patient_id):
    items = client.get(
        f"/api/v1/patients/{patient_id}/prescriptions"
    ).json()["items"]
    assert items and all(item["medications"] for item in items)


def test_doctor_sees_only_own_patients(client, patient_id):
    db = get_database()
    doctor_id = db.fetch_one(
        "SELECT Doctor_ID AS id FROM prescriptions WHERE Patient_ID = %s "
        "LIMIT 1", (patient_id,),
    )["id"]
    links = [
        db.fetch_all(f"SELECT DISTINCT Patient_ID AS id FROM {table} "
                     f"WHERE {column} = %s AND COALESCE(Is_Deleted, 0) = 0",
                     (doctor_id,))
        for table, column in (("admissions", "Admitting_Doctor_ID"),
                              ("diagnoses", "Doctor_ID"),
                              ("prescriptions", "Doctor_ID"))
    ]
    own = {row["id"] for rows in links for row in rows}
    stranger = db.fetch_one(
        "SELECT Patient_ID AS id FROM patients WHERE Patient_ID NOT IN "
        f"({', '.join(['%s'] * len(own))}) LIMIT 1", tuple(own),
    )["id"]

    nurse = app.dependency_overrides[logged_in_user]
    app.dependency_overrides[logged_in_user] = (
        lambda: make_user("Doctor", doctor_id))
    try:
        started = time.perf_counter()
        body = client.get("/api/v1/patients", params={"page_size": 100}).json()
        seconds = time.perf_counter() - started
        assert client.get(f"/api/v1/patients/{patient_id}").status_code == 200
        for suffix in ("", *(f"/{path}" for path in RECORDS)):
            assert client.get(
                f"/api/v1/patients/{stranger}{suffix}").status_code == 404
    finally:
        app.dependency_overrides[logged_in_user] = nurse

    assert 0 < body["total"] <= len(own)
    assert {p["patient_id"] for p in body["items"]} <= own
    assert seconds < 3, f"took {seconds:.1f} seconds"


def test_risk_estimates(client):
    """Every active result a doctor sees agrees with the patient page."""
    db = get_database()
    try:
        row = db.fetch_one(
            "SELECT Patient_ID AS id FROM disease_risk_predictions "
            "WHERE Created_By = 'ML_MODEL' AND Is_Active = 1 LIMIT 1")
    except mysql.connector.Error as error:
        if error.errno == mysql.connector.errorcode.ER_TABLEACCESS_DENIED_ERROR:
            pytest.skip("backend.setup_decision_support has not been run")
        raise
    if not row:
        pytest.skip("no saved predictions")
    doctor_id = db.fetch_one(
        "SELECT Doctor_ID AS id FROM diagnoses GROUP BY Doctor_ID "
        "ORDER BY COUNT(*) DESC LIMIT 1")["id"]
    nurse = app.dependency_overrides[logged_in_user]
    app.dependency_overrides[logged_in_user] = (
        lambda: make_user("Doctor", doctor_id))
    try:
        started = time.perf_counter()
        body = client.get("/api/v1/risk-reviews").json()
        seconds = time.perf_counter() - started
        assert body["total"] > 0
        # The alert counts the same results as the list.
        high = sum(c["count"] for c in body["counts"] if c["level"] == "High")
        assert high == sum(a["count"] for a in client.get(
            "/api/v1/alerts").json() if a["path"].startswith("/reviews"))
        for item in body["items"][:5]:
            page = client.get(
                f"/api/v1/patients/{item['patient_id']}/risks").json()
            groups = [g for g in (page["diseases"], page["readmission"]) if g]
            assert (item["risk"], item["risk_percent"], item["level"]) in {
                (e["risk"], e["risk_percent"], e["level"])
                for g in groups for e in g["estimates"]}
    finally:
        app.dependency_overrides[logged_in_user] = nurse
    assert seconds < 5, f"took {seconds:.1f} seconds"


@pytest.mark.parametrize("role, path", [
    ("Nurse", "/patients/{id}/allergies"),
    ("Nurse", "/patients/{id}/vaccinations"),
    ("Nurse", "/patients/{id}/discharge-summaries"),
    ("Nurse", "/patients/{id}/notes"),
    ("Nurse", "/patients/{id}/suggestions"),
    ("Nurse", "/patients/{id}/prediction-history"),
    ("Nurse", "/patients?search={name}&age={age}"),
    ("Nurse", "/diseases"), ("Nurse", "/appointments"),
    ("Doctor", "/risk-feedback"), ("Doctor", "/notifications"),
    ("Doctor", "/appointments"),
    ("Patient", "/me/profile"), ("Patient", "/me/doctors"),
    ("Patient", "/me/insights"), ("Patient", "/patients/{id}"),
    ("Patient", "/appointments"), ("Patient", "/notifications"),
])
def test_portals(client, patient_id, role, path):
    doctor_id = get_database().fetch_one(
        "SELECT Doctor_ID AS id FROM prescriptions WHERE Patient_ID = %s "
        "LIMIT 1", (patient_id,))["id"]
    person = get_database().fetch_one(
        "SELECT CONCAT(First_Name, ' ', Last_Name) AS name, "
        "TIMESTAMPDIFF(YEAR, Date_of_Birth, CURDATE()) AS age "
        "FROM patients WHERE Patient_ID = %s", (patient_id,))
    user = make_user(role, doctor_id if role == "Doctor" else None,
                     patient_id=patient_id if role == "Patient" else None)
    before = app.dependency_overrides[logged_in_user]
    app.dependency_overrides[logged_in_user] = lambda: user
    try:
        started = time.perf_counter()
        response = client.get("/api/v1" + path.format(
            id=patient_id, name=person["name"], age=person["age"]))
        seconds = time.perf_counter() - started
    finally:
        app.dependency_overrides[logged_in_user] = before
    if response.status_code == 503 and "setup_portals" in response.text:
        pytest.skip("backend.setup_portals must be run again")
    assert response.status_code == 200, response.text
    assert seconds < 3, f"took {seconds:.1f} seconds"
    if "search" in path:
        found = response.json()
        assert patient_id in {p["patient_id"] for p in found["items"]}
        assert found["total"] < 20


def test_familiarity(client):
    row = get_database().fetch_one(
        "SELECT Patient_ID AS id FROM disease_risk_predictions "
        "WHERE Created_By = 'ML_MODEL' AND Is_Active = 1 LIMIT 1")
    if not row:
        pytest.skip("no saved predictions")
    found = client.get(f"/api/v1/patients/{row['id']}/familiarity")
    assert found.status_code == 200, found.text
    body = found.json()
    assert 0 <= body["same_person"] < body["learned_from"]
    # Exactly the diseases that are estimated.
    estimated = client.get(
        f"/api/v1/patients/{row['id']}/risks").json()["diseases"]["estimates"]
    assert {d["risk"] for d in body["same_diseases"]} == {
        e["risk"] for e in estimated}
    assert all(e["similar"]["people"] >= 100 for e in estimated)


def test_doctors_and_departments(client):
    departments = client.get("/api/v1/departments").json()
    assert departments
    doctors = client.get("/api/v1/doctors").json()
    assert doctors["total"] > 0
    doctor_id = doctors["items"][0]["doctor_id"]
    assert client.get(f"/api/v1/doctors/{doctor_id}").status_code == 200
    assert sum(d["doctors"] for d in departments) == doctors["total"]


def test_date_ranges(client, patient_id):
    for path, field in DATE_FIELDS.items():
        url = f"/api/v1/patients/{patient_id}/{path}"
        everything = client.get(url, params={"page_size": 100}).json()
        days = sorted(r[field][:10] for r in everything["items"])
        if not days:
            continue
        # The last day is included, whatever the time of day.
        found = client.get(url, params={
            "from": days[0], "to": days[-1], "page_size": 100}).json()
        assert found["total"] == everything["total"]
        one = client.get(url, params={"from": days[0], "to": days[0]}).json()
        assert one["total"] == days.count(days[0])


def test_sorting(client):
    for path, sort, field in (
        ("patients", "born", "date_of_birth"), ("patients", "city", "city"),
        ("doctors", "specialization", "specialization"),
        ("doctors", "department", "department_name"),
    ):
        first, last = (client.get(f"/api/v1/{path}", params={
            "sort": way + sort, "page_size": 100}).json()["items"]
            for way in ("", "-"))
        up = [r[field].lower() for r in first if r[field]]
        down = [r[field].lower() for r in last if r[field]]
        assert up == sorted(up) and down == sorted(down, reverse=True)
        assert up[0] <= down[0]
    assert client.get("/api/v1/patients",
                      params={"sort": "phone"}).status_code == 422


def test_overview_lab_and_pharmacy(client):
    found = client.get("/api/v1/overview")
    assert found.status_code == 200, found.text
    db, body = get_database(), found.json()
    assert sum(d["admissions"] for d in body["days"]) == db.fetch_one(
        "SELECT COUNT(*) AS n FROM admissions WHERE Admission_Date >= %s",
        (body["days"][0]["day"],))["n"]
    tests = client.get("/api/v1/lab-tests").json()
    assert tests and sum(t["results"] for t in tests) > 0
    summary = client.get("/api/v1/medications/summary").json()
    listed = client.get("/api/v1/medications").json()
    assert summary["medicines"] == listed["total"]
    name = listed["items"][0]["name"]
    assert name in {m["name"] for m in client.get(
        "/api/v1/medications", params={"search": name}).json()["items"]}
    assert client.get("/api/v1/alerts").status_code == 200


def test_hospital_totals(client):
    found = client.get("/api/v1/analytics/hospital").json()
    db = get_database()
    assert sum(a["admissions"] for a in found["admissions"]) == db.fetch_one(
        "SELECT COUNT(*) AS n FROM admissions")["n"]
    assert sum(g["count"] for g in found["genders"]) == client.get(
        "/api/v1/analytics/totals").json()["patients"]
    names = [d["name"] for d in found["diagnoses"]]
    assert names and len(names) == len(set(names))


def test_high_estimates_by_age(client):
    ages = {row["ages"]: row["patients"] for row in client.get(
        "/api/v1/analytics/totals").json()["ages"]}
    high = {row["ages"]: row["patients"] for row in client.get(
        "/api/v1/analytics/high-by-age").json()}
    assert high and "0-9" not in high
    assert all(0 < high[key] <= ages[key] for key in high)
    assert sum(high.values()) == get_database().fetch_one(
        "SELECT COUNT(DISTINCT r.Patient_ID) AS n "
        "FROM disease_risk_predictions r "
        "JOIN patients p ON p.Patient_ID = r.Patient_ID "
        "WHERE r.Risk_Level = 'High' AND r.Created_By = 'ML_MODEL' "
        "AND r.Is_Active = 1 AND COALESCE(r.Is_Deleted, 0) = 0 "
        "AND COALESCE(p.Is_Deleted, 0) = 0")["n"]


def test_stays_and_lab_totals(client):
    db = get_database()
    stays = client.get("/api/v1/analytics/stays").json()
    admissions = db.fetch_one("SELECT COUNT(*) AS n FROM admissions")["n"]
    assert sum(m["admissions"] for m in stays["months"]) == admissions
    month = stays["months"][len(stays["months"]) // 2]
    assert month["discharges"] == db.fetch_one(
        "SELECT COUNT(*) AS n FROM admissions "
        "WHERE Actual_Discharge_Date >= %s "
        "AND Actual_Discharge_Date < %s + INTERVAL 1 MONTH",
        (month["month"], month["month"]))["n"]

    started = time.perf_counter()
    response = client.get("/api/v1/analytics/lab")
    seconds = time.perf_counter() - started
    assert response.status_code == 200, response.text
    counts = response.json()["counts"]
    # Counted in parts, so no part may be missing or counted twice.
    listed = client.get("/api/v1/lab-tests").json()
    assert {t["name"]: t["results"] for t in listed if t["results"]} == {
        name: sum(c["results"] for c in counts if c["test"] == name)
        for name in {c["test"] for c in counts}}
    assert 0 < sum(c["below"] + c["above"] for c in counts) < sum(
        c["results"] for c in counts)
    assert seconds < 30, f"took {seconds:.1f} seconds"


def test_account_cannot_write():
    with pytest.raises(mysql.connector.Error) as caught:
        # Matches no rows, so it is harmless even if it were allowed.
        get_database().fetch_all("DELETE FROM patients WHERE 1 = 0")
    assert caught.value.errno in (
        mysql.connector.errorcode.ER_TABLEACCESS_DENIED_ERROR,
        mysql.connector.errorcode.ER_CANT_EXECUTE_IN_READ_ONLY_TRANSACTION,
    )
