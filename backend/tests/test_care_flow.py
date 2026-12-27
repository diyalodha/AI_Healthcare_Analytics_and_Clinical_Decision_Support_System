"""Complete tests of what doctors and patients can do. Like
test_login_flow.py, they change data, so they only run on a test server."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest

from backend.tests.test_login_flow import (  # noqa: F401 (fixtures)
    FINAL, TEMPORARY, admin, client, headers, new_user, pytestmark,
)
from backend.tests.test_review_flow import doctor, one, waiting  # noqa: F401


API = "/api/v1"
SOON = (date.today() + timedelta(days=30)).isoformat()


def call(method, path, who, status=200, /, **body):
    options = {"params": body} if method == "GET" else {"json": body}
    response = client.request(method, API + path, headers=who, **options)
    assert response.status_code == status, response.text
    return response.json() if response.content else None


@pytest.fixture
def care(doctor, admin):  # noqa: F811
    """A doctor, one of their patients who has a login, and that login."""
    token, doctor_id = doctor
    row = next(r for r in waiting(token)["items"]
               if r["risk"] != "readmission" and not one(
                   "SELECT User_ID FROM users WHERE Patient_ID = %s",
                   r["patient_id"]))
    patient_id = row["patient_id"]
    name = f"p-{patient_id[:13]}"
    body = {"username": name, "full_name": "Test Patient", "role": "Patient",
            "patient_id": patient_id, "temporary_password": TEMPORARY}
    made = call("POST", "/users", admin, 201, **body)
    assert made["patient_id"] == patient_id
    call("POST", "/users", admin, 409, **body | {"username": f"{name}-2"})
    call("POST", "/auth/change-password", headers(name, TEMPORARY), 204,
         current_password=TEMPORARY, new_password=FINAL)
    return token, doctor_id, patient_id, headers(name, FINAL), row


def notices(who):
    return [n["title"] for n in call(
        "GET", "/notifications", who, page_size=100)["items"]]


def test_a_patient_opens_only_their_own_record(care, admin):  # noqa: F811
    token, _, patient_id, me, _ = care
    assert call("GET", "/auth/me", me)["patient_id"] == patient_id
    for name in ("", "/admissions", "/diagnoses", "/prescriptions",
                 "/lab-results", "/vital-signs", "/allergies",
                 "/vaccinations", "/discharge-summaries", "/follow-ups"):
        call("GET", f"/patients/{patient_id}{name}", me)
    other = one("SELECT Patient_ID AS id FROM patients WHERE Patient_ID <> "
                "%s LIMIT 1", patient_id)["id"]
    call("GET", f"/patients/{other}", me, 404)
    for path in ("/patients", "/overview", "/risk-reviews",
                 f"/patients/{patient_id}/risks",
                 f"/patients/{patient_id}/notes"):
        call("GET", path, me, 403)
    profile = call("GET", "/me/profile", me)
    assert profile["emergency_name"] == "Test Relative"
    assert profile["insurance"][0]["provider"] == "Test Insurance"
    doctors = call("GET", "/me/doctors", me)
    assert doctors and len(doctors) < 12


def test_records_added_by_the_doctor(care, new_user):  # noqa: F811
    token, doctor_id, patient_id, me, _ = care
    base = f"/patients/{patient_id}"
    disease = next(d for d in call("GET", "/diseases", token)
                   if d["code"] == "G40")
    diagnosis = call("POST", f"{base}/diagnoses", token, 201,
                     disease_id=disease["disease_id"], status="Suspected",
                     severity="Low", notes="Test")["id"]
    found = call("GET", f"{base}/diagnoses", token)["items"][0]
    assert (found["diagnosis_id"], found["diagnosis_status"],
            found["doctor_id"]) == (diagnosis, "Suspected", doctor_id)
    call("PATCH", f"/diagnoses/{diagnosis}", token, status="Ruled Out")
    assert call("GET", f"{base}/diagnoses", token)["items"][0][
        "diagnosis_status"] == "Ruled Out"

    medicine = call("GET", "/medications", token)["items"][0]
    line = {"medication_id": medicine["medication_id"], "dosage": "5 mg",
            "frequency": "Once daily", "duration_days": 30}
    prescription = call(
        "POST", f"{base}/prescriptions", token, 201, diagnosis_id=diagnosis,
        medications=[line], advice="With food")["id"]
    found = call("GET", f"{base}/prescriptions", me)["items"][0]
    assert found["prescription_id"] == prescription
    assert found["medications"][0]["duration_days"] == 30
    other = one("SELECT Diagnosis_ID AS id FROM diagnoses "
                "WHERE Patient_ID <> %s LIMIT 1", patient_id)["id"]
    call("POST", f"{base}/prescriptions", token, 422, diagnosis_id=other,
         medications=[line])
    call("POST", f"{base}/prescriptions", token, 422, diagnosis_id=diagnosis,
         medications=[line | {"medication_id": other}])

    # The patient asks for more; the doctor is told once.
    call("POST", "/me/refills", me, 201, prescription_id=prescription)
    call("POST", "/me/refills", me, 409, prescription_id=prescription)
    assert "Refill request" in notices(token)
    call("PATCH", f"/prescriptions/{prescription}", token,
         status="Discontinued")
    call("POST", "/me/refills", me, 422, prescription_id=prescription)
    assert {"New prescription", "Prescription changed"} <= set(notices(me))

    # Generated example notes are never shown.
    assert call("GET", f"{base}/notes", token)["total"] == 0
    call("POST", f"{base}/notes", token, 201, text="Feels well")
    nurse = headers(new_user()[0], FINAL)
    notes = call("GET", f"{base}/notes", nurse)["items"]
    assert [n["text"] for n in notes] == ["Feels well"]
    call("POST", f"{base}/notes", nurse, 403, text="x")

    # Another doctor cannot change any of it.
    stranger = one(
        "SELECT d.Doctor_ID AS id FROM doctors d WHERE d.Doctor_ID NOT IN ("
        "SELECT Doctor_ID FROM diagnoses WHERE Patient_ID = %s UNION "
        "SELECT Doctor_ID FROM prescriptions WHERE Patient_ID = %s UNION "
        "SELECT Admitting_Doctor_ID FROM admissions WHERE Patient_ID = %s) "
        "LIMIT 1", *[patient_id] * 3)["id"]
    other = headers(new_user("Doctor", stranger)[0], FINAL)
    call("PATCH", f"/diagnoses/{diagnosis}", other, 404, status="Resolved")
    call("PATCH", f"/prescriptions/{prescription}", other, 404,
         status="Completed")
    call("POST", f"{base}/notes", other, 404, text="x")


def test_follow_up_outcome_is_recorded_once(care):
    token, _, patient_id, me, _ = care
    made = call("POST", f"/patients/{patient_id}/follow-ups", token, 201,
                planned_date=date.today().isoformat(), purpose="Check")
    url = f"/follow-ups/{made['followup_id']}"
    call("PATCH", url, token, status="Completed", outcome="Private remark",
         symptoms="Improved")
    call("PATCH", url, token, 409, status="Missed")
    listed = f"/patients/{patient_id}/follow-ups"
    row = call("GET", listed, token)["items"][0]
    assert (row["status"], row["outcome"], row["symptoms"]) == (
        "Completed", "Private remark", "Improved")
    assert "Private remark" not in str(call("GET", listed, me))


def test_appointments(care, admin, new_user):  # noqa: F811
    token, doctor_id, patient_id, me, _ = care
    free = f"/doctors/{doctor_id}/free-times"
    times = call("GET", free, me, day=SOON)
    first, second, third = times[2], times[4], times[6]
    booking = {"doctor_id": doctor_id, "date": SOON, "reason": "Sore knee"}
    made = call("POST", "/me/appointments", me, 201, time=first,
                **booking)["id"]
    assert first not in call("GET", free, me, day=SOON)
    call("POST", "/me/appointments", me, 409, time=first, **booking)
    call("POST", f"/patients/{patient_id}/appointments", token, 409,
         date=SOON, time=first, reason="x")
    call("POST", "/me/appointments", me, 422, time=first,
         **booking | {"date": "2020-01-01"})
    stranger = one(
        "SELECT Doctor_ID AS id FROM doctors WHERE Doctor_ID NOT IN ("
        "SELECT Doctor_ID FROM diagnoses WHERE Patient_ID = %s UNION "
        "SELECT Admitting_Doctor_ID FROM admissions WHERE Patient_ID = %s) "
        "LIMIT 1", patient_id, patient_id)["id"]
    call("POST", "/me/appointments", me, 422, time=first,
         **booking | {"doctor_id": stranger})
    call("GET", f"/doctors/{stranger}/free-times", me, 404, day=SOON)

    def listed(who):
        return {a["appointment_id"]: a for a in call(
            "GET", "/appointments", who, page_size=100,
            **{"from": SOON})["items"]}
    assert listed(me)[made]["reason"] == "Sore knee"
    assert listed(token)[made]["patient_id"] == patient_id
    # An admin moves visits, but does not see why the patient comes.
    assert listed(admin)[made]["reason"] is None
    other = headers(new_user("Doctor", stranger)[0], FINAL)
    assert made not in listed(other)
    url = f"/appointments/{made}"
    call("PATCH", url, other, 404, status="Cancelled")
    nurse = headers(new_user()[0], FINAL)
    assert made in listed(nurse)
    call("PATCH", url, nurse, 403, status="Cancelled")
    call("GET", "/appointments", headers(
        new_user("Data Analyst")[0], FINAL), 403)

    call("PATCH", url, admin, date=SOON, time=second)
    assert listed(me)[made]["time"] == second
    assert "Appointment moved" in notices(me)
    assert "Appointment moved" in notices(token)
    call("PATCH", url, me, 403, status="Completed")
    call("PATCH", url, token, 422, status="Completed")      # not yet
    call("PATCH", url, me, status="Cancelled")
    call("PATCH", url, me, 409, date=SOON, time=third)
    assert "Appointment cancelled" in notices(token)
    # The time is free again.
    assert second in call("GET", free, me, day=SOON)


def test_two_people_cannot_get_the_same_time(care):
    token, doctor_id, patient_id, _, _ = care
    day = (date.today() + timedelta(days=60)).isoformat()
    patients = [p["patient_id"] for p in call(
        "GET", "/patients", token, page_size=6)["items"]]
    time = call("GET", f"/doctors/{doctor_id}/free-times", token,
                day=day)[0]
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda patient: client.post(
            f"{API}/patients/{patient}/appointments", headers=token,
            json={"date": day, "time": time, "reason": "x"}).status_code,
            patients))
    assert sorted(codes) == [201] + [409] * (len(patients) - 1)


def test_changed_level_reaches_the_patient_without_the_comment(care):
    token, _, patient_id, me, row = care
    assert call("GET", "/me/insights", me)["insights"] == []
    level = "Low" if row["level"] == "Medium" else "Medium"
    url = f"/risk-reviews/{row['result_id']}"
    body = {"decision": "Modified", "comments": "Private remark"}
    call("POST", url, token, 422, **body, level=row["level"])
    call("POST", url, token, **body, level=level)
    call("POST", url, token, 409, **body, level=level)

    estimate = next(
        e for e in call("GET", f"/patients/{patient_id}/risks",
                        token)["diseases"]["estimates"]
        if e["risk"] == row["risk"])
    assert (estimate["review_status"], estimate["doctor_level"],
            estimate["level"]) == ("Modified", level, row["level"])
    latest = call("GET", "/risk-feedback", token)["items"][0]
    assert (latest["patient_id"], latest["decision"],
            latest["doctor_level"]) == (patient_id, "Modified", level)

    answer = call("GET", "/me/insights", me)
    assert [(i["risk"], i["level"], i["risk_percent"], i["changed_by_doctor"])
            for i in answer["insights"]] == [(row["risk"], level, None, True)]
    assert "Private remark" not in str(answer)
    assert "not a diagnosis" in answer["note"]
    assert "New health insight" in notices(me)


def test_history_shows_model_results_only(care):
    token, _, patient_id, _, row = care
    runs = call("GET", f"/patients/{patient_id}/prediction-history", token)
    assert runs and all(run["estimates"] for run in runs)
    assert "synthetic" not in str(runs)
    current = next(r for r in runs if len(r["estimates"]) > 1
                   and r["is_current"])
    assert row["name"] in {e["name"] for e in current["estimates"]}


def test_suggestions(care):
    token, _, patient_id, me, _ = care
    base = f"/patients/{patient_id}/suggestions"
    # Look for a patient with at least two; the ill test patients have them.
    for patient in [patient_id] + [
            r["patient_id"] for r in waiting(token)["items"]]:
        base = f"/patients/{patient}/suggestions"
        found = [s for s in call("GET", base, token) if s["status"] == "Open"]
        if len(found) > 1:
            break
    assert "synthetic example" not in str(found)
    first, second = found[:2]
    call("POST", f"{base}/{first['key']}", token, 201, decision="Modified",
         action="My own plan")
    call("POST", f"{base}/{first['key']}", token, 409, decision="Accepted")
    call("POST", f"{base}/{second['key']}", token, 201, decision="Rejected",
         comments="Not needed")
    call("POST", f"{base}/unknown", token, 404, decision="Accepted")
    after = {s["key"]: s for s in call("GET", base, token)}
    assert after[first["key"]]["doctor_action"] == "My own plan"
    assert after[second["key"]]["status"] == "Rejected"
    if patient == patient_id:
        steps = call("GET", "/me/insights", me)["steps"]
        assert [s["action"] for s in steps] == ["My own plan"]


def test_notifications_are_private(care, admin):  # noqa: F811
    token, _, patient_id, me, _ = care
    call("POST", f"/patients/{patient_id}/follow-ups", token, 201,
         planned_date=SOON, purpose="Check")
    rows = call("GET", "/notifications", me, unread=True)["items"]
    assert rows[0]["title"] == "New follow-up"
    # Someone else cannot mark it as read.
    body = {"notification_id": rows[0]["notification_id"]}
    call("POST", "/notifications/read", token, 204, **body)
    assert call("GET", "/notifications", me, unread=True)["total"] == len(rows)
    call("POST", "/notifications/read", me, 204, **body)
    call("POST", "/notifications/read", me, 204)
    assert call("GET", "/notifications", me, unread=True)["total"] == 0
    counts = call("GET", "/notifications/summary", admin)
    assert sum(c["sent"] for c in counts) >= sum(c["seen"] for c in counts) > 0
    assert call("GET", "/notifications", admin)["total"] == 0
