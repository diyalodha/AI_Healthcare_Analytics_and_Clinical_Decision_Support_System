"""
Score the project's patients with the trained models and save the results.

Run from the project root:
    .venv\\Scripts\\python.exe -m backend.ml.predict_patients
        checks and prints a summary; changes nothing
    .venv\\Scripts\\python.exe -m backend.ml.predict_patients --apply
        also saves the results

What is scored:
    multi_disease_risk  adults, for each of seven diseases that is not
                        already recorded for them
    readmission_risk    the latest finished hospital stay of each adult with
                        a recorded diabetes diagnosis, as of its last day

A patient is left out when an input is missing, impossible or outside what
the model was trained on. Nothing is guessed or filled in.

What is saved, in one transaction (all or nothing):
    model_training_datasets, ai_model_history, model_performance_log
    prediction_sessions and patient_prediction_sessions_map
        (one row per patient and model, listing every estimate)
    disease_risk_predictions
        (one row with reasons for each disease at Medium or High risk)
    explainable_ai_results and patient_explainable_ai_results_map
        (readmission)
Every row has Created_By = 'ML_MODEL', which separates it from the
synthetic example predictions. A model version that is already saved is
skipped. Results of the older diabetes_risk_v1 are kept, but marked as
inactive, because the multi-disease model replaces it.

The models learned from real people, but the patients are synthetic, so
the results demonstrate the system. They are not medical findings.
"""

import argparse
import getpass
import json
import sys
import time
from collections import Counter
from datetime import date, datetime
from functools import lru_cache
from itertools import count as counting
from uuid import NAMESPACE_URL, uuid5

from . import common  # first, because it limits the number of threads

import mysql.connector
import numpy as np
import pandas as pd

from .train_multi_disease_risk import DISEASES, load_models
from .train_readmission_risk import MOST_PRIOR_STAYS


DATABASE = "healthcare_ai_db"
CREATED_BY = "ML_MODEL"
BATCH = 1000
# "Ever told you had" in the survey: a diagnosis that was confirmed, even
# if it has been resolved, but not one still under evaluation.
KNOWN = "('Confirmed', 'Resolved')"
# ICD-10 codes of the seven diseases, with the wording used for doctors.
CONDITIONS = {
    "Hypertension": (["I10"], "high blood pressure"),
    "HeartDisease": (["I25"], "coronary heart disease"),
    "Stroke": (["I63"], "stroke"),
    "Diabetes": (["E11", "E10"], "diabetes"),
    "COPD": (["J44"], "COPD"),
    "Asthma": (["J45"], "asthma"),
    "KidneyDisease": (["N18"], "chronic kidney disease"),
}
MULTI, READMISSION = "multi_disease_risk_v1", "readmission_risk_v1"
REPLACED = ("diabetes_risk", "v1")

MODELS = {
    MULTI: {
        "title": "Multi-disease risk", "short": "DIS",
        "type": "Disease Risk",
        "dataset_version": "BRFSS 2023", "dataset_source": None,
        "source_name": "Centers for Disease Control and Prevention (CDC)",
        "purpose": "Estimate which of seven diseases a person may have",
    },
    READMISSION: {
        "title": "30-day readmission risk", "short": "REA",
        "type": "Readmission Risk",
        "dataset_version": "UCI 296", "dataset_source": "Hospital_Records",
        "source_name": "UCI Machine Learning Repository",
        "purpose": "Estimate who may be readmitted within 30 days",
    },
}


# ============================================================
# INPUTS FROM PATIENT RECORDS
# ============================================================

CODES = [code for listed, _ in CONDITIONS.values() for code in listed]
# {one} is empty for all patients, or limits the query to one patient.
PATIENTS_SQL = """
    SELECT p.Patient_ID AS id, p.Date_of_Birth AS born, p.Gender AS gender,
           p.BMI + 0E0 AS BMI, p.Smoking_Status AS smoking
    FROM patients p
    WHERE COALESCE(p.Is_Deleted, 0) = 0
      AND COALESCE(p.Status, 'Active') <> 'Deceased' {one}
    ORDER BY p.Patient_ID
"""
# Records dated before the patient's birth cannot be trusted.
KNOWN_SQL = f"""
    SELECT DISTINCT d.Patient_ID AS id, LEFT(s.ICD10_Code, 3) AS code
    FROM diagnoses d
    JOIN diseases s ON s.Disease_ID = d.Disease_ID
    JOIN patients p ON p.Patient_ID = d.Patient_ID
    WHERE LEFT(s.ICD10_Code, 3) IN ({', '.join(f"'{c}'" for c in CODES)})
      AND d.Diagnosis_Status IN {KNOWN}
      AND COALESCE(d.Is_Deleted, 0) = 0
      AND d.Diagnosis_Date >= p.Date_of_Birth {{one}}
"""


