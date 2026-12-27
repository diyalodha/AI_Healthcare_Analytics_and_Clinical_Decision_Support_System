"""Appointments and the notifications about them."""

from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query

from ..auth import (
    AuditDep, CurrentUser, CurrentUserDep, PatientDep, RiskReviewerDep,
    UserManagerDep,
)
from ..dependencies import (
    DatabaseDep, DateRangeDep, PageDep, PatientIdDep, lock, not_deleted,
)
from ..notify import tell, tell_patient
from ..schemas import (
    Appointment, AppointmentChange, Created, NewAppointment, Notification,
    NotificationCount, Page, PatientBooking, ReadNotifications,
)
from .care import new_number


router = APIRouter(tags=["Appointments and notifications"])

MINUTES = 30
SOURCE = """
    appointments t
    JOIN patients p ON p.Patient_ID = t.Patient_ID
    JOIN doctors doc ON doc.Doctor_ID = t.Doctor_ID
    JOIN departments dep ON dep.Department_ID = t.Department_ID
"""
COLUMNS = """
    t.Appointment_ID AS appointment_id, t.Appointment_Date AS date,
    TIME_FORMAT(t.Appointment_Time, '%H:%i') AS time,
    t.Appointment_Type AS appointment_type, t.Status AS status,
    t.Patient_ID AS patient_id, t.Doctor_ID AS doctor_id,
    CONCAT(p.First_Name, ' ', p.Last_Name) AS patient_name,
    CONCAT(doc.First_Name, ' ', doc.Last_Name) AS doctor_name,
    dep.Department_Name AS department_name, {reason}
"""


def visible_to(user: CurrentUser) -> tuple[str, list]:
    """Which appointments a user may see."""
    if user.patient_id:
        return "t.Patient_ID = %s", [user.patient_id]
    if user.can_manage_users or user.sees_all_patients:
        return "1 = 1", []
    if user.can_view_patients:
        return "t.Doctor_ID = %s", [user.doctor_id]
    raise HTTPException(403, "Your role cannot view appointments.")


def columns_for(user: CurrentUser) -> str:
    # The reason for a visit is medical, so an admin does not see it.
    return COLUMNS.replace("{reason}", (
        "NULL AS reason, NULL AS notes" if user.can_manage_users
        else "t.Reason AS reason, " + (
            "NULL AS notes" if user.patient_id
            else "t.Appointment_Notes AS notes")))


@router.get("/appointments", response_model=Page[Appointment])
def list_appointments(
    user: CurrentUserDep, db: DatabaseDep, audit: AuditDep, paging: PageDep,
    dates: DateRangeDep,
    status: Literal["Scheduled", "Completed", "Cancelled",
                    "No Show"] | None = None,
    newest_first: Annotated[bool, Query()] = False,
):
    """Patients see their own, doctors theirs, nurses and admins all."""
    where, params = visible_to(user)
    if status:
        where += " AND t.Status = %s"
        params.append(status)
    in_range, days = dates.where("t.Appointment_Date")
    audit.record("VIEW", "Appointments", "Listed appointments", user,
                 table="appointments")
    way = "DESC" if newest_first else "ASC"
    return db.fetch_page(
        columns_for(user),
        f"{SOURCE} WHERE {where} AND {not_deleted('t')}{in_range}",
        f"t.Appointment_Date {way}, t.Appointment_Time {way}, "
        "t.Appointment_ID",
        (*params, *days), paging.page, paging.page_size)


