"""Complete login tests. They create accounts and audit entries, so they
only run on a separate test server and never on the real database.

To run them, set HEALTHCARE_TEST_ADMIN and HEALTHCARE_TEST_PASSWORD, and
point HEALTHCARE_DB_PORT at a test server (not 3306).
"""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.config import get_settings
from backend.app.database import get_database
from backend.app.main import app


ADMIN = os.getenv("HEALTHCARE_TEST_ADMIN")
ADMIN_PASSWORD = os.getenv("HEALTHCARE_TEST_PASSWORD")
FINAL = "my-own-long-password"

pytestmark = pytest.mark.skipif(
    not (ADMIN and ADMIN_PASSWORD) or get_settings().db_port == 3306,
    reason="needs a separate test server",
)

client = TestClient(app)


def log_in(username, password):
    return client.post("/api/v1/auth/login",
                       data={"username": username, "password": password})


def headers(username, password):
    response = log_in(username, password)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_eight_characters_are_enough_and_spaces_do_not_matter(new_user):
    username, _ = new_user()
    first = headers(username, FINAL)
    change = lambda password: client.post(
        "/api/v1/auth/change-password", headers=first,
        json={"current_password": FINAL,
              "new_password": password}).status_code
    assert change("seven77") == 422
    assert change("eight888") == 204
    # The same password keeps working, also with a space in the username.
    for typed in (username, username, f" {username[:2]} {username[2:]} "):
        assert log_in(typed, "eight888").status_code == 200


@pytest.fixture(scope="module")
def admin():
    return headers(ADMIN, ADMIN_PASSWORD)


@pytest.fixture
def new_user(admin):
    def create(role="Nurse", doctor_id=None):
        username = f"u-{uuid4().hex[:12]}"
        response = client.post("/api/v1/users", headers=admin, json={
            "username": username, "full_name": "Flow Test", "role": role,
            "password": FINAL, "doctor_id": doctor_id,
        })
        assert response.status_code == 201, response.text
        assert "password" not in str(response.json())
        return username, response.json()["user_id"]
    return create


def test_the_password_from_the_admin_stays_until_it_is_changed(new_user):
    username, _ = new_user()
    for _ in range(2):
        old = headers(username, FINAL)
        assert client.get("/api/v1/patients", headers=old).status_code == 200
    body = {"current_password": "wrong-password", "new_password": "another-one"}
    url = "/api/v1/auth/change-password"
    assert client.post(url, headers=old, json=body).status_code == 400
    body["current_password"] = FINAL
    assert client.post(url, headers=old, json=body).status_code == 204
    # The old token and the old password both stop working.
    assert client.get("/api/v1/auth/me", headers=old).status_code == 401
    assert log_in(username, FINAL).status_code == 401
    new = headers(username, "another-one")
    assert client.get("/api/v1/patients", headers=new).status_code == 200


def test_logout_ends_every_session(new_user):
    username, _ = new_user()
    first, second = headers(username, FINAL), headers(username, FINAL)
    assert client.post("/api/v1/auth/logout",
                       headers=first).status_code == 204
    for token in (first, second):
        assert client.get("/api/v1/auth/me", headers=token).status_code == 401
    assert log_in(username, FINAL).status_code == 200


def test_the_website_login_cookie(new_user):
    username, _ = new_user()
    site = {"X-Requested-With": "website"}
    url = "/api/v1/auth/me"
    with TestClient(app) as browser:
        answer = browser.post(
            "/api/v1/auth/login", headers=site,
            data={"username": username, "password": FINAL})
        assert answer.status_code == 200
        # The page itself never sees the token.
        assert answer.json()["access_token"] is None
        cookie = answer.headers["set-cookie"].lower()
        for part in ("httponly", "samesite=strict", "path=/api"):
            assert part in cookie
        assert "max-age" not in cookie and "expires" not in cookie
        assert browser.get(url, headers=site).json()["username"] == username
        # Another site cannot add the header, so the cookie alone is refused.
        assert browser.get(url).status_code == 403
        assert browser.post("/api/v1/auth/logout").status_code == 403
        assert browser.get(
            url, headers={"Origin": "http://other.example", **site}
            ).headers.get("access-control-allow-origin") is None
        assert browser.options(url, headers={
            "Origin": "http://other.example",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-requested-with",
        }).headers.get("access-control-allow-origin") is None
        kept = browser.cookies["healthcare_session"]
        assert browser.post("/api/v1/auth/logout",
                            headers=site).status_code == 204
        assert "healthcare_session" not in browser.cookies
        # A copy of the cookie does not work after logging out either.
        assert client.get(url, headers={
            "Cookie": f"healthcare_session={kept}", **site}
            ).status_code == 401