def years_between(born: pd.Series, day) -> pd.Series:
    """Completed years of age on a day."""
    day = pd.to_datetime(pd.Series(day, index=born.index))
    before = (day.dt.month * 100 + day.dt.day
              < born.dt.month * 100 + born.dt.day)
    return day.dt.year - born.dt.year - before.astype(int)


def read(connection, sql: str, dates=()) -> pd.DataFrame:
    cursor = connection.cursor()
    cursor.execute(sql)
    names = [c[0] for c in cursor.description]
    parts = []
    while rows := cursor.fetchmany(20_000):
        parts.append(pd.DataFrame(rows, columns=names))
    cursor.close()
    frame = (pd.concat(parts, ignore_index=True) if parts
             else pd.DataFrame(columns=names))
    for column in dates:
        frame[column] = pd.to_datetime(frame[column])
    return frame


def load_patients(connection) -> pd.DataFrame:
    return with_diseases(
        read(connection, PATIENTS_SQL.format(one=""), ["born"]),
        read(connection, KNOWN_SQL.format(one="")))


def with_diseases(patients: pd.DataFrame, known: pd.DataFrame):
    """Add a 0/1 column for each disease to the patients."""
    patients = patients.set_index("id")
    for name, (listed, _) in CONDITIONS.items():
        patients[name] = patients.index.isin(
            known.loc[known["code"].isin(listed), "id"]).astype(int)
    patients["Sex"] = patients["gender"].map({"Female": 0, "Male": 1})
    return patients


def keep(frame: pd.DataFrame, rules, skipped: Counter) -> pd.DataFrame:
    """Apply (reason, rows to keep) in order and count what is left out."""
    for reason, test in rules:
        good = test(frame).fillna(False).astype(bool)
        skipped[reason] += int((~good).sum())
        frame = frame[good]
    return frame


