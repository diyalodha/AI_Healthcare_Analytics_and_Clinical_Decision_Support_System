"""Response formats. Only the fields listed here leave the API."""

from datetime import date, datetime
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import (
    BaseModel, ConfigDict, Field, SecretStr, StringConstraints,
    model_validator,
)


Item = TypeVar("Item")


class Page(BaseModel, Generic[Item]):
    items: list[Item]
    total: int
    page: int
    page_size: int


class Health(BaseModel):
    status: str
    database: str


class PatientSummary(BaseModel):
    patient_id: str
    first_name: str
    last_name: str
    date_of_birth: date
    gender: str
    blood_group: str | None
    city: str | None
    risk_category: str | None
    status: str | None


class PatientDetail(PatientSummary):
    """Leaves out government ID, contact details and street address."""

    middle_name: str | None
    height_cm: float | None
    weight_kg: float | None
    bmi: float | None
    state: str | None
    marital_status: str | None
    occupation: str | None
    smoking_status: str | None
    alcohol_consumption: str | None
    physical_activity: str | None
    family_history: bool | None
    known_allergies: str | None
    registration_date: date
    last_visit_date: date | None
    latest_health_score: float | None


class Department(BaseModel):
    department_id: str
    department_name: str
    department_code: str
    department_type: str
    location: str | None
    floor_number: int | None
    status: str | None


class DoctorSummary(BaseModel):
    doctor_id: str
    first_name: str
    last_name: str
    specialization: str
    department_id: str
    department_name: str
    availability_status: str | None
    status: str | None


class DoctorDetail(DoctorSummary):
    middle_name: str | None
    gender: str
    qualification: str
    years_of_experience: int | None
    consultation_fee: float | None
    consultation_duration_minutes: int | None
    shift: str | None
    employment_type: str | None
    joining_date: date


class Admission(BaseModel):
    admission_id: str
    admission_number: str
    admission_date: datetime
    actual_discharge_date: date | None
    admission_type: str
    current_status: str | None
    length_of_stay: int | None
    room_number: str | None
    is_icu_admission: bool | None
    department_name: str
    doctor_id: str
    doctor_name: str


class Diagnosis(BaseModel):
    diagnosis_id: str
    diagnosis_number: str
    diagnosis_date: datetime
    disease_id: str
    disease_name: str
    icd10_code: str | None
    severity: str | None
    diagnosis_status: str | None
    admission_id: str | None
    doctor_id: str
    doctor_name: str


class PrescribedMedication(BaseModel):
    medication_id: str
    medication_name: str
    dosage: str
    frequency: str
    duration_days: int
    route: str
    medication_status: str


class Prescription(BaseModel):
    prescription_id: str
    prescription_number: str
    prescription_date: datetime
    prescription_type: str | None
    prescription_status: str | None
    diagnosis_id: str
    disease_name: str
    admission_id: str | None
    doctor_id: str
    doctor_name: str
    medications: list[PrescribedMedication]


class LabResult(BaseModel):
    lab_result_id: str
    test_date: datetime
    result_date: datetime | None
    test_name: str
    result_value: str | None
    numeric_result_value: float | None
    unit: str | None
    reference_min_value: float | None
    reference_max_value: float | None
    result_status: str | None
    abnormal_flag: bool | None
    admission_id: str | None


class VitalSigns(BaseModel):
    vital_record_id: str
    recorded_datetime: datetime
    temperature_c: float | None
    heart_rate_bpm: int | None
    respiratory_rate: int | None
    oxygen_saturation: float | None
    blood_pressure_systolic: int | None
    blood_pressure_diastolic: int | None
    blood_glucose: float | None
    bmi: float | None
    pain_score: int | None
    early_warning_score: int | None
    abnormal_flag: bool | None


# ------------------------------------------------------------
# Login and users
# ------------------------------------------------------------

NewPassword = Annotated[SecretStr, Field(min_length=12, max_length=128)]
RoleName = Literal["Admin", "Doctor", "Nurse", "Data Analyst"]


class Token(BaseModel):
    access_token: str
    token_type: str
    expires_in_minutes: int
    must_change_password: bool


class Me(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    username: str
    full_name: str
    role: str
    doctor_id: str | None
    must_change_password: bool
    can_view_patients: bool
    can_manage_users: bool


class PasswordChange(BaseModel):
    current_password: Annotated[SecretStr, Field(max_length=128)]
    new_password: NewPassword


class PasswordReset(BaseModel):
    temporary_password: NewPassword


class UserStatus(BaseModel):
    account_status: Literal["Active", "Inactive"]


class NewUser(BaseModel):
    username: Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{3,50}$")]
    full_name: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=150)]
    role: RoleName
    temporary_password: NewPassword
    email: Annotated[
        str | None, Field(max_length=150, pattern=r"^[^@\s]+@[^@\s]+$")
    ] = None
    doctor_id: UUID | None = None

    @model_validator(mode="after")
    def doctor_link_matches_role(self):
        if (self.role == "Doctor") != (self.doctor_id is not None):
            raise ValueError(
                "doctor_id is required for doctors and not allowed for "
                "other roles")
        return self


class User(BaseModel):
    user_id: str
    username: str
    full_name: str
    email: str | None
    role: str | None
    doctor_id: str | None
    account_status: str | None
    last_login: datetime | None
    must_change_password: bool
    is_locked: bool


class AuditEntry(BaseModel):
    audit_id: str
    action_timestamp: datetime
    username: str | None
    user_role: str | None
    action_type: str
    module_name: str | None
    action_description: str | None
    record_id: str | None
    api_endpoint: str | None
    ip_address: str | None
    action_status: str | None
