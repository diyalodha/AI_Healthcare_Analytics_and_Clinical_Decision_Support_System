"""Response formats. Only the fields listed here leave the API."""

from datetime import date, datetime
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import (
    BaseModel, ConfigDict, Field, SecretStr, StringConstraints,
    model_validator,
)


Item = TypeVar("Item")
# For fields that are called "date" and may be empty.
Day = date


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


class DirectoryPatient(BaseModel):
    """What an admin may see of a patient: nothing medical."""

    patient_id: str
    first_name: str
    last_name: str
    age: int
    city: str | None
    status: str | None


class Department(BaseModel):
    department_id: str
    department_name: str
    department_code: str
    department_type: str
    location: str | None
    floor_number: int | None
    status: str | None
    capacity: int | None
    extension: str | None
    open_all_day: bool
    opens: str | None
    closes: str | None
    doctors: int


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
# Risk estimates, reviews and follow-ups
# ------------------------------------------------------------

DiseaseKey = Literal[
    "hypertension", "heart_disease", "stroke", "diabetes", "copd", "asthma",
    "kidney_disease",
]
RiskKey = DiseaseKey | Literal["readmission"]
RiskLevel = Literal["Low", "Medium", "High"]
ReviewStatus = Literal["Pending", "Approved", "Modified", "Rejected"]
Comment = Annotated[str, StringConstraints(
    strip_whitespace=True, min_length=1, max_length=2000)]
RISK_NOTE = (
    "Estimates from a statistical model, not a diagnosis. A Low estimate "
    "does not rule a disease out. The patients are synthetic.")


class Reasons(BaseModel):
    explanation: str
    # Effect of each input: above 0 raises the risk, below 0 lowers it.
    contributions: dict[str, float]


class SimilarPeople(BaseModel):
    """People of the real test data with an estimate in the same range, and
    how many of them had the disease or were readmitted."""

    from_percent: float
    to_percent: float | None
    people: int
    had_it: int


class RiskEstimate(BaseModel):
    """Low disease estimates have no result_id and need no review."""

    risk: RiskKey
    name: str
    risk_percent: float
    level: RiskLevel
    result_id: str | None = None
    reasons: Reasons | None = None
    review_status: ReviewStatus | None = None
    review_comments: str | None = None
    # Set if the doctor chose another level than the model.
    doctor_level: RiskLevel | None = None
    similar: SimilarPeople | None = None


class RiskGroup(BaseModel):
    model: str
    estimated_at: datetime
    estimates: list[RiskEstimate]


class PatientRisks(BaseModel):
    """A group is empty if the model could not score the patient. Diseases
    already recorded for the patient are not estimated."""

    patient_id: str
    note: str = RISK_NOTE
    diseases: RiskGroup | None
    readmission: RiskGroup | None


class SimilarDiseases(BaseModel):
    """People with the same other diseases, for one estimate."""

    risk: DiseaseKey
    name: str
    people: int


class TestedEstimates(BaseModel):
    """Cases that the models expected in the test data, and real ones."""

    estimates: int
    expected: int
    real: int


class Familiarity(BaseModel):
    """How many people like this patient the disease models learned from."""

    note: str = (
        "The models learned from adults in the USA who answered a health "
        "survey in 2023. Other countries and hospitals may differ, however "
        "many similar people there are.")
    learned_from: int
    # Same age group, sex, smoking and BMI class.
    same_person: int
    bmi: str
    smoking: str
    # Same age band and other diseases.
    ages: str
    same_diseases: list[SimilarDiseases]
    # With fewer people than this, the estimates were less reliable.
    few: int
    tested_few: TestedEstimates
    tested_enough: TestedEstimates


class WhatIfInputs(BaseModel):
    age: int
    bmi: float
    smoking: str
    recorded: list[DiseaseKey]


class WhatIfEstimate(BaseModel):
    """now or then is empty while the disease counts as recorded."""

    risk: DiseaseKey
    name: str
    average_percent: float
    now_percent: float | None
    now_level: RiskLevel | None
    then_percent: float | None
    then_level: RiskLevel | None


class WhatIf(BaseModel):
    note: str = (
        "Shows how the model's estimates react to other inputs. It does not "
        "show what a treatment would achieve. Nothing is saved.")
    recorded: WhatIfInputs
    estimates: list[WhatIfEstimate]


class PendingReview(BaseModel):
    result_id: str
    risk: RiskKey
    name: str
    patient_id: str
    patient_name: str
    level: RiskLevel
    risk_percent: float
    average_percent: float
    estimated_at: datetime
    explanation: str


