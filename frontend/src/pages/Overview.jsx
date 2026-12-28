import { Link } from "react-router";

import { Empty, Loaded, RangeNote, useApi } from "../components.jsx";
import {
  currentMedicines, day, latestTests, outsideRange, series, VITALS, vitalNote,
} from "../format.js";
import Icon from "../icons.jsx";
import PatientSummary from "./Summary.jsx";

const CARDS = [
  ["Blood pressure", "mmHg", ["blood_pressure_systolic", "blood_pressure_diastolic"], "analytics", "blue"],
  ["Heart rate", "beats/min", ["heart_rate_bpm"], "heart", "rose"],
  ["Oxygen", "%", ["oxygen_saturation"], "oxygen", "teal"],
  ["Temperature", "°C", ["temperature_c"], "warm", "amber"],
  ["Breathing", "breaths/min", ["respiratory_rate"], "wind", "violet"],
  ["Blood sugar", "", ["blood_glucose"], "lab", "rose"],
];

/** The course of a value without axes, only to see its direction. */
function Spark({ points }) {
  if (points.length < 2) return null;
  const values = points.flatMap((p) => p.values);
  const [low, high] = [Math.min(...values), Math.max(...values)];
  const y = (value) => 26 - 22 * (value - low) / (high - low || 1);
  return (
    <svg className="spark" viewBox="0 0 100 30" preserveAspectRatio="none"
      aria-hidden="true">
      {points[0].values.map((_, line) => (
        <polyline key={line} points={points.map((p, i) =>
          `${100 * i / (points.length - 1)},${y(p.values[line])}`).join(" ")} />
      ))}
    </svg>
  );
}

/** The latest value of each vital sign. adult: the ranges apply. */
export function VitalCards({ patientId, adult }) {
  const records = useApi(`/patients/${patientId}/vital-signs`, { page_size: 30 });
  return (
    <section>
      <h2>Vital signs</h2>
      <Loaded from={records}>{({ items }) => {
        const shown = CARDS.map(([name, unit, keys, icon, tone]) => {
          const latest = items.find((r) =>
            keys.every((key) => typeof r[key] === "number"));
          return latest && { name, unit, keys, icon, tone, latest,
            points: series(items, "recorded_datetime", keys) };
        }).filter(Boolean);
        if (!shown.length) return <Empty>No vital signs are recorded.</Empty>;
        return (
          <>
            <ul className="vitals">{shown.map((v) => (
              <li key={v.name} className={`tile ${v.tone}`}>
                <span>{v.name}</span>
                <i className={`chip ${v.tone}`}><Icon name={v.icon} /></i>
                <strong>{v.keys.map((key) => v.latest[key]).join("/")} <small>{v.unit}</small></strong>
                <div>
                  {adult && <RangeNote note={vitalNote(v.latest, v.keys)} />}
                  <small>{day(v.latest.recorded_datetime)}</small>
                </div>
                <Spark points={v.points} />
              </li>
            ))}</ul>
            <small>
              {adult ? (
                <>
                  Normal ranges are for adults at rest, from <a
                    href={VITALS.source} target="_blank" rel="noreferrer">MedlinePlus</a> and,
                  for oxygen, its <a href={VITALS.oxygenSource}
                    target="_blank" rel="noreferrer">pulse oximetry page</a>.
                  Blood sugar has no range here, because it is not recorded
                  whether the patient had eaten. "Check reading" means that the
                  lower blood pressure is not below the upper one, which is an
                  error in the record.
                </>
              ) : "Normal ranges are not shown, because they differ for children."}
              {" "}The lines show the last {items.length} measurements.
            </small>
          </>
        );
      }}</Loaded>
    </section>
  );
}