def check_time(cursor, doctor_id: str, patient_id: str, day: date,
               time: str, other_than: str = "") -> str:
    """Refuse a time that is not free. Returns the doctor's department."""
    when = datetime.combine(day, datetime.strptime(time, "%H:%M").time())
    if when <= datetime.now():
        raise HTTPException(422, "Choose a time in the future.")
    if day > date.today() + timedelta(days=365):
        raise HTTPException(422, "Choose a day within the next year.")
    # Two bookings for one doctor or one patient must not cross.
    lock(cursor, f"doctor-{doctor_id}")
    lock(cursor, f"patient-{patient_id}")
    cursor.execute(
        f"""
        SELECT d.Department_ID AS department,
               COALESCE(dep.Is_24x7, 0) OR dep.Opening_Time IS NULL
               OR (%s >= dep.Opening_Time AND %s < dep.Closing_Time) AS open,
               TIME_FORMAT(dep.Opening_Time, '%H:%i') AS opens,
               TIME_FORMAT(dep.Closing_Time, '%H:%i') AS closes
        FROM doctors d
        JOIN departments dep ON dep.Department_ID = d.Department_ID
        WHERE d.Doctor_ID = %s AND COALESCE(d.Status, 'Active') = 'Active'
          AND {not_deleted('d')}
        """, (time, time, doctor_id))
    doctor = cursor.fetchone()
    if not doctor:
        raise HTTPException(422, "This doctor does not see patients now.")
    if not doctor["open"]:
        raise HTTPException(
            422, f"The department is open from {doctor['opens']} to "
                 f"{doctor['closes']}.")
    cursor.execute(
        f"""
        SELECT t.Doctor_ID = %s AS doctor FROM appointments t
        WHERE t.Appointment_Date = %s
          AND (t.Doctor_ID = %s OR t.Patient_ID = %s)
          AND t.Status NOT IN ('Cancelled', 'No Show')
          AND t.Appointment_ID <> %s AND {not_deleted('t')}
          AND ABS(TIME_TO_SEC(TIMEDIFF(t.Appointment_Time, %s)))
              < 60 * COALESCE(t.Estimated_Duration_Minutes, {MINUTES})
        ORDER BY doctor DESC LIMIT 1
        """, (doctor_id, day, doctor_id, patient_id, other_than, time))
    taken = cursor.fetchone()
    if taken:
        raise HTTPException(
            409, "The doctor is busy at this time." if taken["doctor"]
            else "The patient has another appointment at this time.")
    return doctor["department"]


def book(cursor, user: CurrentUser, audit, patient_id: str, doctor_id: str,
         body: NewAppointment) -> str:
    department = check_time(cursor, doctor_id, patient_id, body.date,
                            body.time)
    appointment_id = str(uuid4())
    cursor.execute(
        """
        INSERT INTO appointments (
            Appointment_ID, Patient_ID, Doctor_ID, Department_ID,
            Appointment_Number, Appointment_Date, Appointment_Time,
            Estimated_Duration_Minutes, Appointment_Type, Consultation_Mode,
            Reason, Payment_Status, AI_Risk_Level, Created_By
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, NULL, %s)
        """,
        (appointment_id, patient_id, doctor_id, department,
         new_number("AP", appointment_id), body.date, body.time, MINUTES,
         body.appointment_type,
         "Online" if body.appointment_type == "Telemedicine" else "Offline",
         body.reason, user.username[:50]))
    audit.record("INSERT", "Appointments", "Booked an appointment", user,
                 table="appointments", record_id=appointment_id,
                 cursor=cursor)
    return appointment_id


def when(day: date, time: str) -> str:
    return f"{day.day} {day:%b %Y} at {time}"


@router.post("/patients/{patient_id}/appointments", response_model=Created,
             status_code=201)
def book_for_patient(patient_id: PatientIdDep, body: NewAppointment,
                     doctor: RiskReviewerDep, db: DatabaseDep,
                     audit: AuditDep):
    """A doctor books a visit of their own patient to themselves."""
    with db.transaction() as cursor:
        found = book(cursor, doctor, audit, patient_id, doctor.doctor_id,
                     body)
        tell_patient(cursor, patient_id, doctor, "Appointment",
                     "New appointment",
                     f"Dr. {doctor.full_name} booked you for "
                     f"{when(body.date, body.time)}.",
                     "/appointments", found)
    return {"id": found}


@router.post("/me/appointments", response_model=Created, status_code=201)
def book_for_myself(patient: PatientDep, body: PatientBooking,
                    db: DatabaseDep, audit: AuditDep):
    """A patient books a doctor who has treated them before."""
    doctor_id = str(body.doctor_id)
    if doctor_id not in {d["doctor_id"]
                         for d in treating_doctors(db, patient.patient_id)}:
        raise HTTPException(422, "Choose one of your own doctors.")
    with db.transaction() as cursor:
        found = book(cursor, patient, audit, patient.patient_id, doctor_id,
                     body)
        tell(cursor, patient, "Appointment", "New appointment",
             f"{patient.full_name} booked {when(body.date, body.time)}.",
             "/appointments", found, doctor_id=doctor_id)
    return {"id": found}


