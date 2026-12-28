import { Loaded, useApi } from "../components.jsx";
import { summarise } from "../format.js";

/** Estimates a doctor agreed with or corrected. */
export const reviewed = (risks) => [risks.diseases, risks.readmission]
  .filter(Boolean).flatMap((group) => group.estimates)
  .filter((e) => ["Approved", "Modified"].includes(e.review_status))
  .map((e) => ({ risk: e.risk, name: e.name, level: e.doctor_level ?? e.level,
    risk_percent: e.doctor_level ? null : e.risk_percent, reasons: e.reasons }));

/** Everything the summary and the report need, or the part that is missing. */
export function useRecord(id, me) {
  const url = `/patients/${id}`;
  const all = { page_size: 100 };
  const parts = [
    useApi(url), useApi(`${url}/allergies`), useApi(`${url}/diagnoses`, all),
    useApi(`${url}/prescriptions`, all),
    useApi(`${url}/vital-signs`, { page_size: 1 }),
    useApi(`${url}/lab-results`, all), useApi(`${url}/follow-ups`, all),
    useApi(me.patient_id ? "/me/insights" : `${url}/risks`),
  ];
  const waiting = parts.find((part) => part.error || !part.data);
  if (waiting) return { waiting };
  const [patient, allergies, diagnoses, prescriptions, vitals, results,
    followUps, risks] = parts.map((part) => part.data);
  return { record: {
    patient, allergies, diagnoses: diagnoses.items,
    prescriptions: prescriptions.items, vitals: vitals.items,
    results: results.items, followUps: followUps.items,
    estimates: me.patient_id ? risks.insights : reviewed(risks),
  }, risks };
}

export function Summary({ record }) {
  return (
    <section className="card summary">
      <h2>Summary</h2>
      <dl>{summarise(record).map(([topic, text]) => (
        <div key={topic}><dt>{topic}</dt><dd>{text}</dd></div>
      ))}</dl>
      <small>
        Put together by fixed rules from this record. It adds nothing and is
        not medical advice; the full record counts.
      </small>
    </section>
  );
}

/** For staff, estimates that wait for a review are included. */
export default function PatientSummary({ patientId, me }) {
  const { waiting, record, risks } = useRecord(patientId, me);
  if (waiting) return <Loaded from={waiting}>{() => null}</Loaded>;
  const current = [risks.diseases, risks.readmission].filter(Boolean)
    .flatMap((group) => group.estimates)
    .filter((e) => e.review_status !== "Rejected")
    .map((e) => (e.doctor_level
      ? { ...e, level: e.doctor_level, risk_percent: null } : e));
  return <Summary record={me.patient_id ? record : { ...record, estimates: current }} />;
}
