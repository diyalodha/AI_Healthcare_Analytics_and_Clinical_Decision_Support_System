"""
74 - LOAD PRESCRIPTION MEDICATIONS

Source : datasets/synthetic/prescriptions_with_diagnosis.csv
Target : prescription_medications

Usage (from the project root):
    python backend/etl/74_load_prescription_medications.py
        Check only. Uses a read-only transaction; changes nothing.

    python backend/etl/74_load_prescription_medications.py --load
        Runs the same checks, then loads the table.

Safety:
    - Stops if any check fails or the target table contains data.
    - Loads in one transaction, committed only after verification.
      Any error rolls the whole load back.
    - Never updates or deletes existing records.

The data is synthetic. Medications and dosages were chosen at random,
so this table must not be used for treatment recommendations.
"""

import argparse
import getpass
import sys
from pathlib import Path

import mysql.connector
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FILE = (
    PROJECT_ROOT / "datasets" / "synthetic" / "prescriptions_with_diagnosis.csv"
)

DATABASE = "healthcare_ai_db"
TARGET_TABLE = "prescription_medications"
BATCH_SIZE = 5000

SOURCE_COLUMNS = [
    "Prescription_ID",
    "Medication_ID",
    "Dosage",
    "Frequency",
    "Duration",
    "Route",
    "Prescription_Status",
]

VALID_ROUTES = {"Oral", "Injection", "Inhalation", "IV", "Topical"}
VALID_STATUSES = {"Active", "Completed", "Discontinued"}

INSERT_SQL = """
INSERT INTO prescription_medications
(Prescription_ID, Medication_ID, Dosage, Frequency,
 Duration_Days, Route, Medication_Status)
VALUES (%s, %s, %s, %s, %s, %s, %s)
"""


class CheckFailed(Exception):
    """A validation check failed; nothing should be loaded."""


def require(condition, message):
    if not condition:
        raise CheckFailed(message)


def read_source(path=SOURCE_FILE):
    """Read and validate the CSV. Returns rows in target column order."""
    require(path.exists(), f"Source file not found: {path}")

    # Repeated text is stored as categories to keep memory use low.
    df = pd.read_csv(
        path,
        usecols=SOURCE_COLUMNS,
        dtype={
            column: str if column == "Prescription_ID" else "category"
            for column in SOURCE_COLUMNS
        },
    )[SOURCE_COLUMNS]

    require(len(df) > 0, "The source file has no rows.")
    require(not df.isna().any().any(), "The source file has blank values.")
    require(
        not df["Prescription_ID"].duplicated().any(),
        "The source file has duplicate Prescription_ID values.",
    )

    # Only the exact 'N Days' format is accepted; nothing is guessed.
    days = df["Duration"].astype(str).str.extract(r"^(\d+) Days$")[0]
    require(days.notna().all(), "Unexpected Duration format found.")
    df["Duration"] = days.astype(int)

    for column, allowed in (
        ("Route", VALID_ROUTES),
        ("Prescription_Status", VALID_STATUSES),
    ):
        unexpected = set(df[column].unique()) - allowed
        require(not unexpected, f"Unexpected {column} values: {unexpected}")

    for column in ("Dosage", "Frequency"):
        longest = max(len(value) for value in df[column].unique())
        require(longest <= 50, f"{column} has values over 50 characters.")

    # Primary-key order makes the inserts more efficient.
    return df.sort_values("Prescription_ID", ignore_index=True)


def fetch_one(cursor, sql, params=()):
    cursor.execute(sql, params)
    return cursor.fetchone()


