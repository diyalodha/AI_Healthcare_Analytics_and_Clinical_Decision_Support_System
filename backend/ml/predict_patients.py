"""
Score the project's patients with the trained models and save the results.

Run from the project root:
    .venv\\Scripts\\python.exe -m backend.ml.predict_patients
        checks and prints a summary; changes nothing
    .venv\\Scripts\\python.exe -m backend.ml.predict_patients --apply
        also saves the results

What is scored:
    diabetes_risk      adults without a recorded diabetes diagnosis
    readmission_risk   the latest finished hospital stay of each adult with
                       a recorded diabetes diagnosis, as of its last day

A patient is left out when an input is missing, impossible or outside what
the model was trained on. Nothing is guessed or filled in.

What is saved, in one transaction (all or nothing):
    model_training_datasets, ai_model_history, model_performance_log
    prediction_sessions and patient_prediction_sessions_map
    disease_risk_predictions (diabetes)
    explainable_ai_results and patient_explainable_ai_results_map
        (readmission)
Every row has Created_By = 'ML_MODEL', which separates it from the
synthetic example predictions. Existing rows are never changed, and a
model version that is already saved is skipped.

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
from uuid import NAMESPACE_URL, uuid5

from . import common  # first, because it limits the number of threads

import mysql.connector
import numpy as np
import pandas as pd

from .train_readmission_risk import MOST_PRIOR_STAYS


DATABASE = "healthcare_ai_db"
CREATED_BY = "ML_MODEL"
BATCH = 1000
# "Ever told you had" in the survey: a diagnosis that was confirmed, even
# if it has been resolved, but not one still under evaluation.
KNOWN = "('Confirmed', 'Resolved')"
CONDITIONS = {"I10": "HighBP", "I63": "Stroke", "I25": "HeartDiseaseorAttack",
              "E10": "Diabetes", "E11": "Diabetes"}

MODELS = {
    "diabetes_risk_v1": {
        "title": "Diabetes risk", "short": "DIA", "type": "Disease Risk",
        "dataset_version": "UCI 891", "dataset_source": None,
        "purpose": "Estimate who may already have prediabetes or diabetes",
    },
    "readmission_risk_v1": {
        "title": "30-day readmission risk", "short": "REA",
        "type": "Readmission Risk",
        "dataset_version": "UCI 296", "dataset_source": "Hospital_Records",
        "purpose": "Estimate who may be readmitted within 30 days",
    },
}


# ============================================================
# INPUTS FROM PATIENT RECORDS
# ============================================================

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
    patients = read(connection, """
        SELECT Patient_ID AS id, Date_of_Birth AS born, Gender AS gender,
               BMI + 0E0 AS BMI, Smoking_Status AS smoking
        FROM patients
        WHERE COALESCE(Is_Deleted, 0) = 0
          AND COALESCE(Status, 'Active') <> 'Deceased'
        ORDER BY Patient_ID
    """, ["born"]).set_index("id")
    # Records dated before the patient's birth cannot be trusted.
    known = read(connection, f"""
        SELECT DISTINCT d.Patient_ID AS id, LEFT(s.ICD10_Code, 3) AS code
        FROM diagnoses d
        JOIN diseases s ON s.Disease_ID = d.Disease_ID
        JOIN patients p ON p.Patient_ID = d.Patient_ID
        WHERE LEFT(s.ICD10_Code, 3) IN ({', '.join(
            f"'{code}'" for code in CONDITIONS)})
          AND d.Diagnosis_Status IN {KNOWN}
          AND COALESCE(d.Is_Deleted, 0) = 0
          AND d.Diagnosis_Date >= p.Date_of_Birth
    """)
    for name in dict.fromkeys(CONDITIONS.values()):
        codes = [c for c, n in CONDITIONS.items() if n == name]
        patients[name] = patients.index.isin(
            known.loc[known["code"].isin(codes), "id"]).astype(int)
    patients["Sex"] = patients["gender"].map({"Female": 0, "Male": 1})
    return patients


def keep(frame: pd.DataFrame, rules, skipped: Counter) -> pd.DataFrame:
    """Apply (reason, rows to keep) in order and count what is left out."""
    for reason, test in rules:
        good = test(frame).fillna(False).astype(bool)
        skipped[reason] += int((~good).sum())
        frame = frame[good]
    return frame


def diabetes_inputs(patients: pd.DataFrame, today: date, details: dict):
    skipped = Counter()
    low, high = details["input_range"]["BMI"]
    x = patients.assign(years=years_between(patients["born"], today))
    x = keep(x, [
        ("under 18", lambda f: f["years"] >= 18),
        ("diabetes already recorded", lambda f: f["Diabetes"] == 0),
        ("no usable BMI", lambda f: f["BMI"].between(low, high)),
        ("no smoking status", lambda f: f["smoking"].notna()),
        ("gender not in the training data", lambda f: f["Sex"].notna()),
    ], skipped)
    return x.assign(
        # The survey's definition of a smoker includes former smokers.
        Smoker=(x["smoking"] != "Never").astype(int),
        # Survey age groups: 1 is 18-24, 2 is 25-29, ... 13 is 80 or older.
        Age=((x["years"] - 20) // 5 + 1).clip(1, 13).astype(int),
        Sex=x["Sex"].astype(int),
        BMI=x["BMI"].astype(float),
        when=pd.Timestamp(today),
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


def describe(feature: str, value) -> str:
    """An input in words, for the doctor."""
    yes = bool(value) if feature != "Emergency" else value == "yes"
    return {
        "HighBP": "high blood pressure recorded" if yes
                  else "no high blood pressure recorded",
        "Stroke": "stroke recorded" if yes else "no stroke recorded",
        "HeartDiseaseorAttack": "coronary heart disease recorded" if yes
                                else "no coronary heart disease recorded",
        "Smoker": "current or former smoker" if yes else "never smoked",
        "Sex": "male" if yes else "female",
        "BMI": f"BMI {value:.1f}" if feature == "BMI" else "",
        "Emergency": "emergency admission" if yes
                     else "not an emergency admission",
        "DaysInHospital": f"{value} days in hospital",
        "PriorInpatient": f"{value} other hospital stays in the year before",
    }[feature]


def age_words(name: str, value: int) -> str:
    if name.startswith("diabetes"):
        return f"age {survey_age(value)}"
    return "age 90 or older" if value == 90 else f"age {value}-{value + 9}"


def predict(bundle: dict, x: pd.DataFrame) -> pd.DataFrame:
    """Risk, level and reasons for every row of inputs."""
    features = bundle["features"]
    risk = bundle["model"].predict_proba(x[features])[:, 1]
    shap = common.explain(bundle, x)
    # Every prediction must equal the average plus its reasons.
    model = bundle["model"]
    average = (bundle["average_row"] @ model[-1].coef_[0]
               + model[-1].intercept_[0])
    if not np.allclose(np.log(risk / (1 - risk)),
                       average + shap.sum(axis=1), atol=1e-6):
        raise RuntimeError("The explanations do not match the predictions.")

    values = {f: x[f].tolist() for f in features}
    effects = shap.to_numpy()
    order = np.argsort(-np.abs(effects), axis=1)
    raises, lowers, amounts = [], [], []
    for row in range(len(x)):
        up, down, numbers = [], [], {}
        for i in order[row]:
            feature, effect = features[i], effects[row, i]
            value = values[feature][row]
            numbers[feature] = round(float(effect), 4)
            if abs(effect) >= 0.05:      # too small to mention
                words = (age_words(bundle["name"], value)
                         if feature == "Age" else describe(feature, value))
                (up if effect > 0 else down).append(words)
        raises.append("; ".join(up) or "none")
        lowers.append("; ".join(down) or "none")
        amounts.append(json.dumps(numbers))
    return pd.DataFrame({
        "risk": risk,
        "level": common.risk_level(risk, bundle["average_risk"]),
        "raises": raises, "lowers": lowers, "shap": amounts,
        "top": [features[i] for i in order[:, 0]],
    }, index=x.index)


def explanation(name: str, row, average: float) -> str:
    what = ("having prediabetes or diabetes" if name.startswith("diabetes")
            else "readmission within 30 days")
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


def save_model(cursor, name: str, details: dict, predictions: int) -> str:
    """Record the training data, the model version and its test results."""
    info, data = MODELS[name], details["data"]
    result = details["results"]["app"]
    test, model_id = result["test"], new_id(name, "model")
    model, model_version = name.rsplit("_", 1)
    trained = datetime.fromisoformat(details["trained_on"])
    note = ("Trained on real public data and tested on people not used for "
            "training. Not for clinical use.")
    # Percentages, as the tables expect. The full results are in the file.
    scores = {
        "Accuracy": 100 * test["accuracy"],
        "Precision_Score": 100 * test["precision"],
        "Recall_Score": 100 * test["recall"], "F1_Score": 100 * test["f1"],
        "ROC_AUC": 100 * test["auc"], "Log_Loss": test["log_loss"],
    }
    dataset_id = new_id(name, "dataset")
    insert(cursor, "model_training_datasets", [{
        "Dataset_ID": dataset_id, "Dataset_Name": data["name"],
        "Dataset_Version": info["dataset_version"],
        "Dataset_Description": f"Real public data, doi {data['doi']}",
        "Dataset_Type": "Real", "Source_Name": "UCI Machine Learning "
                                               "Repository",
        "Source_Type": ("Hospital Records" if info["dataset_source"]
                        else None),
        "Data_Source": info["dataset_source"],
        "Number_Of_Records": data["rows"],
        "Number_Of_Features": len(result["features"]),
        "Target_Column": details["target"],
        "Feature_List": ", ".join(result["features"]),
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
        "Model_File_Name": f"{name}.joblib", "Training_Date": trained,
        "Dataset_Name": data["name"],
        "Dataset_Version": info["dataset_version"],
        "Dataset_Size": data["rows"], "Training_Record_Count": data["train"],
        "Validation_Record_Count": data["validation"],
        "Test_Record_Count": data["test"],
        "Feature_Count": len(result["features"]),
        "Target_Variable": details["target"], "Random_Seed": details["seed"],
        **scores,
        "Cross_Validation_Score":
            100 * result["cross_validation_auc"]["logistic_regression"],
        "Deployment_Status": "Testing", "Prediction_Count": predictions,
        "Explainability_Method": "SHAP", "Supports_SHAP": 1,
        "Model_Description": info["purpose"],
        "Remarks": f"{note} File SHA-256: {details['model_sha256']}",
        "Data_Source": info["dataset_source"], "Created_By": CREATED_BY,
    }])
    insert(cursor, "model_performance_log", [{
        "Performance_Log_ID": new_id(name, "test"), "Dataset_ID": dataset_id,
        "Model_Name": model, "Model_Version": model_version,
        "Algorithm": "Logistic regression",
        "Evaluation_Dataset": f"{data['name']}: {data['test']:,} test rows",
        "Training_Date": trained, "Training_Record_Count": data["train"],
        "Feature_Count": len(result["features"]), **scores,
        "Validation_Method": "Separate test set (20%)",
        "Model_Status": "Testing", "Data_Source": info["dataset_source"],
        "Notes": note, "Created_By": CREATED_BY,
    }])
    return model_id


def save_predictions(cursor, name, model_id, x, found, average, disease):
    info = MODELS[name]
    model, model_version = name.rsplit("_", 1)
    diabetes = info["short"] == "DIA"
    disease_id, disease_name = disease if diabetes else (None, None)
    sessions, maps, risks, reasons = [], [], [], []
    now = datetime.now().replace(microsecond=0)
    admissions = x["admission"] if "admission" in x else [None] * len(x)
    whens = x["when"].dt.to_pydatetime()

    for number, (row, admission, when) in enumerate(
        zip(found.itertuples(), admissions, whens), start=1
    ):
        patient, risk = row.Index, round(100 * row.risk, 2)
        code = f"ML-{info['short']}-{model_version}-{number:07d}"
        session = new_id(name, "session", patient)
        text = explanation(name, row, average)
        shared = {"Model_Name": model, "Model_Version": model_version,
                  "Dataset_Version": info["dataset_version"],
                  "Created_By": CREATED_BY}
        sessions.append({
            "Prediction_Session_ID": session, "Patient_ID": patient,
            "Prediction_Number": code, "Prediction_Date": now,
            "Prediction_Type": info["type"],
            "Prediction_Status": "Completed", "AI_Model_ID": model_id,
            "Prediction_Score": risk, "Risk_Level": row.level,
            "Explainability_Status": "Generated",
            "Input_Feature_Count": len(json.loads(row.shap)), **shared,
        })
        maps.append({
            "Patient_Prediction_Map_ID": new_id(name, "map", patient),
            "Patient_ID": patient, "Prediction_Session_ID": session,
            "Disease_ID": disease_id, "Admission_ID": admission,
            "Mapping_Number": code, "Prediction_Type": info["type"],
            "Predicted_Disease": disease_name,
            "Prediction_Result": f"{row.level} risk ({risk:.2f}%)",
            "AI_Risk_Level": row.level,
            "Risk_Factors": row.raises, **shared,
        })
        if diabetes:
            risks.append({
                "Risk_Prediction_ID": new_id(name, "risk", patient),
                "Patient_ID": patient, "Prediction_Session_ID": session,
                "Disease_ID": disease_id, "Prediction_Number": code,
                "Prediction_Date": now, "Risk_Level": row.level,
                "Risk_Probability": risk, "Prediction_Score": risk,
                "Predicted_Disease_Status":
                    "Not At Risk" if row.level == "Low" else "At Risk",
                "Feature_Count": len(json.loads(row.shap)),
                "Important_Features": row.shap,
                "Explanation_Method": "SHAP", "AI_Explanation": text,
                **shared,
            })
        else:
            reasons.append({
                "XAI_Result_ID": new_id(name, "reason", patient),
                "Prediction_Session_ID": session, "Patient_ID": patient,
                "Prediction_Number": code, "Prediction_Date": now,
                "Explanation_Method": "SHAP", "Important_Features": row.top,
                "Feature_Contribution": row.shap,
                "Positive_Factors": row.raises,
                "Negative_Factors": row.lowers, "Explanation_Text": text,
                "Model_Decision": f"{row.level} risk on leaving hospital on "
                                  f"{when:%Y-%m-%d}", **shared,
            })

        if len(sessions) == 10 * BATCH or number == len(found):
            insert(cursor, "prediction_sessions", sessions)
            insert(cursor, "patient_prediction_sessions_map", maps)
            if risks:
                insert(cursor, "disease_risk_predictions", risks)
            if reasons:
                insert(cursor, "explainable_ai_results", reasons)
                insert(cursor, "patient_explainable_ai_results_map", [
                    {"Patient_XAI_Map_ID": new_id(name, "xai", r["Patient_ID"]),
                     "Mapping_Number": r["Prediction_Number"], **r}
                    for r in reasons])
            for group in (sessions, maps, risks, reasons):
                group.clear()


def already_saved(cursor, name: str) -> bool:
    cursor.execute(
        "SELECT COUNT(*) FROM ai_model_history WHERE Model_History_ID = %s",
        (new_id(name, "model"),))
    return bool(cursor.fetchone()[0])


def check_saved(cursor, name: str, expected: int) -> None:
    """Count what was written before it is made permanent."""
    model, model_version = name.rsplit("_", 1)
    tables = ["prediction_sessions", "patient_prediction_sessions_map"]
    tables += (["disease_risk_predictions"]
               if MODELS[name]["short"] == "DIA" else
               ["explainable_ai_results",
                "patient_explainable_ai_results_map"])
    for table in tables:
        cursor.execute(
            f"SELECT COUNT(*) FROM `{table}` WHERE Created_By = %s "
            "AND Model_Name = %s AND Model_Version = %s",
            (CREATED_BY, model, model_version))
        count = cursor.fetchone()[0]
        if count != expected:
            raise RuntimeError(f"{table} has {count:,} rows instead of "
                               f"{expected:,}.")


def print_summary(name, found, skipped, average) -> None:
    print(f"\n{MODELS[name]['title']} ({name})")
    print(f"  Predictions: {len(found):,}")
    for reason, count in skipped.items():
        if count:
            print(f"    not scored: {count:7,}  {reason}")
    levels = found["level"].value_counts()
    for level in ("Low", "Medium", "High"):
        print(f"    {level:7}{levels.get(level, 0):8,}")
    print(f"  Average estimated risk {found['risk'].mean():.1%} "
          f"(training data {average:.1%})")
    row = next(found.nlargest(1, "risk").itertuples())
    print(f"  Example: {explanation(name, row, average)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true",
                        help="save the results (default: check only)")
    parser.add_argument("--port", type=int, default=3306)
    options = parser.parse_args()
    started, connection = time.time(), None
    models = {name: common.load(name) for name in MODELS}

    try:
        connection = mysql.connector.connect(
            host="127.0.0.1", port=options.port, user="root",
            password=getpass.getpass("MySQL password (hidden): "),
            database=DATABASE, autocommit=False)
        cursor = connection.cursor()
        cursor.execute("SET SESSION lock_wait_timeout = 30, "
                       "innodb_lock_wait_timeout = 60")
        waiting = [n for n in MODELS if not already_saved(cursor, n)]
        for name in MODELS.keys() - set(waiting):
            print(f"{name}: already saved, skipped.")
        if not waiting:
            return 0

        print("Reading patient records...", flush=True)
        today = date.today()
        patients = load_patients(connection)
        cursor.execute(
            "SELECT Disease_ID, Disease_Name FROM diseases "
            "WHERE LEFT(ICD10_Code, 3) = 'E11' "
            "ORDER BY ICD10_Code, Disease_ID LIMIT 1")
        disease = cursor.fetchone()
        if not disease:
            raise RuntimeError("diseases has no type 2 diabetes (E11).")

        for name in waiting:
            bundle, details = models[name]
            if name.startswith("diabetes"):
                x, skipped = diabetes_inputs(patients, today, details)
            else:
                x, skipped = readmission_inputs(
                    connection, patients, today, details)
            if x.empty:
                raise RuntimeError(f"no patient can be scored by {name}.")
            found = predict(bundle, x)
            average = bundle["average_risk"]
            print_summary(name, found, skipped, average)
            if options.apply:
                print("  Saving...", flush=True)
                model_id = save_model(cursor, name, details, len(found))
                save_predictions(cursor, name, model_id, x, found, average,
                                 disease)
                check_saved(cursor, name, len(found))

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

    print(f"\n{'PREDICTIONS SAVED' if options.apply else 'CHECK ONLY: nothing was changed'}"
          f" ({time.time() - started:.0f} seconds).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