/** One result on a line with its normal range marked. */
function RangeBar({ result: r }) {
  const [low, high, value] = [r.reference_min_value, r.reference_max_value,
    r.numeric_result_value];
  const known = typeof low === "number" && typeof high === "number" && high > low;
  const from = known && Math.min(low - (high - low) / 2, value);
  const to = known && Math.max(high + (high - low) / 2, value);
  const at = (point) => 100 * (point - from) / (to - from);
  return (
    <li>
      <span>{r.test_name}<small>{day(r.test_date)}</small></span>
      <strong>{value} <small>{r.unit}</small></strong>
      {known ? (
        <div className="range-bar" role="img"
          aria-label={`Normal from ${low} to ${high}`} title={`Normal from ${low} to ${high}`}>
          <i className="normal" style={{ left: `${at(low)}%`, width: `${at(high) - at(low)}%` }} />
          <b style={{ left: `${at(value)}%` }} />
        </div>
      ) : <small>No range</small>}
      <RangeNote note={known ? outsideRange(r) || "Normal" : ""} />
    </li>
  );
}

const MOST_TESTS = 10;

function LatestTests({ patientId, to }) {
  const results = useApi(`/patients/${patientId}/lab-results`, { page_size: 100 });
  return (
    <section className="card">
      <h2>Latest lab results</h2>
      <Loaded from={results}>{({ items }) => {
        const tests = latestTests(items);
        if (!tests.length) return <Empty>No lab results are recorded.</Empty>;
        return (
          <>
            <ul className="range-bars">{tests.slice(0, MOST_TESTS).map((r) => (
              <RangeBar key={r.test_name} result={r} />
            ))}</ul>
            <small>
              <i className="swatch normal" /> Normal range printed on the
              result. The line marks the patient's value.
              {tests.length > MOST_TESTS
                && ` ${tests.length - MOST_TESTS} more tests are in the full list.`}
            </small>
            <p><Link to={`${to}?tab=lab-results`}>All lab results</Link></p>
          </>
        );
      }}</Loaded>
    </section>
  );
}

export function Medicines({ patientId, to }) {
  const prescriptions = useApi(`/patients/${patientId}/prescriptions`,
    { page_size: 100 });
  return (
    <section className="card">
      <h2>Current medicines</h2>
      <Loaded from={prescriptions}>{({ items }) => {
        const found = currentMedicines(items);
        return (
          <>
            {found.length ? (
              <ul className="list">{found.map((m) => (
                <li key={m.key}>
                  <strong>{m.medication_name}</strong>
                  <span>until {day(m.last_day)}</span>
                  <span>{m.dosage}, {m.frequency}, for {m.disease_name}</span>
                </li>
              ))}</ul>
            ) : (
              <Empty>
                No prescribed medicine is planned for today.
                {items.length > 0 && ` The latest prescription is from ${day(items[0].prescription_date)}.`}
              </Empty>
            )}
            <Link to={`${to}?tab=prescriptions`}>All prescriptions</Link>
          </>
        );
      }}</Loaded>
    </section>
  );
}

export function Allergies({ patientId }) {
  const allergies = useApi(`/patients/${patientId}/allergies`);
  return (
    <section className="card">
      <h2>Allergies</h2>
      <Loaded from={allergies}>{(found) => (found.length ? (
        <ul className="list">{found.map((a) => (
          <li key={a.allergy_id}>
            <strong>{a.name}</strong>
            <span className={/^(Severe|Life)/.test(a.severity) ? "tag outside" : "tag"}>{a.severity}</span>
            <span>{[a.category, a.reaction].filter(Boolean).join(": ")}</span>
          </li>
        ))}</ul>
      ) : <Empty>No allergies are recorded.</Empty>)}</Loaded>
    </section>
  );
}

/** The most important facts of a record on one page. to: the full record */
export default function Overview({ patientId, adult, to, me }) {
  return (
    <>
      {(me.can_view_risks || me.patient_id) && <PatientSummary patientId={patientId} me={me} />}
      <VitalCards patientId={patientId} adult={adult} />
      <div className="cards">
        <LatestTests patientId={patientId} to={to} />
        <div className="stack">
          <Medicines patientId={patientId} to={to} />
          <Allergies patientId={patientId} />
        </div>
      </div>
    </>
  );
}