def test_account_locks_after_five_failures(new_user, admin):
    username, user_id = new_user()
    unknown = log_in("nobody-here", "wrong-password")
    for _ in range(5):
        response = log_in(username, "wrong-password")
        assert response.status_code == 401
        assert response.json() == unknown.json()
    assert log_in(username, FINAL).status_code == 401
    assert client.post(
        f"/api/v1/users/{user_id}/reset-password", headers=admin,
        json={"password": "FirstLast"}).status_code == 200
    # It opens the pages at once, and again the next time.
    for _ in range(2):
        assert client.get("/api/v1/patients", headers=headers(
            username, "FirstLast")).status_code == 200


def test_lock_expires(new_user):
    username, user_id = new_user()
    for _ in range(5):
        log_in(username, "wrong-password")
    with get_database().transaction() as cursor:
        cursor.execute("UPDATE users SET Account_Locked_Until = "
                       "UTC_TIMESTAMP() - INTERVAL 1 SECOND "
                       "WHERE User_ID = %s", (user_id,))
    # The count restarts, so one more mistake does not lock it again.
    assert log_in(username, "wrong-password").status_code == 401
    assert log_in(username, FINAL).status_code == 200


def test_simultaneous_guesses_cannot_pass_the_limit(new_user):
    username, user_id = new_user()
    with ThreadPoolExecutor(20) as pool:
        list(pool.map(lambda _: log_in(username, "wrong-password"),
                      range(20)))
    row = get_database().fetch_one(
        "SELECT Failed_Login_Attempts AS n FROM users WHERE User_ID = %s",
        (user_id,))
    assert row["n"] == 5


def test_deactivated_user_is_logged_out(new_user, admin):
    username, user_id = new_user()
    token = headers(username, FINAL)
    url = f"/api/v1/users/{user_id}/status"
    assert client.patch(url, headers=admin, json={
        "account_status": "Inactive"}).status_code == 200
    assert client.get("/api/v1/auth/me", headers=token).status_code == 401
    assert log_in(username, FINAL).status_code == 401
    client.patch(url, headers=admin, json={"account_status": "Active"})
    assert client.get("/api/v1/auth/me", headers=token).status_code == 401
    assert log_in(username, FINAL).status_code == 200


def test_renaming_a_user(new_user, admin):
    username, user_id = new_user()
    token = headers(username, FINAL)
    url, new = f"/api/v1/users/{user_id}", f"r-{uuid4().hex[:12]}"
    changed = client.patch(url, headers=admin, json={
        "username": new, "full_name": " New Name "})
    assert changed.status_code == 200, changed.text
    assert changed.json()["full_name"] == "New Name"
    # Still logged in; the next login needs the new name.
    assert client.get("/api/v1/auth/me",
                      headers=token).json()["username"] == new
    assert log_in(username, FINAL).status_code == 401
    assert log_in(new, FINAL).status_code == 200
    assert client.patch(url, headers=admin,
                        json={"username": ADMIN}).status_code == 409
    entries = client.get("/api/v1/audit-log", headers=admin, params={
        "record_id": user_id, "action_type": "UPDATE"}).json()["items"]
    assert f"Changed username from {username} to {new}" in {
        e["action_description"] for e in entries}


def test_roles_and_system_status(admin):
    roles = {r["role"]: r for r in client.get(
        "/api/v1/roles", headers=admin).json()}
    assert roles["Admin"]["users"] and roles["Admin"]["can_manage_users"]
    assert not roles["Admin"]["can_view_patients"]
    # A patient has no general rights at all.
    assert not any(value for key, value in roles["Patient"].items()
                   if key.startswith("can_"))
    system = client.get("/api/v1/system", headers=admin).json()
    assert len(system["models"]) == 8
    assert all(m["file_present"] for m in system["models"])
    assert {"patients", "audit_log"} <= {t["name"] for t in system["tables"]}


def test_patient_directory_shows_nothing_medical(admin):
    url = "/api/v1/patient-directory"
    body = client.get(url, headers=admin,
                      params={"sort": "-age", "page_size": 100}).json()
    assert set(body["items"][0]) == {
        "patient_id", "first_name", "last_name", "age", "city", "status"}
    ages = [p["age"] for p in body["items"]]
    assert ages == sorted(ages, reverse=True)
    name = body["items"][0]["last_name"]
    found = client.get(url, headers=admin, params={"search": name}).json()
    assert 0 < found["total"] < body["total"]
    assert client.get(url, headers=admin,
                      params={"search": "%%"}).json()["total"] == 0
    patient = body["items"][0]["patient_id"]
    assert client.get(f"/api/v1/patients/{patient}",
                      headers=admin).status_code == 403
    latest = client.get("/api/v1/audit-log", headers=admin,
                        params={"action_type": "VIEW"}).json()["items"]
    assert "Opened the patient directory" in {
        e["action_description"] for e in latest}