class WaitingCount(BaseModel):
    risk: RiskKey
    level: RiskLevel
    count: int


class ReviewList(Page[PendingReview]):
    """The counts cover everything that waits, whatever the filters."""

    counts: list[WaitingCount]


class Review(BaseModel):
    decision: Literal["Approved", "Modified", "Rejected"]
    # The level the doctor finds right, if they change it.
    level: RiskLevel | None = None
    comments: Comment | None = None
    explanation_helpful: bool | None = None

    @model_validator(mode="after")
    def changes_need_a_reason(self):
        if self.decision != "Approved" and not self.comments:
            raise ValueError("comments are required unless approving")
        if (self.decision == "Modified") != (self.level is not None):
            raise ValueError("level is for the decision Modified only")
        return self


class ReviewSaved(BaseModel):
    result_id: str
    review_status: Literal["Approved", "Modified", "Rejected"]


class ReviewedResult(BaseModel):
    """A doctor's past answer to an estimate."""

    reviewed_at: datetime
    patient_id: str
    patient_name: str
    name: str
    result: str
    decision: Literal["Approved", "Modified", "Rejected"]
    doctor_level: RiskLevel | None
    comments: str | None


class PastEstimate(BaseModel):
    name: str
    risk_percent: float
    level: RiskLevel


class PredictionRun(BaseModel):
    """One time that a model scored the patient."""

    estimated_at: datetime
    model: str
    is_current: bool
    estimates: list[PastEstimate]


SuggestionStatus = Literal["Open", "Accepted", "Modified", "Rejected"]


class Suggestion(BaseModel):
    """A step from a published guideline that fits the patient's record."""

    key: str
    risk: RiskKey | None
    kind: str
    action: str
    reason: str
    source: str
    url: str
    status: SuggestionStatus
    doctor_action: str | None = None
    comments: str | None = None
    decided_at: datetime | None = None
    doctor_name: str | None = None


class SuggestionDecision(BaseModel):
    decision: Literal["Accepted", "Modified", "Rejected"]
    # What the doctor will do instead.
    action: Comment | None = None
    comments: Comment | None = None

    @model_validator(mode="after")
    def complete(self):
        if (self.decision == "Modified") != (self.action is not None):
            raise ValueError("action is for the decision Modified only")
        if self.decision == "Rejected" and not self.comments:
            raise ValueError("comments are required when rejecting")
        return self


class NewFollowUp(BaseModel):
    planned_date: date
    followup_type: Literal[
        "Routine", "Chronic Disease", "Medication Review",
        "Diagnostic Review", "Discharge Follow-Up", "Preventive Care",
        "Other",
    ] = "Routine"
    purpose: Comment
    patient_instructions: Comment | None = None
    # The risk estimate that led to this follow-up, if any.
    result_id: UUID | None = None


class FollowUp(BaseModel):
    followup_id: str
    followup_number: str
    planned_date: date | None
    followup_type: str | None
    purpose: str | None
    patient_instructions: str | None
    status: str | None
    risk_level: str | None
    outcome: str | None
    symptoms: str | None
    doctor_id: str | None
    doctor_name: str | None
    created_at: datetime


class UpcomingFollowUp(FollowUp):
    patient_id: str
    patient_name: str


class FollowUpOutcome(BaseModel):
    status: Literal["Completed", "Missed", "Cancelled"]
    outcome: Comment | None = None
    symptoms: Literal["Improved", "Stable", "Worsened", "Resolved",
                      "New Symptoms", "Unknown"] = "Unknown"

    @model_validator(mode="after")
    def outcome_of_a_visit(self):
        if self.status == "Completed" and not self.outcome:
            raise ValueError("outcome is required for a completed follow-up")
        return self


# ------------------------------------------------------------
# What doctors add to a record
# ------------------------------------------------------------

class Created(BaseModel):
    """The ID of the record that was added or changed."""

    id: str


class Disease(BaseModel):
    disease_id: str
    name: str
    code: str | None


class Allergy(BaseModel):
    allergy_id: str
    name: str
    category: str
    severity: str
    reaction: str | None
    first_observed: date | None


class Vaccination(BaseModel):
    vaccination_id: str
    name: str
    dose: int
    date: date
    status: str | None


class DischargeSummary(BaseModel):
    discharge_id: str
    discharge_date: date
    final_diagnosis: str
    treatment: str | None
    instructions: str | None
    condition_at_discharge: str | None
    doctor_name: str | None


