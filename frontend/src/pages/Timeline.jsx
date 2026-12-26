import { useState } from "react";

import { Empty, Loaded, useApi } from "../components.jsx";
import { day, number } from "../format.js";
import Icon from "../icons.jsx";

/** Kind: [title, icon, API path, function that turns a record into an entry] */
const KINDS = {
  diagnosis: ["Diagnoses", "diagnosis", "diagnoses", (r) => ({
    id: r.diagnosis_id, date: r.diagnosis_date, title: r.disease_name,
    detail: [r.severity, r.diagnosis_status, r.doctor_name],
  })],
  admission: ["Admissions", "admission", "admissions", (r) => ({
    id: r.admission_id, date: r.admission_date,
    title: `${r.admission_type} admission`,
    detail: [r.department_name, r.length_of_stay !== null
      && `${r.length_of_stay} days`, r.current_status, r.doctor_name],
  })],
  prescription: ["Prescriptions", "prescription", "prescriptions", (r) => ({
    id: r.prescription_id, date: r.prescription_date,
    title: r.medications.map((m) => m.medication_name).join(", ") || "Prescription",
    detail: [r.disease_name && `For ${r.disease_name}`, r.doctor_name],
  })],
  followup: ["Follow-ups", "calendar", "follow-ups", (r) => ({
    id: r.followup_id, date: r.planned_date, title: r.purpose,
    detail: ["Planned follow-up", r.doctor_name],
  })],
};

function Entries({ lists }) {
  const [hidden, setHidden] = useState([]);
  const cut = lists.some(({ data }) => data.total > data.items.length);
  const entries = lists.filter(({ kind }) => !hidden.includes(kind))
    .flatMap(({ kind, data }) => data.items.map((r) => ({ kind, ...KINDS[kind][3](r) })))
    .filter((e) => e.date)
    .sort((a, b) => b.date.slice(0, 10).localeCompare(a.date.slice(0, 10)));
  const years = Map.groupBy(entries, (e) => e.date.slice(0, 4));
  return (
    <>
      <div className="choices">{lists.map(({ kind, data }) => (
        <label key={kind}>
          <input type="checkbox" checked={!hidden.includes(kind)}
            onChange={() => setHidden(hidden.includes(kind)
              ? hidden.filter((k) => k !== kind) : [...hidden, kind])} />
          <span>{KINDS[kind][0]} ({number(data.total)})</span>
        </label>
      ))}</div>
      {cut && <p className="muted">Shows the latest 100 records of each kind.</p>}
      {!entries.length && <Empty>Nothing to show.</Empty>}
      {[...years].map(([year, found]) => (
        <section key={year} className="year">
          <h2>{year}</h2>
          <ol className="timeline">{found.map((e) => (
            <li key={e.id}>
              <i className={`chip ${e.kind}`}><Icon name={KINDS[e.kind][1]} /></i>
              <time dateTime={e.date}>{day(e.date)}</time>
              <strong>{e.title}</strong>
              <span>{e.detail.filter(Boolean).join(", ")}</span>
            </li>
          ))}</ol>
        </section>
      ))}
    </>
  );
}

/** Everything that happened to a patient, newest first. */
export default function Timeline({ patientId }) {
  const useKind = (kind) => useApi(
    `/patients/${patientId}/${KINDS[kind][2]}`, { page_size: 100 });
  // Always the same four calls, in the same order.
  const lists = [
    ["diagnosis", useKind("diagnosis")], ["admission", useKind("admission")],
    ["prescription", useKind("prescription")], ["followup", useKind("followup")],
  ];
  const waiting = lists.find(([, from]) => from.error || !from.data);
  if (waiting) return <Loaded from={waiting[1]}>{() => null}</Loaded>;
  return <Entries lists={lists.map(([kind, from]) => ({ kind, data: from.data }))} />;
}
