"""Totals and model results, for every role. They identify no patient."""

import json
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache

from fastapi import APIRouter, HTTPException

from ..config import PROJECT_ROOT
from ..dependencies import DatabaseDep, not_deleted
from ..schemas import HospitalTotals, ModelReport, Totals
from .risks import DISEASES, READMISSION, from_model, risk_name


router = APIRouter(prefix="/analytics", tags=["Analytics"])

MODEL_DIR = PROJECT_ROOT / "models/trained"
# Counting takes a few seconds, so a result is reused for ten minutes.
KEEP_SECONDS = 600
# One lock for each result, so that one count does not hold up another.
_locks = defaultdict(threading.Lock)
_saved: dict = {}


def kept(name: str, db, count) -> dict:
    """The last result of a slow count, or a new one."""
    with _locks[name]:
        found = _saved.get(name)
        if (not found or found["database"] is not db
                or time.monotonic() - found["at"] > KEEP_SECONDS):
            found = _saved[name] = {
                "result": count(db), "database": db, "at": time.monotonic()}
        return found["result"]


def count_totals(db) -> dict:
    ages = db.fetch_all(
        f"""
        SELECT LEAST(FLOOR(TIMESTAMPDIFF(
                   YEAR, p.Date_of_Birth, CURDATE()) / 10), 8) AS decade,
               COUNT(*) AS patients
        FROM patients p WHERE {not_deleted('p')}
        GROUP BY decade ORDER BY decade
        """)
    rows = db.fetch_all(
        f"""
        SELECT LEFT(d.ICD10_Code, 3) AS code, r.Risk_Level AS level,
               r.Doctor_Review_Status = 'Pending' AS waiting,
               COUNT(*) AS results
        FROM disease_risk_predictions r
        JOIN diseases d ON d.Disease_ID = r.Disease_ID
        WHERE {from_model('r')} GROUP BY code, level, waiting
        """)
    # The number prefix finds these rows without reading the whole table.
    rows += db.fetch_all(
        f"""
        SELECT NULL AS code, m.AI_Risk_Level AS level,
               m.Doctor_Reviewed = 0 AS waiting, COUNT(*) AS results
        FROM patient_prediction_sessions_map m
        WHERE m.Mapping_Number LIKE 'ML-REA-%' AND {from_model('m')}
          AND m.AI_Risk_Level IN ('Medium', 'High')
        GROUP BY level, waiting
        """)
    found = defaultdict(lambda: {"waiting": 0, "reviewed": 0})
    for row in rows:
        found[row["code"], row["level"]][
            "waiting" if row["waiting"] else "reviewed"] += row["results"]
    results = []
    for (code, level), counts in found.items():
        risk, name = risk_name(code)
        results.append({"risk": risk, "name": name, "level": level, **counts})
    return {
        "counted_at": datetime.now().replace(microsecond=0),
        "patients": sum(row["patients"] for row in ages),
        "ages": [{
            "ages": ("80+" if row["decade"] == 8 else
                     f"{row['decade'] * 10}-{row['decade'] * 10 + 9}"),
            "patients": row["patients"]} for row in ages],
        "results": results,
    }


@router.get("/totals", response_model=Totals)
def totals(db: DatabaseDep):
    """Patients by age, and Medium and High results by risk."""
    return kept("totals", db, count_totals)


def count_hospital(db) -> dict:
    departments = {row["id"]: row["name"] for row in db.fetch_all(
        "SELECT dep.Department_ID AS id, dep.Department_Name AS name "
        "FROM departments dep")}
    # One pass over the admissions; names are added here, not by a join.
    admissions = db.fetch_all(
        f"""
        SELECT a.Department_ID AS department, YEAR(a.Admission_Date) AS year,
               a.Admission_Type AS admission_type, COUNT(*) AS admissions,
               COALESCE(SUM(a.Length_of_Stay), 0) AS days,
               MAX(a.Admission_Date) AS latest
        FROM admissions a WHERE {not_deleted('a')}
        GROUP BY department, year, admission_type
        """)
    # Read from an index alone. The API cannot delete a diagnosis.
    counts = db.fetch_all(
        "SELECT g.Disease_ID AS id, COUNT(*) AS found FROM diagnoses g "
        "GROUP BY g.Disease_ID")
    names = {row["id"]: row["name"] for row in db.fetch_all(
        "SELECT s.Disease_ID AS id, s.Disease_Name AS name "
        "FROM diseases s")}
    # The same disease can be listed under several ICD-10 codes.
    diagnoses = Counter()
    for row in counts:
        diagnoses[names[row["id"]]] += row["found"]
    latest = max((row.pop("latest") for row in admissions), default=None)
    return {
        "counted_at": datetime.now().replace(microsecond=0),
        "latest_admission": latest and latest.date(),
        "admissions": [{**row, "department": departments[row["department"]]}
                       for row in admissions],
        "genders": db.fetch_all(
            f"""
            SELECT p.Gender AS name, COUNT(*) AS count FROM patients p
            WHERE {not_deleted('p')} GROUP BY p.Gender ORDER BY count DESC
            """),
        "diagnoses": [{"name": name, "count": count}
                      for name, count in diagnoses.most_common(15)],
    }


@router.get("/hospital", response_model=HospitalTotals)
def hospital(db: DatabaseDep):
    """Admissions by year, department and type, and common diagnoses."""
    return kept("hospital", db, count_hospital)


def report(risk: str, name: str, details: dict, result: dict) -> dict:
    test = result["test"]
    low, high = test["auc_95_percent_range"]
    return {
        "risk": risk, "name": name, "data": details["data"]["name"],
        "test_records": details["data"]["test"], "auc": test["auc"],
        "auc_low": low, "auc_high": high,
        "recall_percent": 100 * test["recall"],
        "precision_percent": 100 * test["precision"],
        "levels": [{"level": row["level"],
                    "actual_percent": 100 * row["actual_rate"]}
                   for row in result["levels"]],
        "bands": [{"estimated_percent": 100 * row["predicted"],
                   "actual_percent": 100 * row["actual"]}
                  for row in result["calibration"]],
        "groups": [{"group": row["group"], "records": row["rows"],
                    "auc": row["auc"], "recall_percent": 100 * row["recall"]}
                   for row in result["groups"]],
    }


@lru_cache
def read_reports() -> list[dict]:
    def read(name):
        return json.loads(
            (MODEL_DIR / f"{name}.json").read_text(encoding="utf-8"))

    reports = []
    for risk, (_, name, _) in DISEASES.items():
        details = read(f"multi_disease_risk_v1/{risk}")
        reports.append(report(risk, name, details, details["results"]))
    details = read("readmission_risk_v1")
    reports.append(report("readmission", READMISSION, details,
                          details["results"]["app"]))
    return reports


@router.get("/models", response_model=list[ModelReport])
def models():
    """How well each model did on people it had not seen."""
    try:
        return read_reports()
    except OSError:
        raise HTTPException(
            503, "The model results are not available.") from None