class NewDiagnosis(BaseModel):
    disease_id: UUID
    severity: Literal["Low", "Moderate", "High", "Critical"] | None = None
    status: Literal["Confirmed", "Suspected",
                    "Under Evaluation"] = "Confirmed"
    method: Literal["Clinical Examination", "Laboratory", "Radiology",
                    "Combined"] = "Clinical Examination"
    notes: Comment | None = None


class DiagnosisStatus(BaseModel):
    status: Literal["Confirmed", "Suspected", "Ruled Out",
                    "Under Evaluation", "Resolved"]


Short = Annotated[str, StringConstraints(
    strip_whitespace=True, min_length=1, max_length=50)]


class NewMedicine(BaseModel):
    medication_id: UUID
    dosage: Short
    frequency: Short
    duration_days: Annotated[int, Field(ge=1, le=365)]
    route: Literal["Oral", "Injection", "Inhalation", "IV",
                   "Topical"] = "Oral"


class NewPrescription(BaseModel):
    diagnosis_id: UUID
    advice: Comment | None = None
    medications: Annotated[list[NewMedicine],
                           Field(min_length=1, max_length=10)]

    @model_validator(mode="after")
    def each_medicine_once(self):
        if len({m.medication_id for m in self.medications}) != len(
                self.medications):
            raise ValueError("a medicine is listed twice")
        return self


class PrescriptionStatus(BaseModel):
    status: Literal["Completed", "Cancelled", "Discontinued"]


class NewNote(BaseModel):
    note_type: Literal["Consultation", "Progress", "Follow-Up",
                       "General"] = "Consultation"
    text: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=10000)]


class Note(BaseModel):
    note_id: str
    note_type: str
    text: str
    written_at: datetime
    doctor_name: str


# ------------------------------------------------------------
# Appointments and notifications
# ------------------------------------------------------------

ClockTime = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class NewAppointment(BaseModel):
    date: date
    time: ClockTime
    appointment_type: Literal["Consultation", "Follow-up",
                              "Telemedicine"] = "Consultation"
    reason: Comment


class PatientBooking(NewAppointment):
    doctor_id: UUID


class AppointmentChange(BaseModel):
    """Give a date and time to move it, or a status to close it."""

    date: Day | None = None
    time: ClockTime | None = None
    status: Literal["Completed", "Cancelled", "No Show"] | None = None
    notes: Comment | None = None

    @model_validator(mode="after")
    def one_change(self):
        if (self.date is None) != (self.time is None):
            raise ValueError("give both a date and a time")
        if (self.date is None) == (self.status is None):
            raise ValueError("give either a new time or a status")
        return self


class Appointment(BaseModel):
    """reason and notes are left out for those who may not see them."""

    appointment_id: str
    date: date
    time: str
    appointment_type: str
    status: str
    patient_id: str
    doctor_id: str
    patient_name: str
    doctor_name: str
    department_name: str
    reason: str | None
    notes: str | None


class Notification(BaseModel):
    notification_id: str
    title: str
    message: str
    kind: str
    is_read: bool
    sent_at: datetime
    path: str | None


class ReadNotifications(BaseModel):
    """All of the user's notifications if no ID is given."""

    notification_id: UUID | None = None


class NotificationCount(BaseModel):
    kind: str
    sent_to: str
    sent: int
    seen: int
    latest: datetime


# ------------------------------------------------------------
# The patient portal
# ------------------------------------------------------------

class Insurance(BaseModel):
    provider: str
    policy_number: str
    policy_type: str | None
    starts: date
    ends: date
    status: str | None


class Profile(BaseModel):
    """A patient's own contact details, which only they can read."""

    phone: str | None
    email: str | None
    address: str | None
    emergency_name: str | None
    emergency_number: str | None
    emergency_relationship: str | None
    # Empty if it cannot be read yet.
    insurance: list[Insurance] | None


class TreatingDoctor(BaseModel):
    doctor_id: str
    name: str
    specialization: str
    department_name: str


class Insight(BaseModel):
    """An estimate that a doctor has agreed with or corrected."""

    risk: RiskKey
    name: str
    level: RiskLevel
    # Left out if the doctor corrected the level.
    risk_percent: float | None
    average_percent: float
    changed_by_doctor: bool
    estimated_at: datetime
    similar: SimilarPeople | None = None


class NextStep(BaseModel):
    action: str
    source: str
    url: str
    decided_at: datetime
    doctor_name: str


class Insights(BaseModel):
    note: str = (
        "These are estimates from a statistical model that your doctor has "
        "looked at. They are not a diagnosis. Do not change your treatment "
        "because of them; ask your doctor. In an emergency, call your local "
        "emergency number.")
    insights: list[Insight]
    steps: list[NextStep]