def treating_doctors(db, patient_id: str) -> list[dict]:
    treated = " UNION ".join(
        f"SELECT x.{column} AS id FROM {table} x "
        f"WHERE x.Patient_ID = %s AND {not_deleted('x')}"
        for table, column in (
            ("admissions", "Admitting_Doctor_ID"), ("diagnoses", "Doctor_ID"),
            ("prescriptions", "Doctor_ID")))
    return db.fetch_all(
        f"""
        SELECT d.Doctor_ID AS doctor_id,
               CONCAT(d.First_Name, ' ', d.Last_Name) AS name,
               d.Specialization AS specialization,
               dep.Department_Name AS department_name
        FROM ({treated}) treated
        JOIN doctors d ON d.Doctor_ID = treated.id
        JOIN departments dep ON dep.Department_ID = d.Department_ID
        WHERE {not_deleted('d')} ORDER BY d.Last_Name, d.First_Name
        """, (patient_id,) * 3)


@router.get("/doctors/{doctor_id}/free-times", response_model=list[str])
def free_times(doctor_id: UUID, day: date, user: CurrentUserDep,
               db: DatabaseDep):
    """Half hours in the department's opening hours that are not taken."""
    wanted = str(doctor_id)
    if user.patient_id and wanted not in {
            d["doctor_id"] for d in treating_doctors(db, user.patient_id)}:
        raise HTTPException(404, "Doctor not found.")
    doctor = db.fetch_one(
        f"""
        SELECT COALESCE(dep.Is_24x7, 0) OR dep.Opening_Time IS NULL AS always,
               TIME_TO_SEC(dep.Opening_Time) DIV 60 AS opens,
               TIME_TO_SEC(dep.Closing_Time) DIV 60 AS closes
        FROM doctors d
        JOIN departments dep ON dep.Department_ID = d.Department_ID
        WHERE d.Doctor_ID = %s AND {not_deleted('d')}
        """, (wanted,))
    if not doctor:
        raise HTTPException(404, "Doctor not found.")
    taken = db.fetch_all(
        f"""
        SELECT TIME_TO_SEC(t.Appointment_Time) DIV 60 AS start,
               COALESCE(t.Estimated_Duration_Minutes, {MINUTES}) AS minutes
        FROM appointments t
        WHERE t.Doctor_ID = %s AND t.Appointment_Date = %s
          AND t.Status NOT IN ('Cancelled', 'No Show')
          AND {not_deleted('t')}
        """, (wanted, day))
    first, last = ((0, 24 * 60) if doctor["always"]
                   else (doctor["opens"], doctor["closes"]))
    now = datetime.now()
    midnight = datetime.combine(day, datetime.min.time())
    return [f"{minute // 60:02}:{minute % 60:02}"
            for minute in range(first, last - MINUTES + 1, MINUTES)
            if midnight + timedelta(minutes=minute) > now
            and all(abs(minute - row["start"]) >= max(MINUTES, row["minutes"])
                    for row in taken)]


