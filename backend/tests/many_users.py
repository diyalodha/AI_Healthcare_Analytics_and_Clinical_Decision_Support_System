"""Many users at once: every answer must be correct, and none may fail.

Started by run_all.py, on its temporary server only.
"""

import os
import random
import statistics
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx


USERS, SECONDS = 40, 12
PASSWORD = "load-test-password"


def main() -> int:
    base = os.environ["E2E_URL"] + "/api/v1"
    http = httpx.Client(
        base_url=base, timeout=30, trust_env=False,
        limits=httpx.Limits(max_connections=USERS))

    def log_in(username, password):
        answer = http.post("/auth/login", data={
            "username": username, "password": password})
        answer.raise_for_status()
        return {"Authorization": f"Bearer {answer.json()['access_token']}"}

    admin = log_in(os.environ["HEALTHCARE_TEST_ADMIN"],
                   os.environ["HEALTHCARE_TEST_PASSWORD"])
    doctors = http.get("/doctors", headers=admin).json()["items"]

    def create(role, doctor=None, patient=None):
        name = f"load-{uuid4().hex[:10]}"
        http.post("/users", headers=admin, json={
            "username": name, "full_name": "Load Test", "role": role,
            "temporary_password": "temporary-password",
            "doctor_id": doctor, "patient_id": patient}).raise_for_status()
        http.post("/auth/change-password",
                  headers=log_in(name, "temporary-password"),
                  json={"current_password": "temporary-password",
                        "new_password": PASSWORD}).raise_for_status()
        return log_in(name, PASSWORD)

    # Each doctor's own patients, to notice answers that get mixed up.
    people = []
    for doctor in doctors[:4]:
        token = create("Doctor", doctor["doctor_id"])
        own = {p["patient_id"] for page in (1, 2) for p in http.get(
            "/patients", headers=token,
            params={"page_size": 100, "page": page}).json()["items"]}
        people.append((token, own, "Doctor"))
    nurse = create("Nurse")
    everyone = {p["patient_id"] for p in http.get(
        "/patients", headers=nurse,
        params={"page_size": 100}).json()["items"]}
    people.append((nurse, everyone, "Nurse"))
    # Two patients, who may each see only themselves.
    logins = 0
    for patient in sorted(everyone):
        try:
            token = create("Patient", patient=patient)
        except httpx.HTTPStatusError as error:
            if error.response.status_code != 409:    # has a login already
                raise
            continue
        people.append((token, {patient}, "Patient"))
        logins += 1
        if logins == 2:
            break

    # Children, for example, have no disease estimates to play with.
    can_be_scored = {token["Authorization"]: next(
        p for p in sorted(own) if http.get(
            f"/patients/{p}/what-if", headers=token).status_code == 200)
        for token, own, role in people if role != "Patient"}

    times, codes, mixed = defaultdict(list), Counter(), 0
    end = time.monotonic() + SECONDS

    def work(number):
        nonlocal mixed
        token, own, role = people[number % len(people)]
        pick = random.Random(number)
        scored = can_be_scored.get(token["Authorization"], "none")
        while time.monotonic() < end:
            patient = pick.choice(sorted(own))
            path = pick.choice([
                "/me/profile", "/me/insights", "/me/doctors",
                "/notifications", "/appointments", f"/patients/{patient}",
                f"/patients/{patient}/allergies",
                f"/patients/{patient}/lab-results",
            ] if role == "Patient" else [
                "/patients", f"/patients/{patient}", "/appointments",
                f"/patients/{patient}/suggestions",
                f"/patients/{patient}/risks",
                f"/patients/{scored}/what-if?bmi={pick.randint(18, 45)}",
                f"/patients/{patient}/diagnoses",
                f"/patients/{patient}/lab-results", "/follow-ups",
                "/analytics/totals",
                *(["/risk-reviews"] if role == "Doctor" else [])])
            started = time.perf_counter()
            answer = http.get(path, headers=token)
            name = path.split("?")[0].replace(patient, "{id}")
            name = name.replace(scored, "{id}")
            times[name].append(time.perf_counter() - started)
            codes[answer.status_code] += 1
            if (path == f"/patients/{patient}"
                    and answer.json()["patient_id"] != patient):
                mixed += 1
            if role == "Doctor" and path in ("/patients", "/risk-reviews"):
                if not {p["patient_id"] for p in answer.json()["items"]
                        } <= own:
                    mixed += 1

    with ThreadPoolExecutor(USERS) as pool:
        list(pool.map(work, range(USERS)))

    total = sum(codes.values())
    print(f"{USERS} users at once: {total:,} requests in {SECONDS} seconds, "
          f"answers {dict(codes)}, wrong patients shown: {mixed}")
    for name, values in sorted(times.items()):
        values.sort()
        print(f"  {name:28}{len(values):6,}  middle "
              f"{statistics.median(values):5.2f}s  slowest 5% over "
              f"{values[int(len(values) * 0.95)]:5.2f}s")
    return 0 if set(codes) == {200} and not mixed else 1


if __name__ == "__main__":
    sys.exit(main())
