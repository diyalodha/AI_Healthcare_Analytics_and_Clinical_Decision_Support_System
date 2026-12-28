"""Totals and model results, for every role. They identify no patient."""

import json
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from functools import lru_cache

from fastapi import APIRouter, HTTPException

from ..config import PROJECT_ROOT
from ..dependencies import DatabaseDep, not_deleted
from ..schemas import (
    AgeGroup, Exploration, HospitalTotals, LabTotals, MethodComparison,
    ModelReport, PredictionActivity, Stays, Totals,
)
from .risks import BY_WORDING, DISEASES, READMISSION, from_model, risk_name


router = APIRouter(prefix="/analytics", tags=["Analytics"])

MODEL_DIR = PROJECT_ROOT / "models/trained"
# Counting takes a few seconds, so a result is reused for ten minutes.
KEEP_SECONDS = 600
# Ten years of age as a number: 0, 1, and so on up to 8 for 80 and older.
DECADE = """LEAST(FLOOR(TIMESTAMPDIFF(
    YEAR, p.Date_of_Birth, CURDATE()) / 10), 8)"""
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


def in_parts(db, sql: str) -> list[dict]:
    """Rows of a count over a whole large table, made in 32 short parts.

    sql must limit an ID to a range with two parameters. The IDs are random
    hexadecimal text, so the parts are about equally large. Rows of the same
    group appear once for each part, and the caller adds them up.
    """
    edges = [f"{start:02x}" for start in range(0, 256, 8)] + ["g"]
    with ThreadPoolExecutor(3) as pool:
        return [row for rows in pool.map(
            lambda ends: db.fetch_all(sql, ends), zip(edges, edges[1:]))
            for row in rows]


def decades(rows) -> list[dict]:
    """Numbers for each ten years of age, with the ages in words."""
    return [{
        "ages": ("80+" if row["decade"] == 8 else
                 f"{row['decade'] * 10}-{row['decade'] * 10 + 9}"),
        "patients": row["patients"]} for row in rows]


