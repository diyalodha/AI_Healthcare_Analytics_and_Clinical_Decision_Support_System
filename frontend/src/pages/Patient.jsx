import { useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router";

import { post } from "../api.js";
import {
  Avatar, DateRange, Download, ErrorBox, Loaded, Pager, Table, useAction,
  useApi,
} from "../components.jsx";
import { toast } from "../feedback.jsx";
import { age, day, dayAndTime, outsideRange } from "../format.js";
import Icon from "../icons.jsx";
import Trends from "../Trends.jsx";
import { BookingForm } from "./Appointments.jsx";
import {
  DiagnosisForm, Notes, PrescriptionForm, StatusChange,
} from "./doctor/RecordForms.jsx";
import FollowUps from "./FollowUps.jsx";
import Overview from "./Overview.jsx";
import Risks from "./Risks.jsx";
import Timeline from "./Timeline.jsx";
import WhatIf from "./WhatIf.jsx";

const range = (r) => (r.reference_min_value === null ? null
  : `${r.reference_min_value} – ${r.reference_max_value}`);

/** API path: [title, key, columns] */
const RECORDS = {
  diagnoses: ["Diagnoses", "diagnosis_id", [
    ["Date", (r) => day(r.diagnosis_date)],
    ["Disease", (r) => r.disease_name],
    ["ICD-10", (r) => r.icd10_code],
    ["Severity", (r) => r.severity],
    ["Status", (r) => r.diagnosis_status],
    ["Doctor", (r) => r.doctor_name],
  ]],
  admissions: ["Admissions", "admission_id", [
    ["Admitted", (r) => day(r.admission_date)],
    ["Discharged", (r) => day(r.actual_discharge_date) || null],
    ["Days", (r) => r.length_of_stay, "number"],
    ["Type", (r) => r.admission_type],
    ["Department", (r) => r.department_name],
    ["Status", (r) => r.current_status],
    ["Doctor", (r) => r.doctor_name],
  ]],
  prescriptions: ["Prescriptions", "prescription_id", [
    ["Date", (r) => day(r.prescription_date)],
    ["For", (r) => r.disease_name],
    ["Medicines", (r) => (
      <ul className="plain">{r.medications.map((m) => (
        <li key={m.medication_id}>
          {m.medication_name}, {m.dosage}, {m.frequency}, {m.duration_days} days
        </li>
      ))}</ul>
    )],
    ["Status", (r) => r.prescription_status],
    ["Doctor", (r) => r.doctor_name],
  ]],
  "lab-results": ["Lab results", "lab_result_id", [
    ["Date", (r) => day(r.test_date)],
    ["Test", (r) => r.test_name],
    ["Result", (r) => `${r.numeric_result_value ?? r.result_value ?? "–"} ${r.unit ?? ""}`, "number"],
    ["Normal range", range, "number"],
    ["Note", (r) => outsideRange(r) && `${outsideRange(r)} the range`],
  ]],
  "vital-signs": ["Vital signs", "vital_record_id", [
    ["Recorded", (r) => dayAndTime(r.recorded_datetime)],
    ["Blood pressure", (r) => `${r.blood_pressure_systolic ?? "–"}/${r.blood_pressure_diastolic ?? "–"}`, "number"],
    ["Heart rate", (r) => r.heart_rate_bpm, "number"],
    ["Oxygen %", (r) => r.oxygen_saturation, "number"],
    ["Temp. °C", (r) => r.temperature_c, "number"],
    ["Breaths/min", (r) => r.respiratory_rate, "number"],
    ["Glucose", (r) => r.blood_glucose, "number"],
  ]],
  "discharge-summaries": ["Discharge summaries", "discharge_id", [
    ["Discharged", (r) => day(r.discharge_date)],
    ["Final diagnosis", (r) => r.final_diagnosis],
    ["Treatment", (r) => r.treatment],
    ["Instructions", (r) => r.instructions],
    ["Condition", (r) => r.condition_at_discharge],
    ["Doctor", (r) => r.doctor_name],
  ]],
  vaccinations: ["Vaccinations", "vaccination_id", [
    ["Date", (r) => day(r.date)],
    ["Vaccine", (r) => r.name],
    ["Dose", (r) => r.dose, "number"],
    ["Status", (r) => r.status],
  ]],
};

const DIAGNOSIS = ["Confirmed", "Suspected", "Under Evaluation", "Ruled Out",
  "Resolved"];

function Refill({ prescription: r }) {
  const [asked, setAsked] = useState(false);
  const { run, busy, error } = useAction(async () => {
    await post("/me/refills", { prescription_id: r.prescription_id });
    toast(`${r.doctor_name} was asked for more.`);
    setAsked(true);
  });
  if (!["Active", "Completed"].includes(r.prescription_status)) return null;
  return (
    <>
      <button type="button" className="quiet" disabled={busy || asked}
        aria-label={`Ask for more, prescription of ${day(r.prescription_date)} for ${r.disease_name}`}
        onClick={run}>{asked ? "Asked" : "Ask for more"}</button>
      <ErrorBox error={error} />
    </>
  );
}

/** The last column of a table: what this user may change. */
function actionFor(tab, me, reload) {
  if (tab === "prescriptions" && me.patient_id) {
    return [["Refill", (r) => <Refill prescription={r} />]];
  }
  if (!me.can_review_risks) return [];
  const change = (path, what, options, current) => (
    <StatusChange path={path} what={what} options={options} current={current}
      onSaved={reload} />
  );
  return {
    diagnoses: [["Change", (r) => change(`/diagnoses/${r.diagnosis_id}`,
      `${r.disease_name}, ${day(r.diagnosis_date)}`, DIAGNOSIS, r.diagnosis_status)]],
    prescriptions: [["Change", (r) => r.prescription_status === "Active" && change(
      `/prescriptions/${r.prescription_id}`,
      `Prescription of ${day(r.prescription_date)} for ${r.disease_name}`,
      ["Completed", "Discontinued", "Cancelled"])]],
  }[tab] ?? [];
}

const FORMS = {
  diagnoses: ["Add a diagnosis", DiagnosisForm],
  prescriptions: ["Add a prescription", PrescriptionForm],
};

function Records({ patientId, tab, me }) {
  const [adding, setAdding] = useState(false);
  const [page, setPage] = useState(1);
  const [days, setDays] = useState({ from: "", to: "" });
  const [, key, columns] = RECORDS[tab];
  const records = useApi(`/patients/${patientId}/${tab}`, { ...days, page });
  const [addTitle, AddForm] = (me.can_review_risks && FORMS[tab]) || [];
  return (
    <>
      {adding && (
        <AddForm patientId={patientId} onCancel={() => setAdding(false)}
          onSaved={() => {
            setAdding(false);
            records.reload();
          }} />
      )}
      <div className="filters">
        {AddForm && !adding && (
          <button type="button" onClick={() => setAdding(true)}>{addTitle}</button>
        )}
        <DateRange value={days} onChange={(chosen) => {
          setDays(chosen);
          setPage(1);
        }} />
        <Download path={`/patients/${patientId}/${tab}`} params={days} name={tab} />
      </div>
      {["vital-signs", "lab-results"].includes(tab)
        && <Trends patientId={patientId} tab={tab} days={days} />}
      <Loaded from={records}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(r) => r[key]}
            columns={[...columns, ...actionFor(tab, me, records.reload)]}
            empty={days.from || days.to ? "No records on these days."
              : "No records."} />
          <Pager data={data} onPage={setPage} />
        </>
      )}</Loaded>
    </>
  );
}

