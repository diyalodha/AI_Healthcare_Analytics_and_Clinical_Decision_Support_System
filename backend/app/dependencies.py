"""Values shared by the API routes."""

from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Query

from .auth import AuditDep, CurrentUser, CurrentUserDep, patient_viewer
from .database import Database, get_database


DatabaseDep = Annotated[Database, Depends(get_database)]


class PageParams:
    def __init__(
        self,
        page: Annotated[int, Query(ge=1, le=100000)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        self.page = page
        self.page_size = page_size


PageDep = Annotated[PageParams, Depends()]


class DateRange:
    """Only records from the first to the last day, both included."""

    def __init__(
        self,
        first: Annotated[date | None, Query(alias="from")] = None,
        last: Annotated[date | None, Query(alias="to")] = None,
    ):
        self._first = first
        self._last = last

    def where(self, column: str) -> tuple[str, list]:
        """SQL that starts with AND, or nothing, and its parameters."""
        sql, params = "", []
        if self._first:
            sql += f" AND {column} >= %s"
            params.append(self._first)
        if self._last and self._last < date.max:
            sql += f" AND {column} < %s"
            params.append(self._last + timedelta(days=1))
        return sql, params


DateRangeDep = Annotated[DateRange, Depends()]


def order_by(sort: str, columns: dict[str, str], last: str) -> str:
    """"-name" sorts by the column for "name", highest first."""
    direction = "DESC" if sort.startswith("-") else "ASC"
    return ", ".join(f"{column} {direction}" for column in
                     columns[sort.removeprefix("-")].split(", ")) + f", {last}"


def not_deleted(alias: str) -> str:
    """Hide soft-deleted records; NULL counts as not deleted."""
    return f"COALESCE({alias}.Is_Deleted, 0) = 0"


def starts_with(text: str) -> str:
    """Build a LIKE pattern, treating % and _ as ordinary characters."""
    escaped = text.strip()
    for character in ("\\", "%", "_"):
        escaped = escaped.replace(character, "\\" + character)
    return escaped + "%"


def has_name(alias: str, text: str) -> tuple[str, list]:
    """SQL and parameters to find people by first name, last name or both,
    in any order: "Rao", "Asha Rao", "Rao, Asha"."""
    words = text.replace(",", " ").split()[:5] or [text]
    pairs = [(" ".join(words),) * 2]
    either = [f"{alias}.Last_Name LIKE %s OR {alias}.First_Name LIKE %s"]
    # A first or last name can itself have several words.
    for split in range(1, len(words)):
        first, second = " ".join(words[:split]), " ".join(words[split:])
        for pair in ((first, second), (second, first)):
            pairs.append(pair)
            either.append(f"({alias}.Last_Name LIKE %s "
                          f"AND {alias}.First_Name LIKE %s)")
    return (f"({' OR '.join(either)})",
            [starts_with(name) for pair in pairs for name in pair])


def own_patients(user: CurrentUser) -> tuple[str, list]:
    """Return SQL listing the patients of a doctor, and its parameters."""
    sql = " UNION ".join(
        f"SELECT x.Patient_ID FROM {table} x "
        f"WHERE x.{column} = %s AND {not_deleted('x')}"
        for table, column in (
            ("admissions", "Admitting_Doctor_ID"),
            ("diagnoses", "Doctor_ID"),
            ("prescriptions", "Doctor_ID"),
        )
    )
    # A missing doctor ID matches nothing, so access is refused.
    return sql, [user.doctor_id] * 3


def lock(cursor, name: str) -> None:
    """Make changes with the same name wait for each other.

    MySQL frees the lock when the connection goes back to the pool, which
    is after the commit.
    """
    cursor.execute("SELECT GET_LOCK(%s, 5) AS free", (name,))
    if not cursor.fetchone()["free"]:
        raise HTTPException(409, "Please try again in a moment.")


def viewable_patient(patient_id: UUID, user: CurrentUserDep,
                     db: DatabaseDep, audit: AuditDep) -> str:
    """Return the patient ID if this user may see the patient.

    Another doctor's patient gives the same 404 as a missing one, so the
    response does not reveal who is a patient. Every attempt is audited.
    """
    if not user.patient_id:
        patient_viewer(user, audit)
    wanted = str(patient_id)
    found = db.fetch_one(
        "SELECT p.Patient_ID FROM patients p "
        f"WHERE p.Patient_ID = %s AND {not_deleted('p')}", (wanted,),
    )
    if user.patient_id:
        # A patient's login opens this one record and no other.
        found = found if wanted == user.patient_id else None
    elif found and not user.sees_all_patients:
        sql, params = own_patients(user)
        found = db.fetch_one(
            f"SELECT mine.Patient_ID FROM ({sql}) mine "
            "WHERE mine.Patient_ID = %s", (*params, wanted),
        )
    audit.record(
        "VIEW", "Patients",
        "Viewed patient record" if found else "Patient record refused",
        user, table="patients", record_id=wanted, success=bool(found),
    )
    if not found:
        raise HTTPException(404, "Patient not found.")
    return wanted


PatientIdDep = Annotated[str, Depends(viewable_patient)]
