"""
76 - REPAIR BLANK LINKS IN TWO MAPPING TABLES

Three doctors were loaded after the mapping tables were built, which
left some links blank. This fills only those blanks:

    patient_diagnoses_map.Admission_ID
        copied from the same Diagnosis_ID in diagnoses

    patient_diseases_map.Diagnosed_By_Doctor_ID
        copied from the matching diagnosis (same patient, disease and
        date), choosing the highest Diagnosis_ID as script 53 does

Usage (from the project root):
    python backend/etl/76_repair_blank_links.py
        Check only. Shows what would change; changes nothing.

    python backend/etl/76_repair_blank_links.py --apply
        Applies both repairs in one transaction.

Safety:
    - Existing values are never changed, and no rows are added or deleted.
    - Stops unless the number of blanks is the expected number, and rolls
      back unless every blank is filled.
    - Repaired rows are marked Updated_By = 'ETL_76', so they can be found.
"""

import argparse
import getpass
import sys

import mysql.connector


# table, key, blank column, expected blanks, query returning (row key, value)
REPAIRS = [
    (
        "patient_diagnoses_map", "Diagnosis_ID", "Admission_ID", 622,
        """
        SELECT m.Diagnosis_ID, d.Admission_ID
        FROM patient_diagnoses_map m
        JOIN diagnoses d
          ON d.Diagnosis_ID = m.Diagnosis_ID
         AND d.Patient_ID = m.Patient_ID
        WHERE m.Admission_ID IS NULL
          AND d.Admission_ID IS NOT NULL
        """,
    ),
    (
        "patient_diseases_map", "Patient_Disease_ID",
        "Diagnosed_By_Doctor_ID", 651,
        """
        SELECT m.Patient_Disease_ID, d.Doctor_ID
        FROM patient_diseases_map m
        JOIN diagnoses d
          ON d.Patient_ID = m.Patient_ID
         AND d.Disease_ID = m.Disease_ID
         AND DATE(d.Diagnosis_Date) = m.Diagnosis_Date
        WHERE m.Diagnosed_By_Doctor_ID IS NULL
        ORDER BY d.Diagnosis_ID
        """,
    ),
]


class RepairStopped(Exception):
    """The data is not as expected; nothing should be changed."""


def count_blank(cursor, table, column):
    cursor.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} IS NULL")
    return cursor.fetchone()[0]


def repair(cursor, table, key, column, expected, query, apply):
    blank = count_blank(cursor, table, column)
    print(f"\n{table}.{column}: {blank:,} blank")

    if blank == 0:
        print("  Nothing to repair.")
        return

    if blank != expected:
        raise RepairStopped(f"Expected {expected:,} blanks, found {blank:,}.")

    # Rows arrive in Diagnosis_ID order, so the highest one is kept.
    cursor.execute(query)
    values = dict(cursor.fetchall())
    print(f"  Source values found: {len(values):,}")

    if len(values) != blank or None in values.values():
        raise RepairStopped(f"Not every blank in {table} has a source value.")

    if not apply:
        return

    cursor.executemany(
        f"UPDATE {table} SET {column} = %s, Updated_By = 'ETL_76' "
        f"WHERE {key} = %s AND {column} IS NULL",
        [(value, row_key) for row_key, value in values.items()],
    )

    updated = cursor.rowcount
    if updated != blank or count_blank(cursor, table, column) != 0:
        raise RepairStopped(f"Unexpected result while updating {table}.")
    print(f"  Filled: {updated:,}")


def main():
    parser = argparse.ArgumentParser(description="Repair blank mapping links.")
    parser.add_argument("--apply", action="store_true",
                        help="apply the repairs (default: check only)")
    apply = parser.parse_args().apply

    connection = None
    try:
        connection = mysql.connector.connect(
            host="localhost",
            user="root",
            password=getpass.getpass("MySQL password (hidden): "),
            database="healthcare_ai_db",
            autocommit=False,
        )
        connection.start_transaction(readonly=not apply)
        cursor = connection.cursor()

        for item in REPAIRS:
            repair(cursor, *item, apply)

        if apply:
            connection.commit()
            print("\nREPAIR COMPLETED and committed.")
        else:
            print("\nCHECK ONLY: nothing was modified.")
        return 0

    except (RepairStopped, mysql.connector.Error) as error:
        print(f"\nSTOPPED: {error}\nNothing was committed.")
        return 1

    finally:
        # Has no effect after a successful commit.
        if connection and connection.is_connected():
            connection.rollback()
            connection.close()


if __name__ == "__main__":
    sys.exit(main())