export default function Patient({ me }) {
  // A patient's own record has no ID in its address.
  const { id = me.patient_id } = useParams();
  const { pathname } = useLocation();
  const [booking, setBooking] = useState(false);
  const [query, setQuery] = useSearchParams();
  const patient = useApi(`/patients/${id}`);
  const tabs = {
    overview: "Overview",
    ...(me.can_view_risks && { risks: "Risk estimates", "what-if": "What-if lab" }),
    timeline: "Timeline",
    ...Object.fromEntries(
      Object.entries(RECORDS).map(([key, [title]]) => [key, title])),
    "follow-ups": "Follow-ups",
    ...(me.can_view_patients && { notes: "Notes" }),
  };
  const wanted = query.get("tab");
  const tab = wanted in tabs ? wanted : Object.keys(tabs)[0];

  return (
    <Loaded from={patient}>{(p) => (
      <>
        <div className="patient-head">
          <Avatar name={`${p.first_name} ${p.last_name}`} />
          <h1>{[p.first_name, p.middle_name, p.last_name].filter(Boolean).join(" ")}</h1>
          <div className="buttons">
            {me.can_review_risks && !booking && (
              <button type="button" className="quiet" onClick={() => setBooking(true)}>
                <Icon name="calendar" />Book a visit
              </button>
            )}
            {tab === "risks" && (
              <button type="button" className="quiet" onClick={() => window.print()}>
                <Icon name="print" />Print summary
              </button>
            )}
            <Link to={me.patient_id ? "/report" : `/patients/${id}/report`}>Health report</Link>
          </div>
        </div>
        {booking && (
          <BookingForm path={`/patients/${id}/appointments`} doctorId={me.doctor_id}
            onCancel={() => setBooking(false)} onSaved={() => setBooking(false)} />
        )}
        <dl className="facts card">
          <div><dt>Age</dt><dd>{age(p.date_of_birth)} (born {day(p.date_of_birth)})</dd></div>
          <div><dt>Gender</dt><dd>{p.gender}</dd></div>
          <div><dt>Blood group</dt><dd>{p.blood_group ?? "–"}</dd></div>
          <div><dt>BMI</dt><dd>{p.bmi ?? "–"}</dd></div>
          <div><dt>Smoking</dt><dd>{p.smoking_status ?? "–"}</dd></div>
          <div><dt>Last visit</dt><dd>{day(p.last_visit_date) || "–"}</dd></div>
        </dl>
        <nav className="tabs" aria-label="Patient record">
          {Object.entries(tabs).map(([key, title]) => (
            <button key={key} aria-current={key === tab ? "page" : undefined}
              onClick={() => setQuery({ tab: key }, { replace: true })}>
              {title}
            </button>
          ))}
        </nav>
        {tab === "overview" && (
          <Overview patientId={id} adult={age(p.date_of_birth) >= 18} to={pathname} me={me} />
        )}
        {tab === "notes" && <Notes patientId={id} me={me} />}
        {tab === "risks" && <Risks patientId={id} me={me} />}
        {tab === "what-if" && <WhatIf patientId={id} />}
        {tab === "timeline" && <Timeline patientId={id} />}
        {tab === "follow-ups" && <FollowUps patientId={id} me={me} />}
        {tab in RECORDS && <Records key={tab} patientId={id} tab={tab} me={me} />}
      </>
    )}</Loaded>
  );
}