def disease_inputs(patients: pd.DataFrame, today: date, details: dict):
    skipped = Counter()
    low, high = details["input_range"]["BMI"]
    x = patients.assign(years=years_between(patients["born"], today))
    x = keep(x, [
        ("under 18", lambda f: f["years"] >= 18),
        ("no usable BMI", lambda f: f["BMI"].between(low, high)),
        ("no smoking status", lambda f: f["smoking"].notna()),
        ("gender not in the training data", lambda f: f["Sex"].notna()),
        ("all seven diseases already recorded",
            lambda f: f[list(DISEASES)].sum(axis=1) < len(DISEASES)),
    ], skipped)
    return x.assign(
        Smoking=x["smoking"],
        # Survey age groups: 1 is 18-24, 2 is 25-29, ... 13 is 80 or older.
        Age=((x["years"] - 20) // 5 + 1).clip(1, 13).astype(int),
        Sex=x["Sex"].astype(int),
        BMI=x["BMI"].astype(float),
    ), skipped


def readmission_inputs(connection, patients, today: date, details: dict):
    skipped = Counter()
    ill = patients[patients["Diabetes"] == 1]
    stays = read(connection, f"""
        SELECT a.Patient_ID AS patient, a.Admission_ID AS admission,
               a.Admission_Date AS start, a.Actual_Discharge_Date AS end,
               a.Admission_Type AS kind, a.Current_Status AS status,
               a.Length_of_Stay AS DaysInHospital
        FROM admissions a
        JOIN (
            SELECT DISTINCT d.Patient_ID FROM diagnoses d
            JOIN diseases s ON s.Disease_ID = d.Disease_ID
            WHERE LEFT(s.ICD10_Code, 3) IN ('E10', 'E11')
              AND d.Diagnosis_Status IN {KNOWN}
        ) k ON k.Patient_ID = a.Patient_ID
        WHERE COALESCE(a.Is_Deleted, 0) = 0
    """, ["start", "end"])
    stays = stays[stays["patient"].isin(ill.index)]
    stays = stays.join(ill[["born", "Sex"]], on="patient")
    stays = stays[stays["start"] >= stays["born"]]
    stays = stays.sort_values(["patient", "start", "admission"])

    # Earlier stays that began in the year before each stay.
    count = np.zeros(len(stays), dtype=int)
    people = stays["patient"].to_numpy()
    starts = stays["start"].to_numpy("datetime64[s]")
    year = np.timedelta64(365 * 86400, "s")
    for back in range(1, len(stays)):
        near = ((people[back:] == people[:-back])
                & (starts[back:] - starts[:-back] <= year)
                & (starts[back:] > starts[:-back]))
        if not (people[back:] == people[:-back]).any():
            break
        count[back:] += near
    stays["PriorInpatient"] = np.minimum(count, MOST_PRIOR_STAYS)

    last = stays.drop_duplicates("patient", keep="last").set_index("patient")
    skipped["no usable hospital stay"] = len(ill) - len(last)
    low, high = details["input_range"]["DaysInHospital"]
    last["years"] = years_between(last["born"], last["end"])
    last = keep(last, [
        ("latest stay not finished", lambda f: (f["status"] == "Discharged")
            & (f["end"] <= pd.Timestamp(today))),
        ("under 18", lambda f: f["years"] >= 18),
        ("stay longer than the training data",
            lambda f: f["DaysInHospital"].between(low, high)),
        ("gender not in the training data", lambda f: f["Sex"].notna()),
    ], skipped)
    last.index.name = "id"
    return last.assign(
        Age=(last["years"] // 10 * 10).clip(upper=90).astype(int),
        Sex=last["Sex"].astype(int),
        Emergency=last["kind"].map({"Emergency": "yes", "Routine": "no",
                                    "Referral": "no"}).fillna("unknown"),
        DaysInHospital=last["DaysInHospital"].astype(int),
        when=last["end"],
    ), skipped


# ============================================================
# PREDICTIONS AND EXPLANATIONS
# ============================================================

def survey_age(code: int) -> str:
    if code == 1:
        return "18-24"
    return "80 or older" if code == 13 else (
        f"{code * 5 + 15}-{code * 5 + 19}")


def describe(feature: str, value, survey: bool) -> str:
    """An input in words, for the doctor."""
    if feature in CONDITIONS:
        return f"{'' if value else 'no '}{CONDITIONS[feature][1]} recorded"
    if feature == "Age":
        if survey:
            return f"age {survey_age(value)}"
        return "age 90 or older" if value == 90 else f"age {value}-{value + 9}"
    return {
        "Sex": lambda: "male" if value else "female",
        "BMI": lambda: f"BMI {value:.1f}",
        "Smoking": lambda: {"Never": "never smoked",
                            "Former": "former smoker",
                            "Current": "current smoker"}[value],
        "Emergency": lambda: ("emergency admission" if value == "yes"
                              else "not an emergency admission"),
        "DaysInHospital": lambda: f"{value} days in hospital",
        "PriorInpatient": lambda: f"{value} other hospital stays in the "
                                  "year before",
    }[feature]()


def predict(bundle: dict, x: pd.DataFrame, explain_low=True) -> pd.DataFrame:
    """Risk, level and reasons for every row of inputs. The reasons of Low
    results can be left out, to save time and space."""
    features, model = bundle["features"], bundle["model"]
    risk = model.predict_proba(x[features])[:, 1]
    found = pd.DataFrame({
        "risk": risk, "level": common.risk_level(risk, bundle)},
        index=x.index)

    x = x if explain_low else x[found["level"] != "Low"]
    if x.empty:
        return found.assign(raises=None, lowers=None, shap=None, top=None)
    shap = common.explain(bundle, x)
    # Every prediction must equal the average plus its reasons.
    average = (bundle["average_row"] @ model[-1].coef_[0]
               + model[-1].intercept_[0])
    risk = found.loc[x.index, "risk"]
    if not np.allclose(np.log(risk / (1 - risk)),
                       average + shap.sum(axis=1), atol=1e-6):
        raise RuntimeError("The explanations do not match the predictions.")

    survey = "Smoking" in features
    values = {f: x[f].tolist() for f in features}
    effects = shap.to_numpy()
    order = np.argsort(-np.abs(effects), axis=1)
    reasons = []
    for row in range(len(x)):
        up, down, numbers = [], [], {}
        for i in order[row]:
            feature, effect = features[i], effects[row, i]
            numbers[feature] = round(float(effect), 4)
            if abs(effect) >= 0.05:      # too small to mention
                (up if effect > 0 else down).append(
                    describe(feature, values[feature][row], survey))
        reasons.append(("; ".join(up) or "none", "; ".join(down) or "none",
                        json.dumps(numbers), features[order[row, 0]]))
    return found.join(pd.DataFrame(
        reasons, columns=["raises", "lowers", "shap", "top"], index=x.index))


def predict_diseases(bundle: dict, x: pd.DataFrame) -> dict:
    """Estimate each disease for the patients who do not have it recorded."""
    return {disease: predict(part, x[x[disease] == 0], explain_low=False)
            for disease, part in bundle["diseases"].items()}


def explain_one(patients, known, disease: str, day: date):
    """Repeat one patient's estimate as of a day, with its reasons.

    Used by the API for Low results, whose reasons are not saved. Returns
    the result and the average risk, or None if it can no longer be made.
    """
    bundle, details = saved_models()
    x, _ = disease_inputs(with_diseases(patients, known), day, details)
    if x.empty or x[disease].iloc[0]:
        return None
    part = bundle["diseases"][disease]
    return next(predict(part, x).itertuples()), part["average_risk"]


def what_if(patients, known, day: date, age=None, bmi=None, smoking=None,
            switched=()):
    """One patient's estimates as recorded, and with some inputs changed.

    switched: diseases to treat as recorded if they are not, or as not
    recorded if they are. Returns the inputs used and, for each disease,
    (risk, level) before and after; None where the disease is recorded.
    Returns None if the patient cannot be scored.
    """
    bundle, details = saved_models()
    now, _ = disease_inputs(with_diseases(patients, known), day, details)
    if now.empty:
        return None
    then = now.copy()
    if age is not None:
        then["Age"] = min(max((age - 20) // 5 + 1, 1), 13)
    if bmi is not None:
        then["BMI"] = float(bmi)
    if smoking is not None:
        then["Smoking"] = smoking
    for disease in switched:
        then[disease] = 1 - then[disease]

    def score(part, x):
        risk = part["model"].predict_proba(x[part["features"]])[:, 1]
        return float(risk[0]), str(common.risk_level(risk, part)[0])

    return now.iloc[0], {
        disease: (None if now[disease].iloc[0] else score(part, now),
                  None if then[disease].iloc[0] else score(part, then),
                  part["average_risk"])
        for disease, part in bundle["diseases"].items()}


saved_models = lru_cache(load_models)


def explanation(what: str, row, average: float) -> str:
    return (f"Estimated risk of {what}: {row.risk:.1%}. The average in the "
            f"training data is {average:.1%}. Raises the risk: {row.raises}. "
            f"Lowers the risk: {row.lowers}.")


# ============================================================
# SAVING
# ============================================================

def insert(cursor, table: str, rows: list[dict]) -> None:
    columns = list(rows[0])
    sql = (f"INSERT INTO `{table}` ({', '.join(f'`{c}`' for c in columns)}) "
           f"VALUES ({', '.join(['%s'] * len(columns))})")
    for start in range(0, len(rows), BATCH):
        cursor.executemany(sql, [tuple(row[c] for c in columns)
                                 for row in rows[start:start + BATCH]])


def new_id(*parts) -> str:
    return str(uuid5(NAMESPACE_URL, "healthcare-ai/" + "/".join(parts)))


def numbered_ids(*parts):
    """IDs that count up. MySQL saves them much faster than random ones."""
    start = new_id(*parts)[:24]
    return (f"{start}{number:012x}" for number in counting(1))


def save_model(cursor, name: str, details: dict, predictions: int) -> str:
    """Record the training data, the model version and its test results."""
    info, data = MODELS[name], details["data"]
    # One set of results per disease, or one for readmission.
    results = (details["results"] if name == MULTI
               else {info["title"]: details["results"]["app"]})
    features = list(dict.fromkeys(
        f for r in results.values() for f in r["features"]))
    model_id = new_id(name, "model")
    model, model_version = name.rsplit("_", 1)
    trained = datetime.fromisoformat(details["trained_on"])
    note = ("Trained on real public data and tested on people not used for "
            "training. Not for clinical use.")

    def scores(test: dict) -> dict:
        """Percentages, as the tables expect."""
        return {
            "Accuracy": 100 * test["accuracy"],
            "Precision_Score": 100 * test["precision"],
            "Recall_Score": 100 * test["recall"], "F1_Score": 100 * test["f1"],
            "ROC_AUC": 100 * test["auc"], "Log_Loss": test["log_loss"],
        }

    # One result describes one model; the average of seven would not.
    overall = (scores(next(iter(results.values()))["test"])
               if len(results) == 1 else {})
    tested = "; ".join(f"{d} {r['test']['auc']:.3f}"
                       for d, r in results.items())
    dataset_id = new_id(name, "dataset")
    insert(cursor, "model_training_datasets", [{
        "Dataset_ID": dataset_id, "Dataset_Name": data["name"],
        "Dataset_Version": info["dataset_version"],
        "Dataset_Description": f"Real public data, "
                               f"{data.get('url') or data['doi']}",
        "Dataset_Type": "Real", "Source_Name": info["source_name"],
        "Source_Type": ("Hospital Records" if info["dataset_source"]
                        else None),
        "Data_Source": info["dataset_source"],
        "Number_Of_Records": data["rows"],
        "Number_Of_Features": len(features),
        "Target_Column": details["target"],
        "Feature_List": ", ".join(features),
        "Missing_Value_Percentage": None, "Duplicate_Record_Count": None,
        "Train_Test_Split_Ratio": "60/20/20",
        "Storage_Path": data["file"], "File_Format": "CSV",
        "Checksum_Hash": data["sha256"], "Used_For_Model": model,
        "Model_Version": model_version, "Dataset_Purpose": info["purpose"],
        "Created_By": CREATED_BY,
    }])
    insert(cursor, "ai_model_history", [{
        "Model_History_ID": model_id, "Model_Name": model,
        "Model_Version": model_version, "Model_Display_Name": info["title"],
        "Algorithm_Name": "Logistic regression",
        "Framework": f"scikit-learn {details['packages']['scikit-learn']}",
        "Model_File_Name": (f"{name}/ (one file per disease)"
                            if name == MULTI else f"{name}.joblib"),
        "Training_Date": trained,
        "Dataset_Name": data["name"],
        "Dataset_Version": info["dataset_version"],
        "Dataset_Size": data["rows"], "Training_Record_Count": data["train"],
        "Validation_Record_Count": data["validation"],
        "Test_Record_Count": data["test"],
        "Feature_Count": len(features),
        "Target_Variable": details["target"], "Random_Seed": details["seed"],
        **overall,
        "Deployment_Status": "Testing", "Prediction_Count": predictions,
        "Explainability_Method": "SHAP", "Supports_SHAP": 1,
        "Model_Description": info["purpose"],
        "Remarks": f"{note} Test AUC: {tested}. File SHA-256: "
                   f"{details['model_sha256']}",
        "Data_Source": info["dataset_source"], "Created_By": CREATED_BY,
    }])
    insert(cursor, "model_performance_log", [{
        "Performance_Log_ID": new_id(name, "test", title),
        "Dataset_ID": dataset_id,
        "Model_Name": model, "Model_Version": model_version,
        "Algorithm": "Logistic regression",
        "Evaluation_Dataset": f"{data['name']}: {data['test']:,} test rows",
        "Training_Date": trained, "Training_Record_Count": data["train"],
        "Feature_Count": len(result["features"]), **scores(result["test"]),
        "Validation_Method": "Separate test set (20%)",
        "Model_Status": "Testing", "Data_Source": info["dataset_source"],
        "Notes": f"{title}. {note}", "Created_By": CREATED_BY,
    } for title, result in results.items()])
    return model_id


def shared_values(name: str) -> dict:
    model, model_version = name.rsplit("_", 1)
    return {"Model_Name": model, "Model_Version": model_version,
            "Dataset_Version": MODELS[name]["dataset_version"],
            "Created_By": CREATED_BY}


def save_diseases(cursor, model_id, bundle, x, found, diseases) -> int:
    """Save one session per patient; return the number of detailed rows."""
    shared, now = shared_values(MULTI), datetime.now().replace(microsecond=0)
    ids = {kind: numbered_ids(MULTI, kind)
           for kind in ("session", "map", "risk")}
    averages = {d: b["average_risk"] for d, b in bundle["diseases"].items()}
    lookup = {d: {row.Index: row for row in f.itertuples()}
              for d, f in found.items()}
    order = {"High": 0, "Medium": 1, "Low": 2}
    sessions, maps, risks, detailed = [], [], [], 0

    for number, patient in enumerate(x.index, start=1):
        estimates = [(d, rows[patient]) for d, rows in lookup.items()
                     if patient in rows]
        # Most notable first: by level, then compared with the average.
        estimates.sort(key=lambda e: (
            order[e[1].level], -e[1].risk / averages[e[0]]))
        first, top = estimates[0]
        code = f"ML-DIS-v1-{number:07d}"
        session = next(ids["session"])
        sessions.append({
            "Prediction_Session_ID": session, "Patient_ID": patient,
            "Prediction_Number": code, "Prediction_Date": now,
            "Prediction_Type": "Disease Risk",
            "Prediction_Status": "Completed", "AI_Model_ID": model_id,
            "Prediction_Count": len(estimates),
            "Prediction_Score": round(100 * top.risk, 2),
            "Risk_Level": top.level, "Explainability_Status": "Generated",
            "Input_Feature_Count": len(bundle["diseases"][first]["features"]),
            **shared,
        })
        maps.append({
            "Patient_Prediction_Map_ID": next(ids["map"]),
            "Patient_ID": patient, "Prediction_Session_ID": session,
            "Disease_ID": diseases[first][0], "Mapping_Number": code,
            "Prediction_Type": "Disease Risk",
            "Predicted_Disease": diseases[first][1],
            "Prediction_Result": "; ".join(
                f"{CONDITIONS[d][1]} {row.risk:.1%} ({row.level})"
                for d, row in estimates),
            "AI_Risk_Level": top.level,
            "Risk_Factors": None if top.level == "Low" else top.raises,
            **shared,
        })
        for rank, (disease, row) in enumerate(estimates, start=1):
            if row.level == "Low":
                break
            risk = round(100 * row.risk, 2)
            detailed += 1
            risks.append({
                "Risk_Prediction_ID": next(ids["risk"]),
                "Patient_ID": patient, "Prediction_Session_ID": session,
                "Disease_ID": diseases[disease][0],
                "Prediction_Number": f"{code}-{rank}",
                "Prediction_Date": now, "Risk_Level": row.level,
                "Risk_Probability": risk, "Prediction_Score": risk,
                "Risk_Rank": rank, "Predicted_Disease_Status": "At Risk",
                "Feature_Count": len(bundle["diseases"][disease]["features"]),
                "Important_Features": row.shap, "Explanation_Method": "SHAP",
                "AI_Explanation": explanation(
                    CONDITIONS[disease][1], row, averages[disease]),
                **shared,
            })
        if len(sessions) == 5 * BATCH or number == len(x):
            insert(cursor, "prediction_sessions", sessions)
            insert(cursor, "patient_prediction_sessions_map", maps)
            if risks:
                insert(cursor, "disease_risk_predictions", risks)
            print(f"    {number:,} of {len(x):,} patients", flush=True)
            sessions, maps, risks = [], [], []
    return detailed


def save_readmissions(cursor, model_id, x, found, average) -> None:
    shared = shared_values(READMISSION)
    now = datetime.now().replace(microsecond=0)
    ids = {kind: numbered_ids(READMISSION, kind)
           for kind in ("session", "map", "reason", "xai")}
    sessions, maps, reasons, reason_maps = [], [], [], []
    for number, (row, admission, when) in enumerate(
        zip(found.itertuples(), x["admission"], x["when"]), start=1
    ):
        patient, risk = row.Index, round(100 * row.risk, 2)
        code, session = f"ML-REA-v1-{number:07d}", next(ids["session"])
        sessions.append({
            "Prediction_Session_ID": session, "Patient_ID": patient,
            "Prediction_Number": code, "Prediction_Date": now,
            "Prediction_Type": "Readmission Risk",
            "Prediction_Status": "Completed", "AI_Model_ID": model_id,
            "Prediction_Score": risk, "Risk_Level": row.level,
            "Explainability_Status": "Generated",
            "Input_Feature_Count": len(json.loads(row.shap)), **shared,
        })
        maps.append({
            "Patient_Prediction_Map_ID": next(ids["map"]),
            "Patient_ID": patient, "Prediction_Session_ID": session,
            "Admission_ID": admission, "Mapping_Number": code,
            "Prediction_Type": "Readmission Risk",
            "Prediction_Result": f"{row.level} risk ({risk:.2f}%)",
            "AI_Risk_Level": row.level, "Risk_Factors": row.raises, **shared,
        })
        reasons.append({
            "XAI_Result_ID": next(ids["reason"]),
            "Prediction_Session_ID": session, "Patient_ID": patient,
            "Prediction_Number": code, "Prediction_Date": now,
            "Explanation_Method": "SHAP", "Important_Features": row.top,
            "Feature_Contribution": row.shap, "Positive_Factors": row.raises,
            "Negative_Factors": row.lowers,
            "Explanation_Text": explanation(
                "readmission within 30 days", row, average),
            "Model_Decision": f"{row.level} risk on leaving hospital on "
                              f"{when:%Y-%m-%d}", **shared,
        })
        reason_maps.append({"Patient_XAI_Map_ID": next(ids["xai"]),
                            "Mapping_Number": code,
                            "AI_Risk_Level": row.level, **reasons[-1]})
    insert(cursor, "prediction_sessions", sessions)
    insert(cursor, "patient_prediction_sessions_map", maps)
    insert(cursor, "explainable_ai_results", reasons)
    insert(cursor, "patient_explainable_ai_results_map", reason_maps)


def retire_replaced(cursor) -> int:
    """Mark the results of the replaced model as inactive; delete nothing."""
    for table in ("disease_risk_predictions", "prediction_sessions",
                  "patient_prediction_sessions_map"):
        cursor.execute(
            f"UPDATE `{table}` SET Is_Active = 0, Updated_By = %s "
            "WHERE Model_Name = %s AND Model_Version = %s "
            "AND Created_By = %s AND Is_Active = 1",
            (CREATED_BY, *REPLACED, CREATED_BY))
        changed = cursor.rowcount
    cursor.execute(
        "UPDATE ai_model_history SET Is_Active = 0, Updated_By = %s, "
        "Model_Status = 'Archived', Deployment_Status = 'Deprecated' "
        "WHERE Model_Name = %s AND Model_Version = %s AND Created_By = %s",
        (CREATED_BY, *REPLACED, CREATED_BY))
    return changed


def already_saved(cursor, name: str) -> bool:
    cursor.execute(
        "SELECT COUNT(*) FROM ai_model_history WHERE Model_History_ID = %s",
        (new_id(name, "model"),))
    return bool(cursor.fetchone()[0])


def check_saved(cursor, name: str, expected: dict) -> None:
    """Count what was written before it is made permanent."""
    model, model_version = name.rsplit("_", 1)
    for table, wanted in expected.items():
        cursor.execute(
            f"SELECT COUNT(*) FROM `{table}` WHERE Created_By = %s "
            "AND Model_Name = %s AND Model_Version = %s",
            (CREATED_BY, model, model_version))
        found = cursor.fetchone()[0]
        if found != wanted:
            raise RuntimeError(f"{table} has {found:,} rows instead of "
                               f"{wanted:,}.")


def print_skipped(title: str, patients: int, skipped: Counter) -> None:
    print(f"\n{title}\n  Patients scored: {patients:,}")
    for reason, number in skipped.items():
        if number:
            print(f"    not scored: {number:7,}  {reason}")


def print_diseases(found, bundle) -> None:
    print(f"    {'':24}{'scored':>8}{'Low':>9}{'Medium':>9}{'High':>8}")
    for disease, rows in found.items():
        levels = rows["level"].value_counts()
        print(f"    {CONDITIONS[disease][1]:24}{len(rows):8,}"
              + "".join(f"{levels.get(level, 0):{width},}" for level, width
                        in (("Low", 9), ("Medium", 9), ("High", 8))))
    disease = max(found, key=lambda d: (
        found[d]["risk"].max() / bundle["diseases"][d]["average_risk"]))
    row = next(found[disease].nlargest(1, "risk").itertuples())
    print("  Example: " + explanation(
        CONDITIONS[disease][1], row,
        bundle["diseases"][disease]["average_risk"]))


def print_readmissions(found, average: float) -> None:
    levels = found["level"].value_counts()
    for level in ("Low", "Medium", "High"):
        print(f"    {level:7}{levels.get(level, 0):8,}")
    row = next(found.nlargest(1, "risk").itertuples())
    print("  Example: "
          + explanation("readmission within 30 days", row, average))


def find_diseases(cursor) -> dict:
    """The database entry that stands for each disease group."""
    entries = {}
    for name, (codes, _) in CONDITIONS.items():
        cursor.execute(
            "SELECT Disease_ID, Disease_Name FROM diseases "
            "WHERE LEFT(ICD10_Code, 3) = %s "
            "ORDER BY ICD10_Code, Disease_ID LIMIT 1", (codes[0],))
        entries[name] = cursor.fetchone()
        if not entries[name]:
            raise RuntimeError(f"diseases has no entry for {codes[0]}.")
    return entries


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true",
                        help="save the results (default: check only)")
    parser.add_argument("--port", type=int, default=3306)
    options = parser.parse_args()
    started, connection = time.time(), None
    models = {MULTI: load_models(), READMISSION: common.load(READMISSION)}

    try:
        connection = mysql.connector.connect(
            host="127.0.0.1", port=options.port, user="root",
            password=getpass.getpass("MySQL password (hidden): "),
            database=DATABASE, autocommit=False)
        cursor = connection.cursor()
        cursor.execute("SET SESSION lock_wait_timeout = 30, "
                       "innodb_lock_wait_timeout = 60")
        waiting = [n for n in MODELS if not already_saved(cursor, n)]
        for name in MODELS:
            if name not in waiting:
                print(f"{name}: already saved, skipped.")
        if not waiting:
            return 0

        print("Reading patient records...", flush=True)
        today = date.today()
        patients = load_patients(connection)
        diseases = find_diseases(cursor)

        for name in waiting:
            bundle, details = models[name]
            if name == MULTI:
                x, skipped = disease_inputs(patients, today, details)
            else:
                x, skipped = readmission_inputs(
                    connection, patients, today, details)
            print_skipped(MODELS[name]["title"], len(x), skipped)
            if x.empty:
                raise RuntimeError(f"no patient can be scored by {name}.")

            if name == MULTI:
                found = predict_diseases(bundle, x)
                print_diseases(found, bundle)
            else:
                found = predict(bundle, x)
                print_readmissions(found, bundle["average_risk"])
            if not options.apply:
                continue

            print("  Saving...", flush=True)
            model_id = save_model(cursor, name, details, len(x))
            expected = {"prediction_sessions": len(x),
                        "patient_prediction_sessions_map": len(x)}
            if name == MULTI:
                expected["disease_risk_predictions"] = save_diseases(
                    cursor, model_id, bundle, x, found, diseases)
                retired = retire_replaced(cursor)
                print(f"  Marked {retired:,} results of the replaced "
                      "diabetes model as inactive.")
            else:
                save_readmissions(
                    cursor, model_id, x, found, bundle["average_risk"])
                expected["explainable_ai_results"] = len(x)
                expected["patient_explainable_ai_results_map"] = len(x)
            check_saved(cursor, name, expected)

        if options.apply:
            connection.commit()
        else:
            connection.rollback()

    except (mysql.connector.Error, RuntimeError, KeyboardInterrupt) as error:
        print(f"\nSTOPPED: {error or 'interrupted'}\nNothing was saved.")
        return 1
    finally:
        # Closing the connection rolls back anything not committed.
        if connection:
            connection.close()

    ending = ("PREDICTIONS SAVED" if options.apply
              else "CHECK ONLY: nothing was changed")
    print(f"\n{ending} ({time.time() - started:.0f} seconds).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