@router.patch("/appointments/{appointment_id}", response_model=Created)
def change_appointment(appointment_id: UUID, body: AppointmentChange,
                       user: CurrentUserDep, db: DatabaseDep,
                       audit: AuditDep):
    """Move, cancel or finish a booked appointment."""
    where, params = visible_to(user)
    # A nurse sees every appointment but changes none.
    if user.sees_all_patients:
        raise HTTPException(403, "Your role cannot change appointments.")
    if body.status in ("Completed", "No Show") and not user.doctor_id:
        raise HTTPException(403, "Only the doctor can do this.")
    if body.notes and not user.doctor_id:
        raise HTTPException(403, "Only the doctor can write notes.")
    record_id = str(appointment_id)
    old = db.fetch_one(
        "SELECT t.Patient_ID AS patient_id, t.Doctor_ID AS doctor_id, "
        "t.Appointment_Date AS date, "
        "TIME_FORMAT(t.Appointment_Time, '%H:%i') AS time "
        f"FROM appointments t WHERE t.Appointment_ID = %s AND {where} "
        f"AND {not_deleted('t')}", (record_id, *params))
    if not old:
        raise HTTPException(404, "Appointment not found.")
    if body.status in ("Completed", "No Show") and old["date"] > date.today():
        raise HTTPException(422, "This appointment is still in the future.")

    day, time = body.date or old["date"], body.time or old["time"]
    moved = (day, time) != (old["date"], old["time"])
    by = user.username[:50]
    with db.transaction() as cursor:
        if moved:
            check_time(cursor, old["doctor_id"], old["patient_id"], day,
                       time, record_id)
        cursor.execute(
            "UPDATE appointments SET Appointment_Date = %s, "
            "Appointment_Time = %s, Status = %s, "
            "Appointment_Notes = COALESCE(%s, Appointment_Notes), "
            "Updated_By = %s, Record_Version = Record_Version + 1 "
            "WHERE Appointment_ID = %s AND Status = 'Scheduled'",
            (day, time, body.status or "Scheduled", body.notes, by,
             record_id))
        if cursor.rowcount != 1:
            raise HTTPException(
                409, "This appointment is already finished or cancelled.")
        what = body.status or ("Moved" if moved else "Changed")
        if moved or body.status == "Cancelled":
            title = f"Appointment {what.lower()}"
            text = (f"The appointment on {when(old['date'], old['time'])} "
                    + (f"is now on {when(day, time)}." if moved
                       else "was cancelled."))
            if not user.patient_id:
                tell_patient(cursor, old["patient_id"], user, "Appointment",
                             title, text, "/appointments", record_id)
            if not user.doctor_id:
                tell(cursor, user, "Appointment", title, text,
                     "/appointments", record_id, doctor_id=old["doctor_id"])
        audit.record("UPDATE", "Appointments", f"{what} an appointment",
                     user, table="appointments", record_id=record_id,
                     cursor=cursor)
    return {"id": record_id}


# ------------------------------------------------------------
# Notifications
# ------------------------------------------------------------

def addressed_to(user: CurrentUser) -> tuple[str, tuple]:
    if user.patient_id:
        return "n.Patient_ID = %s", (user.patient_id,)
    if user.doctor_id:
        return "n.Doctor_ID = %s", (user.doctor_id,)
    return "n.User_ID = %s", (user.user_id,)


@router.get("/notifications", response_model=Page[Notification])
def list_notifications(user: CurrentUserDep, db: DatabaseDep,
                       paging: PageDep, unread: bool = False):
    """The user's own notifications, newest first."""
    mine, params = addressed_to(user)
    return db.fetch_page(
        """
        n.Notification_ID AS notification_id,
        n.Notification_Title AS title, n.Notification_Message AS message,
        n.Notification_Type AS kind, n.Is_Read AS is_read,
        n.Sent_Time AS sent_at, n.Action_URL AS path
        """,
        f"notifications n WHERE {mine}"
        + (" AND n.Is_Read = 0" if unread else ""),
        "n.Sent_Time DESC, n.Notification_ID",
        params, paging.page, paging.page_size)


@router.post("/notifications/read", status_code=204)
def mark_as_read(body: ReadNotifications, user: CurrentUserDep,
                 db: DatabaseDep):
    """Mark one of the user's own notifications as read, or all of them."""
    mine, params = addressed_to(user)
    if body.notification_id:
        mine += " AND n.Notification_ID = %s"
        params += (str(body.notification_id),)
    with db.transaction() as cursor:
        cursor.execute(
            "UPDATE notifications n SET n.Is_Read = 1, n.Read_Time = NOW(), "
            "n.Read_By = %s, n.Notification_Status = 'Read' "
            f"WHERE {mine} AND n.Is_Read = 0", (user.username[:100], *params))


@router.get("/notifications/summary", response_model=list[NotificationCount])
def summarise_notifications(manager: UserManagerDep, db: DatabaseDep):
    """How many were sent and read, without their text."""
    return db.fetch_all(
        """
        SELECT n.Notification_Type AS kind,
               IF(n.Patient_ID IS NULL, 'Doctors', 'Patients') AS sent_to,
               COUNT(*) AS sent, COALESCE(SUM(n.Is_Read), 0) AS seen,
               MAX(n.Sent_Time) AS latest
        FROM notifications n GROUP BY kind, sent_to ORDER BY kind, sent_to
        """)
