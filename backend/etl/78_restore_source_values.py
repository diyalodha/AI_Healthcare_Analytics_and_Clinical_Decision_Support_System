"""
78 - RESTORE VALUES THAT THE LOADERS CHANGED OR LEFT OUT

Script 77 found values that differ from the source CSV files. This puts
the source values back. No rows are added or deleted.

    labels       Adds the missing category names to five columns.
                 Existing categories and data are not touched.
    diagnoses    Status, severity and primary flag, also in
                 patient_diagnoses_map and patient_diseases_map.
    lab_results  Normal/Abnormal status that contradicts the result's own
                 reference range, with its flag, score and risk category,
                 also in patient_lab_results_map. Others are not touched.
    predictions  ICU and mortality predictions stored as 'Disease Risk',
                 also in patient_prediction_sessions_map.
    links        Doctors and admissions that were loaded after the records
                 that refer to them.
    alcohol      The answer "None", which was read as a missing value.

Usage (from the project root):
    python backend/etl/78_restore_source_values.py
        Check only. Shows what would change; changes nothing.

    python backend/etl/78_restore_source_values.py --apply
        Applies the repairs.

Safety:
    - Each step is one transaction. It is saved only if the number of rows
      is as expected and every value is then correct; otherwise that step
      is rolled back and the script stops.
    - Safe to run again: completed steps have nothing left to change.
    - Changed rows are marked Updated_By = 'ETL_78'.
"""

import argparse
import csv
import getpass
import sys
import time
from pathlib import Path

import mysql.connector


DATABASE = "healthcare_ai_db"
SOURCE_DIR = Path(__file__).resolve().parents[2] / "datasets" / "synthetic"
MARK = "Updated_By = 'ETL_78'"
BATCH_SIZE = 5000
ER_ALGORITHM_NOT_SUPPORTED = 1845

# Rows script 77 found to be wrong. Anything else stops the repair.
EXPECTED = {
    "diagnoses": 437_610,
    "lab_results": 48_915,
    "predictions": 110_024,
    "discharge_summary.Doctor_ID": 212,
    "imaging_reports.Doctor_ID": 271,
    "imaging_reports.Admission_ID": 262,
    "icu_stay_details.Doctor_ID": 70,
    "medical_procedures.Doctor_ID": 374,
    "alcohol": 33_537,
}

NEW_LABELS = [
    ("diagnoses", "Diagnosis_Status", ["Under Evaluation", "Resolved"]),
    ("patient_diagnoses_map", "Diagnosis_Status",
     ["Under Evaluation", "Resolved"]),
    ("patient_diseases_map", "Disease_Status", ["Under Evaluation"]),
    ("prediction_sessions", "Prediction_Type",
     ["ICU Admission Risk", "Mortality Risk"]),
    ("patient_prediction_sessions_map", "Prediction_Type",
     ["ICU Admission Risk", "Mortality Risk"]),
]

SEVERITY = {"Mild": "Low", "Moderate": "Moderate", "Severe": "High"}
STATUSES = {"Confirmed", "Under Evaluation", "Resolved"}
TYPES = {"Primary", "Secondary", "Chronic Condition", "Suspected"}
PREDICTIONS = {
    "ICU Admission Risk": "ICU Admission Risk",
    "Mortality Risk Prediction": "Mortality Risk",
}


class RepairStopped(Exception):
    """The data is not as expected; the current step must not be saved."""


# ============================================================
# HELPERS
# ============================================================

def source(name, *columns):
    with (SOURCE_DIR / name).open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            yield tuple(row[c].strip() for c in columns)


def scalar(cursor, sql, params=()):
    cursor.execute(sql, params)
    return cursor.fetchone()[0]


def different(left, right):
    """Exact, NULL-safe comparison that ignores collation differences."""
    return f"NOT (CAST({left} AS BINARY) <=> CAST({right} AS BINARY))"