def check_id_columns(cursor):
    """New CHAR columns must match the parent columns for foreign keys."""
    default = fetch_one(
        cursor,
        "SELECT DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME "
        "FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s",
        (DATABASE,),
    )

    for table, column in (
        ("prescriptions", "Prescription_ID"),
        ("medications", "Medication_ID"),
    ):
        parent = fetch_one(
            cursor,
            "SELECT COLUMN_TYPE, CHARACTER_SET_NAME, COLLATION_NAME "
            "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = %s "
            "AND TABLE_NAME = %s AND COLUMN_NAME = %s",
            (DATABASE, table, column),
        )
        require(parent is not None, f"{table}.{column} was not found.")

        column_type = parent[0]
        if isinstance(column_type, (bytes, bytearray)):
            column_type = column_type.decode()

        print(f"  {table}.{column}: {column_type}, {parent[1]}, {parent[2]}")
        require(
            column_type.lower() == "char(36)"
            and tuple(parent[1:]) == tuple(default),
            f"{table}.{column} does not match the database default "
            f"{tuple(default)}; the foreign key could fail.",
        )


def check_parent_ids(cursor, df):
    """Every CSV ID must exist in its parent table."""
    for table, column in (
        ("medications", "Medication_ID"),
        ("prescriptions", "Prescription_ID"),
    ):
        missing = set(df[column].unique())
        total = len(missing)
        cursor.execute(f"SELECT {column} FROM {table}")
        while rows := cursor.fetchmany(20000):
            missing.difference_update(row[0] for row in rows)

        print(f"  {column}: {total - len(missing):,} of {total:,} found")
        require(not missing, f"{len(missing):,} {column} values not in {table}.")


def target_row_count(cursor):
    """Return the target row count, or None if the table does not exist."""
    exists = fetch_one(
        cursor,
        "SELECT COUNT(*) FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s",
        (DATABASE, TARGET_TABLE),
    )[0]

    if not exists:
        return None

    return fetch_one(cursor, f"SELECT COUNT(*) FROM {TARGET_TABLE}")[0]


def insert_rows(cursor, df):
    for start in range(0, len(df), BATCH_SIZE):
        chunk = df.iloc[start:start + BATCH_SIZE]
        # tolist() converts values to plain Python types for MySQL.
        cursor.executemany(
            INSERT_SQL,
            list(zip(*(chunk[column].tolist() for column in SOURCE_COLUMNS))),
        )
        done = start + len(chunk)
        if done % 100000 == 0 or done == len(df):
            print(f"  Inserted {done:,} / {len(df):,} (not yet committed)")


def run(load):
    print("Checking source file...")
    df = read_source()
    print(f"  Valid rows: {len(df):,}")

    connection = mysql.connector.connect(
        host="localhost",
        user="root",
        password=getpass.getpass("MySQL password (hidden): "),
        database=DATABASE,
        autocommit=False,
    )

    try:
        connection.start_transaction(readonly=not load)
        cursor = connection.cursor()

        print("Checking ID columns...")
        check_id_columns(cursor)

        print("Checking target table...")
        existing = target_row_count(cursor)
        if existing is None:
            print(f"  {TARGET_TABLE} has not been created yet.")
            require(not load, "Create the target table before loading.")
        else:
            print(f"  Existing rows: {existing:,}")
            require(existing == 0, "The target table already contains data.")

        print("Checking that IDs exist in the database...")
        check_parent_ids(cursor, df)

        if not load:
            print("\nCHECK ONLY: all checks passed. Nothing was modified.")
            return

        print("Loading...")
        insert_rows(cursor, df)

        final = target_row_count(cursor)
        require(
            final == len(df),
            f"Expected {len(df):,} rows but found {final:,}.",
        )

        connection.commit()
        print(f"\nLOAD COMPLETED: {final:,} rows verified and committed.")

    finally:
        # Has no effect after a successful commit.
        if connection.is_connected():
            connection.rollback()
            connection.close()


def main():
    parser = argparse.ArgumentParser(
        description="Check or load prescription_medications."
    )
    parser.add_argument(
        "--load",
        action="store_true",
        help="load the data (default: check only)",
    )
    args = parser.parse_args()

    try:
        run(args.load)
    except (CheckFailed, mysql.connector.Error) as error:
        print(f"\nSTOPPED: {error}\nNo rows were committed.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