class RefillRequest(BaseModel):
    prescription_id: UUID


# ------------------------------------------------------------
# Totals and model results
# ------------------------------------------------------------

class AgeGroup(BaseModel):
    ages: str
    patients: int


class RiskTotal(BaseModel):
    risk: RiskKey
    name: str
    level: RiskLevel
    waiting: int
    reviewed: int


class Totals(BaseModel):
    counted_at: datetime
    patients: int
    ages: list[AgeGroup]
    results: list[RiskTotal]


class LevelRate(BaseModel):
    level: RiskLevel
    actual_percent: float


class AdmissionCount(BaseModel):
    year: int
    department: str
    admission_type: str
    admissions: int
    days: int


class NameCount(BaseModel):
    name: str
    count: int


class HospitalTotals(BaseModel):
    counted_at: datetime
    latest_admission: date | None
    admissions: list[AdmissionCount]
    genders: list[NameCount]
    diagnoses: list[NameCount]


class MonthCount(BaseModel):
    """month is the first day of the month."""

    month: date
    admissions: int
    discharges: int


class StayCount(BaseModel):
    days: int
    admissions: int


class Stays(BaseModel):
    counted_at: datetime
    latest_admission: date | None
    months: list[MonthCount]
    stays: list[StayCount]


class LabCount(BaseModel):
    """below and above are results outside their own normal range."""

    test: str
    year: int
    results: int
    below: int
    above: int


class LabTotals(BaseModel):
    counted_at: datetime
    counts: list[LabCount]


class ModelRun(BaseModel):
    estimates: Literal["diseases", "readmission"]
    version: str
    patients: int
    latest: datetime


class DoctorAnswers(BaseModel):
    risk: RiskKey
    name: str
    agreed: int
    changed: int
    disagreed: int


class PredictionActivity(BaseModel):
    counted_at: datetime
    runs: list[ModelRun]
    answers: list[DoctorAnswers]


class DayCount(BaseModel):
    day: date
    admissions: int


class Beds(BaseModel):
    total: int
    occupied: int


class Overview(BaseModel):
    """beds and appointments_today are empty without access to them."""

    patients: int
    doctors: int
    doctors_available: int
    beds: Beds | None
    appointments_today: int | None
    admissions_until: date | None
    days: list[DayCount]
    previous: int
    types: list[NameCount]
    departments: list[NameCount]


class Alert(BaseModel):
    title: str
    count: int
    priority: RiskLevel
    path: str


class LabTest(BaseModel):
    lab_test_id: str
    name: str
    category: str | None
    sample_type: str | None
    unit: str | None
    reference_range: str | None
    status: str | None
    results: int


class Medication(BaseModel):
    medication_id: str
    name: str
    generic_name: str | None
    drug_class: str | None
    used_for: str | None
    dosage_form: str | None
    strength: str | None
    status: str | None


class PharmacySummary(BaseModel):
    medicines: int
    prescribed: int
    top: list[NameCount]
    classes: list[NameCount]


class RiskBand(BaseModel):
    """A tenth of the test records, from lowest to highest estimate."""

    estimated_percent: float
    actual_percent: float


class GroupResult(BaseModel):
    group: str
    records: int
    auc: float
    recall_percent: float


class Confusion(BaseModel):
    """Test records by what the model said and what was true."""

    true_positive: int
    false_positive: int
    true_negative: int
    false_negative: int


class ModelReport(BaseModel):
    """Results on real people who were not used for training."""

    risk: RiskKey
    name: str
    data: str
    test_records: int
    auc: float
    auc_low: float
    auc_high: float
    recall_percent: float
    precision_percent: float
    specificity_percent: float
    accuracy_percent: float
    accuracy_if_always_no_percent: float
    f1: float
    confusion: Confusion
    version: str
    trained_on: date
    levels: list[LevelRate]
    bands: list[RiskBand]
    groups: list[GroupResult]


class MethodResult(BaseModel):
    method: Literal[
        "logistic_regression", "gradient_boosting", "neural_network"]
    auc: float
    accuracy_percent: float
    precision_percent: float
    recall_percent: float
    f1: float


class MethodComparison(BaseModel):
    """Three methods, trained and tested on the same real people."""

    risk: RiskKey
    name: str
    network_layers: list[int]
    methods: list[MethodResult]


class SurveyGroup(BaseModel):
    group: str
    people: int
    cases: dict[str, int]


