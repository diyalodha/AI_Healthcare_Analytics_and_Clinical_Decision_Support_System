"""Notifications inside the website. Nothing is sent by email or SMS."""

from uuid import uuid4

from .auth import CurrentUser


def tell(cursor, sender: CurrentUser, kind: str, title: str, message: str,
         path: str, record_id: str, patient_id: str | None = None,
         doctor_id: str | None = None) -> None:
    """Save a notification for one patient or one doctor.

    It is part of the caller's transaction, so it only exists if the change
    that it tells about was saved.
    """
    cursor.execute(
        """
        INSERT INTO notifications (
            Notification_ID, Patient_ID, Doctor_ID, Related_Record_ID,
            Notification_Title, Notification_Message, Notification_Type,
            Notification_Source, Notification_Status, Sent_Time, Action_URL,
            Data_Source, Created_By
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Delivered', NOW(), %s,
                  'Hospital_Records', %s)
        """,
        (str(uuid4()), patient_id, doctor_id, record_id, title, message,
         kind, "Doctor" if sender.doctor_id else "Hospital System", path,
         sender.username[:50]))


def tell_patient(cursor, patient_id: str, sender: CurrentUser, kind: str,
                 title: str, message: str, path: str,
                 record_id: str) -> None:
    """Only patients who have an account can read a notification."""
    cursor.execute(
        "SELECT u.User_ID FROM users u WHERE u.Patient_ID = %s LIMIT 1",
        (patient_id,))
    if cursor.fetchone():
        tell(cursor, sender, kind, title, message, path, record_id,
             patient_id=patient_id)
