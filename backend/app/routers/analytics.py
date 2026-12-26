"""Totals and model results, for every role. They identify no patient."""

import json
import threading
import time
from collections import defaultdict
from datetime import datetime
from functools import lru_cache

from fastapi import APIRouter, HTTPException

from ..config import PROJECT_ROOT
from ..dependencies import DatabaseDep, not_deleted
from ..schemas import ModelReport, Totals
from .risks import DISEASES, READMISSION, from_model, risk_name


router = APIRouter(prefix="/analytics", tags=["Analytics"])

MODEL_DIR = PROJECT_ROOT / "models/trained"
# Counting takes a few seconds, so a result is reused for ten minutes.
KEEP_SECONDS = 600
_lock = threading.Lock()
_saved: dict = {}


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
    with _lock:
        if (not _saved or _saved["database"] is not db
                or time.monotonic() - _saved["at"] > KEEP_SECONDS):
            _saved.update(totals=count_totals(db), database=db,
                          at=time.monotonic())
        return _saved["totals"]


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
