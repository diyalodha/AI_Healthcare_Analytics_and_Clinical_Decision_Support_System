import { useParams } from "react-router";

import { Level, Loaded, Table } from "../components.jsx";
import {
  age, currentMedicines, day, dayAndTime, latestTests, outsideRange, percent,
  sentence,
} from "../format.js";
import Icon from "../icons.jsx";
import { Summary, useRecord } from "./Summary.jsx";

const range = (r) => (typeof r.reference_min_value === "number"
  ? `${r.reference_min_value} – ${r.reference_max_value}` : null);

/** A record on one or two pages of paper. */
export default function Report({ me }) {
  const { id = me.patient_id } = useParams();
  const { waiting, record } = useRecord(id, me);
  if (waiting) return <Loaded from={waiting}>{() => null}</Loaded>;
  const { patient: p, allergies, diagnoses, prescriptions, vitals, results,
    followUps, estimates } = record;
  const [v] = vitals;
  return (
    <article className="report">
      <div className="patient-head">
        <h1>Health report: {p.first_name} {p.last_name}</h1>
        <button type="button" onClick={() => window.print()}>
          <Icon name="print" />Print or save as PDF
        </button>
      </div>
      <p className="muted">
        Made on {dayAndTime(new Date().toISOString())} for {me.full_name}.
        Synthetic patient of an academic project; not for clinical use.
      </p>
      <dl className="facts card">
        <div><dt>Born</dt><dd>{day(p.date_of_birth)} ({age(p.date_of_birth)} years)</dd></div>
        <div><dt>Gender</dt><dd>{p.gender}</dd></div>
        <div><dt>Blood group</dt><dd>{p.blood_group ?? "–"}</dd></div>
        <div><dt>BMI</dt><dd>{p.bmi ?? "–"}</dd></div>
        <div><dt>Smoking</dt><dd>{p.smoking_status ?? "–"}</dd></div>
        <div><dt>Allergies</dt><dd>{allergies.map((a) => `${a.name} (${a.severity})`).join(", ") || "None recorded"}</dd></div>
      </dl>
      <Summary record={record} />
      {v && (
        <>
          <h2>Vital signs on {day(v.recorded_datetime)}</h2>
          <dl className="facts card">
            <div><dt>Blood pressure</dt><dd>{v.blood_pressure_systolic ?? "–"}/{v.blood_pressure_diastolic ?? "–"} mmHg</dd></div>
            <div><dt>Heart rate</dt><dd>{v.heart_rate_bpm ?? "–"} beats/min</dd></div>
            <div><dt>Oxygen</dt><dd>{v.oxygen_saturation ?? "–"} %</dd></div>
            <div><dt>Temperature</dt><dd>{v.temperature_c ?? "–"} °C</dd></div>
          </dl>
        </>
      )}
      <h2>Diagnoses</h2>
      <Table rows={diagnoses} rowKey={(d) => d.diagnosis_id}
        empty="No diagnoses are recorded." columns={[
          ["Date", (d) => day(d.diagnosis_date)],
          ["Disease", (d) => d.disease_name],
          ["Status", (d) => d.diagnosis_status],
          ["Doctor", (d) => d.doctor_name],
        ]} />
      <h2>Current medicines</h2>
      <Table rows={currentMedicines(prescriptions)} rowKey={(m) => m.key}
        empty="No prescribed medicine is planned for today." columns={[
          ["Medicine", (m) => m.medication_name],
          ["Dose", (m) => `${m.dosage}, ${m.frequency}`],
          ["Until", (m) => day(m.last_day)],
        ]} />
      <h2>Latest result of each lab test</h2>
      <Table rows={latestTests(results)} rowKey={(r) => r.test_name}
        empty="No lab results are recorded." columns={[
          ["Test", (r) => r.test_name],
          ["Date", (r) => day(r.test_date)],
          ["Result", (r) => `${r.numeric_result_value} ${r.unit ?? ""}`, "number"],
          ["Normal range", range],
          ["Note", (r) => outsideRange(r) && `${outsideRange(r)} the range`],
        ]} />
      <h2>Planned follow-ups</h2>
      <Table rows={followUps.filter((f) => f.status === "Scheduled")}
        rowKey={(f) => f.followup_id} empty="No follow-ups are planned." columns={[
          ["Date", (f) => day(f.planned_date)],
          ["Purpose", (f) => f.purpose],
          ["Doctor", (f) => f.doctor_name],
        ]} />
      <h2>Risk estimates reviewed by a doctor</h2>
      <Table rows={estimates} rowKey={(e) => e.risk}
        empty="No estimate has been reviewed by a doctor." columns={[
          ["Risk of", (e) => sentence(e.name)],
          ["Level", (e) => <Level level={e.level} />],
          ["Estimate", (e) => (e.risk_percent === null
            ? "Level set by the doctor" : percent(e.risk_percent))],
        ]} />
      <p className="muted">
        Estimates come from a statistical model and are not a diagnosis.
      </p>
    </article>
  );
}