class Survey(BaseModel):
    name: str
    took_part: int
    used: int
    missing: dict[str, int]
    cases: dict[str, int]
    by_age: list[SurveyGroup]
    by_sex: list[SurveyGroup]
    by_smoking: list[SurveyGroup]
    by_bmi: list[SurveyGroup]
    number_of_diseases: list[int]
    together: dict[str, dict[str, int]]


class StayGroup(BaseModel):
    group: str
    stays: int
    readmitted: int


class HospitalStays(BaseModel):
    name: str
    stays: int
    readmitted: int
    by_prior_stays: list[StayGroup]
    by_age: list[StayGroup]
    by_days: list[StayGroup]


class Exploration(BaseModel):
    """Counts of the real public data the models learned from."""

    names: dict[str, str]
    survey: Survey
    hospital: HospitalStays


# ------------------------------------------------------------
# Administration
# ------------------------------------------------------------

class Role(BaseModel):
    role: str
    description: str | None
    can_view_patients: bool
    can_view_risks: bool
    can_review_risks: bool
    can_manage_users: bool
    can_view_finances: bool
    users: int


class DoctorChange(BaseModel):
    department_id: UUID | None = None
    availability_status: Literal[
        "Available", "Busy", "On Leave", "Emergency Duty"] | None = None
    status: Literal["Active", "Inactive", "On Leave"] | None = None


class TableSize(BaseModel):
    """records is MySQL's own estimate."""

    name: str
    records: int
    megabytes: float


class ModelFile(BaseModel):
    name: str
    version: str
    trained_on: date
    data: str
    training_records: int
    file_present: bool


class LoginRules(BaseModel):
    """Set in .env, so that a stolen login cannot weaken them."""

    model_config = ConfigDict(from_attributes=True)

    token_minutes: int
    login_max_failures: int
    login_lock_minutes: int


class SystemStatus(BaseModel):
    database_version: str
    database_answer_ms: float
    tables: list[TableSize]
    models: list[ModelFile]
    settings: LoginRules


# ------------------------------------------------------------
# Login and users
# ------------------------------------------------------------

NewPassword = Annotated[SecretStr, Field(min_length=8, max_length=128)]
Username = Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{3,50}$")]
FullName = Annotated[str, StringConstraints(
    strip_whitespace=True, min_length=1, max_length=150)]
RoleName = Literal["Admin", "Doctor", "Nurse", "Data Analyst", "Patient"]


class Token(BaseModel):
    access_token: str | None
    token_type: str
    expires_in_minutes: int


class Me(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    username: str
    full_name: str
    role: str
    doctor_id: str | None
    patient_id: str | None
    can_view_patients: bool
    can_manage_users: bool
    can_view_risks: bool
    can_review_risks: bool


class PasswordChange(BaseModel):
    current_password: Annotated[SecretStr, Field(max_length=128)]
    new_password: NewPassword


class PasswordReset(BaseModel):
    password: NewPassword


class UserStatus(BaseModel):
    account_status: Literal["Active", "Inactive"]


class NewUser(BaseModel):
    username: Username
    full_name: FullName
    role: RoleName
    password: NewPassword
    email: Annotated[
        str | None, Field(max_length=150, pattern=r"^[^@\s]+@[^@\s]+$")
    ] = None
    doctor_id: UUID | None = None
    patient_id: UUID | None = None

    @model_validator(mode="after")
    def link_matches_role(self):
        if (self.role == "Patient") != (self.patient_id is not None):
            raise ValueError(
                "patient_id is required for patients and not allowed for "
                "other roles")
        if (self.role == "Doctor") != (self.doctor_id is not None):
            raise ValueError(
                "doctor_id is required for doctors and not allowed for "
                "other roles")
        return self


class UserNames(BaseModel):
    """Names to change; leave out what should stay the same."""

    username: Username | None = None
    full_name: FullName | None = None

    @model_validator(mode="after")
    def something_to_change(self):
        if not (self.username or self.full_name):
            raise ValueError("give a username or a full_name")
        return self


class User(BaseModel):
    user_id: str
    username: str
    full_name: str
    email: str | None
    role: str | None
    doctor_id: str | None
    patient_id: str | None
    account_status: str | None
    last_login: datetime | None
    is_locked: bool


class RoleCount(BaseModel):
    role: str
    users: int


class UserSummary(BaseModel):
    """Accounts now, and what happened in the last 24 hours."""

    roles: list[RoleCount]
    active: int
    waiting_for_first_login: int
    locked: int
    logins: int
    failed_logins: int
    refused_requests: int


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
