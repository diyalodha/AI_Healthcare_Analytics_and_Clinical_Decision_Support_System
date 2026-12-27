import { useState } from "react";

import { patch, post } from "../api.js";
import {
  ErrorBox, Field, Level, Loaded, Pager, Table, useAction, useApi,
} from "../components.jsx";
import { toast } from "../feedback.jsx";
import { day, today } from "../format.js";

const TYPES = [
  "Routine", "Chronic Disease", "Medication Review", "Diagnostic Review",
  "Discharge Follow-Up", "Preventive Care", "Other",
];

export function FollowUpForm({
  patientId, resultId = null, purpose = "", onSaved, onCancel,
}) {
  const [values, setValues] = useState({
    planned_date: "", followup_type: "Routine", purpose,
    patient_instructions: "",
  });
  const set = (name) => (event) =>
    setValues({ ...values, [name]: event.target.value });
  const { run, busy, error } = useAction(async () => {
    await post(`/patients/${patientId}/follow-ups`, {
      ...values, result_id: resultId,
      patient_instructions: values.patient_instructions.trim() || null,
    });
    toast("The follow-up was planned.");
    onSaved();
  });
  return (
    <form className="inset" onSubmit={(event) => {
      event.preventDefault();
      run();
    }}>
      <h4>Plan a follow-up</h4>
      <Field label="Date">{(props) => (
        <input {...props} type="date" required min={today()}
          value={values.planned_date} onChange={set("planned_date")} />
      )}</Field>
      <Field label="Type">{(props) => (
        <select {...props} value={values.followup_type}
          onChange={set("followup_type")}>
          {TYPES.map((type) => <option key={type}>{type}</option>)}
        </select>
      )}</Field>
      <Field label="Purpose">{(props) => (
        <textarea {...props} rows="2" required maxLength={2000}
          value={values.purpose} onChange={set("purpose")} />
      )}</Field>
      <Field label="Instructions for the patient (optional)">{(props) => (
        <textarea {...props} rows="2" maxLength={2000}
          value={values.patient_instructions}
          onChange={set("patient_instructions")} />
      )}</Field>
      <ErrorBox error={error} />
      <div className="buttons">
        <button disabled={busy}>{busy ? "Saving…" : "Save follow-up"}</button>
        <button type="button" className="quiet" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

const RESULTS = { Completed: "The patient came", Missed: "The patient did not come",
  Cancelled: "No longer needed" };
const SYMPTOMS = ["Unknown", "Improved", "Stable", "Worsened", "Resolved",
  "New Symptoms"];

/** What came of a planned follow-up. */
function OutcomeForm({ followUp: f, onSaved, onCancel }) {
  const [values, setValues] = useState(
    { status: "Completed", symptoms: "Unknown", outcome: "" });
  const set = (name) => (event) =>
    setValues({ ...values, [name]: event.target.value });
  const came = values.status === "Completed";
  const { run, busy, error } = useAction(async () => {
    await patch(`/follow-ups/${f.followup_id}`, { ...values,
      symptoms: came ? values.symptoms : "Unknown",
      outcome: values.outcome.trim() || null });
    toast("The outcome was saved.");
    onSaved();
  });
  return (
    <form className="card narrow" onSubmit={(event) => {
      event.preventDefault();
      run();
    }}>
      <h2>Outcome of {day(f.planned_date)}</h2>
      <Field label="What happened?">{(props) => (
        <select {...props} value={values.status} onChange={set("status")}>
          {Object.entries(RESULTS).map(([key, name]) => (
            <option key={key} value={key}>{name}</option>
          ))}
        </select>
      )}</Field>
      {came && (
        <Field label="Symptoms">{(props) => (
          <select {...props} value={values.symptoms} onChange={set("symptoms")}>
            {SYMPTOMS.map((name) => <option key={name}>{name}</option>)}
          </select>
        )}</Field>
      )}
      <Field label={came ? "Outcome" : "Remark (optional)"}
        hint="The patient does not see this.">{(props) => (
        <textarea {...props} rows="3" required={came} maxLength={2000}
          value={values.outcome} onChange={set("outcome")} />
      )}</Field>
      <ErrorBox error={error} />
      <div className="buttons">
        <button disabled={busy}>Save outcome</button>
        <button type="button" className="quiet" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

export default function FollowUps({ patientId, me }) {
  const [page, setPage] = useState(1);
  const [finishing, setFinishing] = useState(null);
  const [planning, setPlanning] = useState(false);
  const followUps = useApi(`/patients/${patientId}/follow-ups`, { page });
  return (
    <>
      {me.can_review_risks && !planning && (
        <button onClick={() => setPlanning(true)}>Plan a follow-up</button>
      )}
      {planning && (
        <div className="narrow">
          <FollowUpForm patientId={patientId}
            onCancel={() => setPlanning(false)}
            onSaved={() => {
              setPlanning(false);
              followUps.reload();
            }} />
        </div>
      )}
      {finishing && (
        <OutcomeForm key={finishing.followup_id} followUp={finishing}
          onCancel={() => setFinishing(null)} onSaved={() => {
            setFinishing(null);
            followUps.reload();
          }} />
      )}
      <Loaded from={followUps}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(f) => f.followup_id}
            empty="No follow-ups are planned." columns={[
              ["Date", (f) => day(f.planned_date)],
              ["Type", (f) => f.followup_type],
              ["Purpose", (f) => f.purpose],
              ["Instructions", (f) => f.patient_instructions],
              !me.patient_id && ["Risk level", (f) => f.risk_level && <Level level={f.risk_level} />],
              ["Status", (f) => f.status],
              !me.patient_id && ["Outcome", (f) => [
                f.symptoms !== "Unknown" && f.symptoms, f.outcome].filter(Boolean).join(": ") || null],
              ["Doctor", (f) => f.doctor_name],
              me.can_review_risks && ["Change", (f) => f.status === "Scheduled" && (
                <button type="button" className="quiet"
                  aria-label={`Record the outcome of ${day(f.planned_date)}, ${f.purpose}`}
                  onClick={() => setFinishing(f)}>Record the outcome</button>
              )],
            ].filter(Boolean)} />
          <Pager data={data} onPage={setPage} />
        </>
      )}</Loaded>
    </>
  );
}