def temporary(cursor, name, like, columns, rows):
    """Session-only table keyed by an ID column of the table it repairs."""
    table, key = like
    collation = scalar(
        cursor,
        "SELECT COLLATION_NAME FROM information_schema.COLUMNS WHERE "
        "TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table, key))
    fields = ", ".join(f"{c} VARCHAR(40)" for c in columns)
    cursor.execute(
        f"CREATE TEMPORARY TABLE {name} (id VARCHAR(72) PRIMARY KEY, {fields}) "
        f"CHARACTER SET {collation.split('_')[0]} COLLATE {collation}")
    marks = ", ".join(["%s"] * (len(columns) + 1))
    batch = []
    for row in sorted(rows):
        batch.append(row)
        if len(batch) == BATCH_SIZE:
            cursor.executemany(f"INSERT INTO {name} VALUES ({marks})", batch)
            batch.clear()
    if batch:
        cursor.executemany(f"INSERT INTO {name} VALUES ({marks})", batch)


def expect(name, found):
    """Accept the expected number, or zero when already repaired."""
    if found not in (0, EXPECTED[name]):
        raise RepairStopped(f"{name}: expected {EXPECTED[name]:,} rows to "
                            f"repair, found {found:,}.")
    print(f"  {name}: {found:,} rows to repair", flush=True)
    return found


def update(cursor, table, joined, changes, wrong, apply, rows=None):
    """Correct the wrong rows of one table, then confirm none are left."""
    count = f"SELECT COUNT(*) FROM {joined} WHERE {wrong}"
    if rows is None:
        rows = scalar(cursor, count)
    if apply and rows:
        cursor.execute(f"UPDATE {joined} SET {changes}, x.{MARK} "
                       f"WHERE {wrong}")
        if cursor.rowcount != rows or scalar(cursor, count):
            raise RepairStopped(f"{table}: not every row was corrected.")
    print(f"    {table:<34}{rows:>9,} "
          f"{'corrected' if apply else 'to correct'}", flush=True)
    return rows


# ============================================================
# STEPS
# ============================================================

def add_labels(cursor, apply):
    for table, column, labels in NEW_LABELS:
        cursor.execute(
            "SELECT CAST(COLUMN_TYPE AS CHAR), IS_NULLABLE, "
            "CAST(COLUMN_DEFAULT AS CHAR), CHARACTER_SET_NAME, "
            "COLLATION_NAME, CAST(COLUMN_COMMENT AS CHAR) "
            "FROM information_schema.COLUMNS WHERE "
            "TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
            "AND COLUMN_NAME = %s", (table, column))
        kind, nullable, default, charset, collation, comment = [
            v.decode() if isinstance(v, (bytes, bytearray)) else v
            for v in cursor.fetchone()]
        missing = [v for v in labels if f"'{v}'" not in kind]
        print(f"  {table}.{column}: "
              + (f"add {', '.join(missing)}" if missing else "ready"),
              flush=True)
        if not (apply and missing):
            continue
        quoted = lambda v: "'" + v.replace("'", "''") + "'"
        values = ",".join([kind[5:-1], *map(quoted, missing)])
        rule = " NOT NULL" if nullable == "NO" else " NULL"
        rule += f" DEFAULT {quoted(default)}" if default is not None else ""
        rule += f" COMMENT {quoted(comment)}" if comment else ""
        command = (f"ALTER TABLE {table} MODIFY COLUMN {column} "
                   f"ENUM({values}) CHARACTER SET {charset} "
                   f"COLLATE {collation}{rule}, ALGORITHM=")
        try:
            cursor.execute(command + "INSTANT")
        except mysql.connector.Error as error:
            if error.errno != ER_ALGORITHM_NOT_SUPPORTED:
                raise
            # MySQL builds a new copy and swaps it in only when complete.
            print("    rebuilding the table, please wait...", flush=True)
            begun = time.time()
            cursor.execute(command + "COPY")
            print(f"    done ({time.time() - begun:.0f}s)", flush=True)


def prepare_diagnoses(cursor):
    rows, latest = [], {}
    for key, status, severity, kind, patient, disease, day in source(
        "diagnoses.csv", "Diagnosis_ID", "Diagnosis_Status", "Severity",
        "Diagnosis_Type", "Patient_ID", "Disease_ID", "Diagnosis_Date"
    ):
        if status not in STATUSES or kind not in TYPES:
            raise RepairStopped(f"Unexpected diagnosis value: {status}, "
                                f"{kind}")
        rows.append((key, status, SEVERITY[severity],
                     "1" if kind == "Primary" else "0",
                     "1" if status == "Confirmed" else "0"))
        # Script 53 kept one diagnosis for each patient and disease: the
        # latest one, and the highest ID when two share a date.
        pair = patient + disease
        latest[pair] = max(latest.get(pair, ("", "")), (day, key))
    temporary(cursor, "fix_diagnoses", ("diagnoses", "Diagnosis_ID"),
              ("status", "severity", "is_primary", "verified"), rows)

    values = {row[0]: row[1:4] for row in rows}
    del rows
    temporary(cursor, "fix_diseases", ("patient_diseases_map", "Patient_ID"),
              ("day", "status", "severity", "is_primary"),
              [(pair, day, *values[key])
               for pair, (day, key) in latest.items()])


def repair_diagnoses(cursor, apply):
    pairs = {"Diagnosis_Status": "s.status", "Severity": "s.severity",
             "Is_Primary_Diagnosis": "s.is_primary",
             "Ground_Truth_Verified": "s.verified"}
    changes = ", ".join(f"x.{c} = {v}" for c, v in pairs.items())
    wrong = " OR ".join(different(f"x.{c}", v) for c, v in pairs.items())

    found = 0
    for table in ("diagnoses", "patient_diagnoses_map"):
        joined = (f"{table} x STRAIGHT_JOIN fix_diagnoses s "
                  "ON s.id = x.Diagnosis_ID")
        rows = None
        if table == "diagnoses":
            found = rows = expect("diagnoses", scalar(
                cursor, f"SELECT COUNT(*) FROM {joined} WHERE {wrong}"))
        update(cursor, table, joined, changes, wrong, apply, rows)

    joined = """patient_diseases_map x STRAIGHT_JOIN fix_diseases s
        ON s.id = CONCAT(x.Patient_ID, x.Disease_ID)
        AND CAST(s.day AS DATE) = x.Diagnosis_Date"""
    pairs = {
        "Disease_Status": "IF(s.status = 'Confirmed', 'Active', s.status)",
        "Disease_Severity": "ELT(FIELD(s.severity, 'Low', 'Moderate', "
                            "'High'), 'Mild', 'Moderate', 'Severe')",
        "Is_Primary_Disease": "s.is_primary",
    }
    update(cursor, "patient_diseases_map", joined,
           ", ".join(f"x.{c} = {v}" for c, v in pairs.items()),
           " OR ".join(different(f"x.{c}", v) for c, v in pairs.items()),
           apply)
    return found


def prepare_lab_results(cursor):
    """Find only the results whose status contradicts their own range.

    The source status always follows the reference range, and script 77
    confirmed that the stored values and ranges match the source.
    """
    correct = ("IF(Numeric_Result_Value BETWEEN Reference_Min_Value "
               "AND Reference_Max_Value, 'Normal', 'Abnormal')")
    cursor.execute(
        "CREATE TEMPORARY TABLE fix_lab_results (PRIMARY KEY (id)) "
        f"SELECT Lab_Result_ID AS id, {correct} AS status "
        "FROM lab_results WHERE Numeric_Result_Value IS NOT NULL "
        "AND Reference_Min_Value IS NOT NULL "
        "AND Reference_Max_Value IS NOT NULL "
        "AND Result_Status IN ('Normal', 'Abnormal') "
        f"AND {different('Result_Status', correct)}")


def repair_lab_results(cursor, apply):
    found = expect("lab_results", scalar(
        cursor, "SELECT COUNT(*) FROM fix_lab_results"))
    # The values every correctly marked result has in the database.
    pairs = {
        "Result_Status": "s.status",
        "Abnormal_Flag": "IF(s.status = 'Abnormal', 1, 0)",
        "Severity_Score": "IF(s.status = 'Abnormal', 30, 0)",
        "AI_Risk_Category": "IF(s.status = 'Abnormal', 'High', 'Low')",
    }
    changes = ", ".join(f"x.{c} = {v}" for c, v in pairs.items())
    wrong = "(" + " OR ".join(
        different(f"x.{c}", v) for c, v in pairs.items()) + ")"
    for table in ("lab_results", "patient_lab_results_map"):
        rows = update(
            cursor, table, f"fix_lab_results s STRAIGHT_JOIN {table} x "
            "ON x.Lab_Result_ID = s.id", changes, wrong, apply)
        if rows != found:
            raise RepairStopped(f"{table}: expected {found:,} rows, "
                                f"found {rows:,}.")
    return found


def prepare_predictions(cursor):
    temporary(
        cursor, "fix_predictions",
        ("prediction_sessions", "Prediction_Session_ID"), ("type",),
        [(key, PREDICTIONS[kind]) for key, kind in source(
            "ai_predictions.csv", "AI_Prediction_ID", "Prediction_Type")
         if kind in PREDICTIONS])


def repair_predictions(cursor, apply):
    found = 0
    for table in ("prediction_sessions", "patient_prediction_sessions_map"):
        joined = (f"fix_predictions s STRAIGHT_JOIN {table} x "
                  "ON x.Prediction_Session_ID = s.id")
        wrong = different("x.Prediction_Type", "s.type")
        if table == "prediction_sessions":
            found = expect("predictions", scalar(
                cursor, f"SELECT COUNT(*) FROM {joined} WHERE {wrong}"))
        update(cursor, table, joined, "x.Prediction_Type = s.type", wrong,
               apply)
    return found


def repair_links(cursor, apply):
    total, late_doctors = 0, set()
    cursor.execute("SELECT Doctor_ID FROM doctors")
    doctors = {row[0] for row in cursor.fetchall()}

    for table, key, file, source_key, column in (
        ("discharge_summary", "Discharge_ID", "discharge_summary.csv",
         "Discharge_Summary_ID", "Doctor_ID"),
        ("imaging_reports", "Imaging_Report_ID", "imaging_reports.csv",
         "Imaging_Report_ID", "Doctor_ID"),
        ("icu_stay_details", "ICU_Stay_ID", "icu_stays.csv",
         "ICU_Stay_ID", "Doctor_ID"),
        ("imaging_reports", "Imaging_Report_ID", "imaging_reports.csv",
         "Imaging_Report_ID", "Admission_ID"),
    ):
        cursor.execute(
            f"SELECT SUBSTRING(Created_By, 5), {key}, Patient_ID "
            f"FROM {table} WHERE {column} IS NULL")
        blanks = {row[0]: row[1:] for row in cursor.fetchall()}
        values = [(value, *blanks[k], patient) for k, value, patient in source(
            file, source_key, column, "Patient_ID") if k in blanks]
        if len(values) != len(blanks) or any(
            patient != original for _, _, patient, original in values
        ):
            raise RepairStopped(f"{table}.{column}: a blank has no matching "
                                "source record.")
        for value, _, patient, _ in values:
            if column == "Doctor_ID":
                late_doctors.add(value)
                valid = value in doctors
            else:
                valid = scalar(cursor, "SELECT COUNT(*) FROM admissions WHERE "
                               "Admission_ID = %s AND Patient_ID = %s",
                               (value, patient))
            if not valid:
                raise RepairStopped(f"{table}.{column}: the source link "
                                    f"{value} is not valid.")
        total += expect(f"{table}.{column}", len(values))
        if apply and values:
            cursor.executemany(
                f"UPDATE {table} SET {column} = %s, {MARK} "
                f"WHERE {key} = %s AND {column} IS NULL",
                [v[:2] for v in values])
            if cursor.rowcount != len(values):
                raise RepairStopped(f"{table}.{column}: not every blank "
                                    "was filled.")

    # Script 62A replaced those doctors with another one.
    found = 0
    wanted = [(doctor, key) for key, doctor in source(
        "medical_procedures.csv", "Procedure_ID", "Doctor_ID")
        if doctor in late_doctors]
    for table in ("medical_procedures", "patient_procedures_map"):
        wrong = [pair for pair in wanted if scalar(
            cursor, f"SELECT COUNT(*) FROM {table} WHERE Procedure_ID = %s "
            "AND Doctor_ID <> %s", (pair[1], pair[0]))]
        if table == "medical_procedures":
            found = expect("medical_procedures.Doctor_ID", len(wrong))
        if apply and wrong:
            cursor.executemany(
                f"UPDATE {table} SET Doctor_ID = %s, {MARK} "
                "WHERE Procedure_ID = %s", wrong)
            if cursor.rowcount != len(wrong):
                raise RepairStopped(f"{table}: not every doctor was "
                                    "corrected.")
        print(f"    {table:<34}{len(wrong):>9,} "
              f"{'corrected' if apply else 'to correct'}", flush=True)
    return total + found


def prepare_alcohol(cursor):
    temporary(cursor, "fix_alcohol", ("patients", "Patient_ID"), ("answer",),
              [(key, "Never") for key, answer in source(
                  "patients.csv", "Patient_ID", "Alcohol_Consumption")
               if answer == "None"])


def repair_alcohol(cursor, apply):
    joined = "patients x JOIN fix_alcohol s ON s.id = x.Patient_ID"
    wrong = "x.Alcohol_Consumption IS NULL"
    found = expect("alcohol", scalar(
        cursor, f"SELECT COUNT(*) FROM {joined} WHERE {wrong}"))
    update(cursor, "patients", joined, "x.Alcohol_Consumption = s.answer",
           wrong, apply)
    return found


# Small, quick steps first.
STEPS = [
    ("links", None, repair_links),
    ("alcohol", prepare_alcohol, repair_alcohol),
    ("lab_results", prepare_lab_results, repair_lab_results),
    ("predictions", prepare_predictions, repair_predictions),
    ("diagnoses", prepare_diagnoses, repair_diagnoses),
]


# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true",
                        help="apply the repairs (default: check only)")
    parser.add_argument("--port", type=int, default=3306)
    options = parser.parse_args()
    apply, started = options.apply, time.time()

    connection = None
    try:
        connection = mysql.connector.connect(
            host="127.0.0.1", port=options.port, user="root",
            password=getpass.getpass("MySQL password (hidden): "),
            database=DATABASE, autocommit=True)
        cursor = connection.cursor(buffered=True)
        # Give up instead of waiting if another program holds a table.
        cursor.execute("SET SESSION lock_wait_timeout = 30, "
                       "innodb_lock_wait_timeout = 60")

        print("\nlabels")
        add_labels(cursor, apply)

        for name, prepare, repair in STEPS:
            print(f"\n{name}", flush=True)
            begun = time.time()
            if prepare:
                prepare(cursor)
            connection.start_transaction(readonly=not apply)
            repair(cursor, apply)
            if apply:
                connection.commit()
                print(f"  saved ({time.time() - begun:.0f}s)", flush=True)
            else:
                connection.rollback()
            if prepare:
                cursor.execute("DROP TEMPORARY TABLE IF EXISTS "
                               f"fix_{name}, fix_diseases")

    except (RepairStopped, mysql.connector.Error, KeyboardInterrupt) as error:
        print(f"\nSTOPPED: {error or 'interrupted'}\n"
              "The current step was not saved. Steps marked 'saved' were "
              "completed. It is safe to run this again.")
        return 1
    finally:
        # Closing the connection rolls back anything not committed.
        if connection:
            connection.close()

    print(f"\n{'REPAIR COMPLETED' if apply else 'CHECK ONLY: nothing was modified'}"
          f" ({time.time() - started:.0f} seconds).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