def count_totals(db) -> dict:
    ages = db.fetch_all(
        f"""
        SELECT {DECADE} AS decade, COUNT(*) AS patients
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
        "ages": decades(ages),
        "results": results,
    }


@router.get("/totals", response_model=Totals)
def totals(db: DatabaseDep):
    """Patients by age, and Medium and High results by risk."""
    return kept("totals", db, count_totals)


def count_high_by_age(db) -> list[dict]:
    # A disease is only estimated for adults.
    return decades(db.fetch_all(
        f"""
        SELECT {DECADE} AS decade, COUNT(DISTINCT p.Patient_ID) AS patients
        FROM disease_risk_predictions r
        JOIN patients p ON p.Patient_ID = r.Patient_ID
        WHERE {from_model('r')} AND r.Risk_Level = 'High'
          AND {not_deleted('p')}
        GROUP BY decade ORDER BY decade
        """))


@router.get("/high-by-age", response_model=list[AgeGroup])
def high_by_age(db: DatabaseDep):
    """Patients with a High estimate for at least one disease, by age."""
    return kept("high by age", db, count_high_by_age)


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


def count_stays(db) -> dict:
    # A discharge is counted by its date. The status in the records still
    # says "Admitted" for half of the patients who have already left.
    rows = in_parts(
        db,
        f"""
        SELECT EXTRACT(YEAR_MONTH FROM a.Admission_Date) AS started,
               EXTRACT(YEAR_MONTH FROM a.Actual_Discharge_Date) AS ended,
               a.Length_of_Stay AS days, COUNT(*) AS found,
               MAX(a.Admission_Date) AS latest
        FROM admissions a
        WHERE a.Admission_ID >= %s AND a.Admission_ID < %s
          AND {not_deleted('a')}
        GROUP BY started, ended, days
        """)
    admissions, discharges, stays = Counter(), Counter(), Counter()
    for row in rows:
        admissions[row["started"]] += row["found"]
        if row["ended"]:
            discharges[row["ended"]] += row["found"]
        if row["days"] is not None:
            stays[row["days"]] += row["found"]
    latest = max((row["latest"] for row in rows), default=None)
    return {
        "counted_at": datetime.now().replace(microsecond=0),
        "latest_admission": latest and latest.date(),
        "months": [{"month": date(month // 100, month % 100, 1),
                    "admissions": admissions[month],
                    "discharges": discharges[month]}
                   for month in sorted(admissions | discharges)],
        "stays": [{"days": days, "admissions": found}
                  for days, found in sorted(stays.items())],
    }


@router.get("/stays", response_model=Stays)
def stays(db: DatabaseDep):
    """Admissions and discharges by month, and how long patients stayed."""
    return kept("stays", db, count_stays)


def count_lab_results(db) -> dict:
    rows = in_parts(
        db,
        f"""
        SELECT l.Lab_Test_ID AS id, YEAR(l.Test_Date) AS year,
               COUNT(*) AS results,
               COALESCE(SUM(l.Numeric_Result_Value
                            < l.Reference_Min_Value), 0) AS below,
               COALESCE(SUM(l.Numeric_Result_Value
                            > l.Reference_Max_Value), 0) AS above
        FROM lab_results l
        WHERE l.Lab_Result_ID >= %s AND l.Lab_Result_ID < %s
          AND {not_deleted('l')}
        GROUP BY id, year
        """)
    names = {row["id"]: row["name"] for row in db.fetch_all(
        "SELECT t.Lab_Test_ID AS id, t.Test_Name AS name FROM lab_tests t")}
    sums = defaultdict(Counter)
    for row in rows:
        sums[names[row["id"]], row["year"]].update(
            {key: int(row[key]) for key in ("results", "below", "above")})
    return {
        "counted_at": datetime.now().replace(microsecond=0),
        "counts": [{"test": test, "year": year, "results": found["results"],
                    "below": found["below"], "above": found["above"]}
                   for (test, year), found in sorted(sums.items())],
    }


@router.get("/lab", response_model=LabTotals)
def lab(db: DatabaseDep):
    """Lab results outside their normal range, by test and year."""
    return kept("lab results", db, count_lab_results)


def count_predictions(db) -> dict:
    runs = db.fetch_all(
        f"""
        SELECT s.Prediction_Type AS type, s.Model_Version AS version,
               COUNT(*) AS patients, MAX(s.Prediction_Date) AS latest
        FROM prediction_sessions s
        WHERE s.Prediction_Type IN ('Disease Risk', 'Readmission Risk')
          AND {from_model('s')}
        GROUP BY type, version ORDER BY type, version
        """)
    return {
        "counted_at": datetime.now().replace(microsecond=0),
        "runs": [{**row, "estimates": (
            "diseases" if row["type"] == "Disease Risk" else "readmission")}
            for row in runs]}


@router.get("/predictions", response_model=PredictionActivity)
def predictions(db: DatabaseDep):
    """When the models last ran, and how often doctors agreed."""
    answers = db.fetch_all(
        """
        SELECT f.Predicted_Disease AS name,
               SUM(f.Feedback_Category = 'Accurate') AS agreed,
               SUM(f.Feedback_Category = 'Partially Accurate') AS changed,
               SUM(f.Feedback_Category = 'Incorrect') AS disagreed
        FROM ai_feedback f GROUP BY name ORDER BY COUNT(*) DESC, name
        """)
    return {
        **kept("predictions", db, count_predictions),
        # Feedback on a readmission result names no disease.
        "answers": [{**row, "name": row["name"] or READMISSION,
                     "risk": BY_WORDING.get(row["name"], "readmission")}
                    for row in answers]}


def report(risk: str, name: str, version: str, details: dict,
           result: dict) -> dict:
    test = result["test"]
    low, high = test["auc_95_percent_range"]
    return {
        "risk": risk, "name": name, "data": details["data"]["name"],
        "test_records": details["data"]["test"], "auc": test["auc"],
        "auc_low": low, "auc_high": high,
        "recall_percent": 100 * test["recall"],
        "precision_percent": 100 * test["precision"],
        "specificity_percent": 100 * test["specificity"],
        "accuracy_percent": 100 * test["accuracy"],
        "accuracy_if_always_no_percent": 100 * test["accuracy_if_always_no"],
        "f1": test["f1"], "confusion": test["confusion"],
        "version": version, "trained_on": details["trained_on"],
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
        reports.append(report(risk, name, "multi_disease_risk_v1", details,
                              details["results"]))
    details = read("readmission_risk_v1")
    reports.append(report("readmission", READMISSION, "readmission_risk_v1",
                          details, details["results"]["app"]))
    return reports


@router.get("/models", response_model=list[ModelReport])
def models():
    """How well each model did on people it had not seen."""
    try:
        return read_reports()
    except OSError:
        raise HTTPException(
            503, "The model results are not available.") from None


@lru_cache
def read_comparison() -> list[dict]:
    found = json.loads((MODEL_DIR / "comparison.json").read_text("utf-8"))
    in_use = {risk: f"multi_disease_risk_v1/{risk}" for risk in DISEASES}
    in_use["readmission"] = "readmission_risk_v1"
    result = []
    for risk, methods in found["results"].items():
        details = json.loads(
            (MODEL_DIR / f"{in_use[risk]}.json").read_text("utf-8"))
        # Results of other models must not appear beside the ones in use.
        if details["model_sha256"] != found["models"][risk]:
            raise ValueError("The comparison is out of date.")
        result.append({
            "risk": risk,
            "name": DISEASES[risk][1] if risk in DISEASES else READMISSION,
            "network_layers": methods["neural_network"]["layers"],
            "methods": [{
                "method": method, "auc": row["test"]["auc"],
                "f1": row["test"]["f1"],
                **{f"{key}_percent": 100 * row["test"][key]
                   for key in ("accuracy", "precision", "recall")},
            } for method, row in methods.items()]})
    return result


@router.get("/comparison", response_model=list[MethodComparison])
def comparison():
    """The method in use beside gradient boosting and a neural network."""
    try:
        return read_comparison()
    except (OSError, KeyError, ValueError):
        raise HTTPException(
            503, "The comparison is not available. Run "
                 "backend.ml.compare_methods.") from None


@lru_cache
def read_exploration() -> dict:
    found = json.loads((MODEL_DIR / "exploration.json").read_text("utf-8"))
    return {**found, "names": {
        risk: name for risk, (_, name, _) in DISEASES.items()}}


@router.get("/exploration", response_model=Exploration)
def exploration():
    """The real public data the models learned from, as counts."""
    try:
        return read_exploration()
    except (OSError, ValueError):
        raise HTTPException(
            503, "The data is not available. Run "
                 "backend.ml.explore_data.") from None