def test_overview_and_alerts(new_user, admin):
    found = client.get("/api/v1/overview", headers=admin).json()
    assert len(found["days"]) == 30
    assert found["days"][-1]["day"] == found["admissions_until"]
    assert sum(d["count"] for d in found["departments"]) == sum(
        d["admissions"] for d in found["days"])
    assert 0 < found["doctors_available"] <= found["doctors"]
    assert 0 < found["beds"]["occupied"] < found["beds"]["total"]

    username, _ = new_user()
    for _ in range(5):
        log_in(username, "wrong-password")
    titles = {a["title"] for a in client.get(
        "/api/v1/alerts", headers=admin).json()}
    assert "Accounts locked after wrong passwords" in titles
    # A nurse is not told about accounts.
    nurse = headers(new_user("Nurse")[0], FINAL)
    assert not any("ccount" in a["title"] or "login" in a["title"]
                   for a in client.get("/api/v1/alerts",
                                       headers=nurse).json())


def test_changing_a_doctor(admin):
    doctor = client.get("/api/v1/doctors", headers=admin,
                        params={"page_size": 100}).json()["items"][-1]
    departments = client.get("/api/v1/departments", headers=admin).json()
    other = next(d["department_id"] for d in departments
                 if d["department_id"] != doctor["department_id"])
    url = f"/api/v1/doctors/{doctor['doctor_id']}"
    changed = client.patch(url, headers=admin, json={
        "department_id": other, "status": "On Leave"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["department_id"] == other
    assert changed.json()["status"] == "On Leave"
    assert changed.json()["last_name"] == doctor["last_name"]
    assert client.patch(url, headers=admin, json={
        "department_id": str(uuid4())}).status_code == 422
    assert client.patch(url, headers=admin, json={
        "status": "Retired"}).status_code == 422
    entries = client.get("/api/v1/audit-log", headers=admin, params={
        "record_id": doctor["doctor_id"]}).json()["items"]
    assert entries[0]["action_description"] == "Changed department, status"
    client.patch(url, headers=admin, json={
        "department_id": doctor["department_id"], "status": "Active"})


def test_user_summary(new_user, admin):
    def summary():
        return client.get("/api/v1/users/summary", headers=admin).json()
    before = summary()
    username, _ = new_user("Data Analyst")
    for _ in range(5):
        log_in(username, "wrong-password")
    after = summary()
    for name, change in (("active", 1), ("waiting_for_first_login", 1),
                         ("locked", 1)):
        assert after[name] == before[name] + change
    assert after["failed_logins"] >= before["failed_logins"] + 5
    assert sum(r["users"] for r in after["roles"]) == 1 + sum(
        r["users"] for r in before["roles"])


def test_admin_cannot_lock_themselves_out(admin):
    own_id = client.get("/api/v1/auth/me", headers=admin).json()["user_id"]
    assert client.patch(f"/api/v1/users/{own_id}/status", headers=admin,
                        json={"account_status": "Inactive"}
                        ).status_code == 400


def test_duplicate_username_and_unknown_doctor(new_user, admin):
    username, _ = new_user()
    body = {"username": username.upper(), "full_name": "X", "role": "Nurse",
            "password": FINAL}
    assert client.post("/api/v1/users", headers=admin,
                       json=body).status_code == 409
    body |= {"username": "another-doctor", "role": "Doctor",
             "doctor_id": str(uuid4())}
    assert client.post("/api/v1/users", headers=admin,
                       json=body).status_code == 422


def test_doctor_access_and_audit_trail(new_user, admin):
    row = get_database().fetch_one(
        "SELECT Patient_ID AS patient, Doctor_ID AS doctor "
        "FROM diagnoses LIMIT 1")
    username, user_id = new_user("Doctor", row["doctor"])
    token = headers(username, FINAL)
    own = client.get("/api/v1/patients", headers=token).json()["total"]
    everyone = client.get(
        "/api/v1/patients",
        headers=headers(new_user()[0], FINAL)).json()["total"]
    assert 0 < own < everyone
    url = f"/api/v1/patients/{row['patient']}"
    assert client.get(url, headers=token).status_code == 200
    assert client.get(url, headers=admin).status_code == 403

    entries = client.get("/api/v1/audit-log", headers=admin, params={
        "record_id": row["patient"], "username": username}).json()["items"]
    assert [e["action_type"] for e in entries] == ["VIEW"]
    actions = client.get("/api/v1/audit-log", headers=admin, params={
        "record_id": user_id}).json()["items"]
    assert {e["action_type"] for e in actions} == {"INSERT", "LOGIN"}


def test_audit_log_cannot_be_changed():
    for statement in ("DELETE FROM audit_log WHERE 1 = 0",
                      "UPDATE audit_log SET Username = 'x' WHERE 1 = 0",
                      "DELETE FROM users WHERE 1 = 0",
                      "UPDATE roles SET Can_Manage_Users = 1 WHERE 1 = 0",
                      "UPDATE patients SET City = 'x' WHERE 1 = 0"):
        with pytest.raises(Exception) as caught:
            with get_database().transaction() as cursor:
                cursor.execute(statement)
        assert caught.value.errno == 1142  # command denied
