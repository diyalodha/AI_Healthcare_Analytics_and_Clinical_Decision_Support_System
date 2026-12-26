import { useState } from "react";
import { useParams, useSearchParams } from "react-router";

import {
  Avatar, DateRange, Loaded, Pager, Table, useApi,
} from "../components.jsx";
import { age, day, dayAndTime, outsideRange } from "../format.js";
import Icon from "../icons.jsx";
import Trends from "../Trends.jsx";
import FollowUps from "./FollowUps.jsx";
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
};

function Records({ patientId, tab }) {
  const [page, setPage] = useState(1);
  const [days, setDays] = useState({ from: "", to: "" });
  const [, key, columns] = RECORDS[tab];
  const records = useApi(`/patients/${patientId}/${tab}`, { ...days, page });
  return (
    <>
      <div className="filters">
        <DateRange value={days} onChange={(chosen) => {
          setDays(chosen);
          setPage(1);
        }} />
      </div>
      {["vital-signs", "lab-results"].includes(tab)
        && <Trends patientId={patientId} tab={tab} days={days} />}
      <Loaded from={records}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(r) => r[key]} columns={columns}
            empty={days.from || days.to ? "No records on these days."
              : "No records."} />
          <Pager data={data} onPage={setPage} />
        </>
      )}</Loaded>
    </>
  );
}

export default function Patient({ me }) {
  const { id } = useParams();
  const [query, setQuery] = useSearchParams();
  const patient = useApi(`/patients/${id}`);
  const tabs = {
    ...(me.can_view_risks && { risks: "Risk estimates", "what-if": "What-if lab" }),
    timeline: "Timeline",
    ...Object.fromEntries(
      Object.entries(RECORDS).map(([key, [title]]) => [key, title])),
    "follow-ups": "Follow-ups",
  };
  const wanted = query.get("tab");
  const tab = wanted in tabs ? wanted : Object.keys(tabs)[0];

  return (
    <Loaded from={patient}>{(p) => (
      <>
        <div className="patient-head">
          <Avatar name={`${p.first_name} ${p.last_name}`} />
          <h1>{[p.first_name, p.middle_name, p.last_name].filter(Boolean).join(" ")}</h1>
          {tab === "risks" && (
            <button type="button" className="quiet" onClick={() => window.print()}>
              <Icon name="print" />Print summary
            </button>
          )}
        </div>
        <dl className="facts card">
          <div><dt>Age</dt><dd>{age(p.date_of_birth)} (born {day(p.date_of_birth)})</dd></div>
          <div><dt>Gender</dt><dd>{p.gender}</dd></div>
          <div><dt>Blood group</dt><dd>{p.blood_group ?? "–"}</dd></div>
          <div><dt>BMI</dt><dd>{p.bmi ?? "–"}</dd></div>
          <div><dt>Smoking</dt><dd>{p.smoking_status ?? "–"}</dd></div>
          <div><dt>Allergies</dt><dd>{p.known_allergies || "None recorded"}</dd></div>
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
        {tab === "risks" && <Risks patientId={id} me={me} />}
        {tab === "what-if" && <WhatIf patientId={id} />}
        {tab === "timeline" && <Timeline patientId={id} />}
        {tab === "follow-ups" && <FollowUps patientId={id} me={me} />}
        {tab in RECORDS && <Records key={tab} patientId={id} tab={tab} />}
      </>
    )}</Loaded>
  );
}
