"""Doctor and department APIs (read-only)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from ..dependencies import (
    DatabaseDep, PageDep, not_deleted, order_by, starts_with,
)
from ..schemas import Department, DoctorDetail, DoctorSummary, Page


router = APIRouter()

SUMMARY_COLUMNS = """
    d.Doctor_ID AS doctor_id, d.First_Name AS first_name,
    d.Last_Name AS last_name, d.Specialization AS specialization,
    d.Department_ID AS department_id,
    dep.Department_Name AS department_name,
    d.Availability_Status AS availability_status, d.Status AS status
"""

DETAIL_COLUMNS = SUMMARY_COLUMNS + """,
    d.Middle_Name AS middle_name, d.Gender AS gender,
    d.Qualification AS qualification,
    d.Years_of_Experience AS years_of_experience,
    d.Consultation_Fee AS consultation_fee,
    d.Consultation_Duration_Minutes AS consultation_duration_minutes,
    d.Shift AS shift, d.Employment_Type AS employment_type,
    d.Joining_Date AS joining_date
"""

SOURCE = """
    doctors d
    JOIN departments dep ON dep.Department_ID = d.Department_ID
"""


@router.get("/departments", response_model=list[Department],
            tags=["Departments"])
def list_departments(db: DatabaseDep):
    return db.fetch_all(f"""
        SELECT dep.Department_ID AS department_id,
               dep.Department_Name AS department_name,
               dep.Department_Code AS department_code,
               dep.Department_Type AS department_type,
               dep.Location AS location,
               dep.Floor_Number AS floor_number,
               dep.Status AS status, dep.Capacity AS capacity,
               dep.Extension_Number AS extension,
               COALESCE(dep.Is_24x7, 0) AS open_all_day,
               TIME_FORMAT(dep.Opening_Time, '%H:%i') AS opens,
               TIME_FORMAT(dep.Closing_Time, '%H:%i') AS closes,
               (SELECT COUNT(*) FROM doctors d
                WHERE d.Department_ID = dep.Department_ID
                  AND {not_deleted('d')}) AS doctors
        FROM departments dep
        WHERE {not_deleted('dep')}
        ORDER BY dep.Department_Name
    """)


@router.get("/doctors", response_model=Page[DoctorSummary], tags=["Doctors"])
def list_doctors(
    db: DatabaseDep,
    paging: PageDep,
    search: Annotated[
        str | None,
        Query(min_length=2, max_length=100,
              description="Start of the first or last name"),
    ] = None,
    specialization: Annotated[str | None, Query(max_length=100)] = None,
    department_id: UUID | None = None,
    sort: Literal["name", "-name", "specialization", "-specialization",
                  "department", "-department"] = "name",
):
    conditions, params = [not_deleted("d")], []
    if search:
        conditions.append("(d.Last_Name LIKE %s OR d.First_Name LIKE %s)")
        params += [starts_with(search)] * 2
    if specialization:
        conditions.append("d.Specialization = %s")
        params.append(specialization)
    if department_id:
        conditions.append("d.Department_ID = %s")
        params.append(str(department_id))

    return db.fetch_page(
        SUMMARY_COLUMNS,
        f"{SOURCE} WHERE {' AND '.join(conditions)}",
        order_by(sort, {"name": "d.Last_Name, d.First_Name",
                        "specialization": "d.Specialization",
                        "department": "dep.Department_Name"},
                 "d.Doctor_ID"),
        tuple(params), paging.page, paging.page_size,
    )


@router.get("/doctors/{doctor_id}", response_model=DoctorDetail,
            tags=["Doctors"])
def get_doctor(doctor_id: UUID, db: DatabaseDep):
    doctor = db.fetch_one(
        f"SELECT {DETAIL_COLUMNS} FROM {SOURCE} "
        f"WHERE d.Doctor_ID = %s AND {not_deleted('d')}",
        (str(doctor_id),),
    )
    if not doctor:
        raise HTTPException(404, "Doctor not found.")
    return doctor
