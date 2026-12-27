// What a doctor adds to a patient's record.

import { useState } from "react";

import { get, patch, post } from "../../api.js";
import {
  Empty, ErrorBox, Field, Loaded, Pager, useAction, useApi,
} from "../../components.jsx";
import { confirm, toast } from "../../feedback.jsx";
import { day, dayAndTime } from "../../format.js";

const Choice = ({ label, value, onChange, options, first, ...rest }) => (
  <Field label={label}>{(props) => (
    <select {...props} {...rest} value={value}
      onChange={(e) => onChange(e.target.value)}>
      {first !== undefined && <option value="">{first}</option>}
      {options.map((option) => <option key={option}>{option}</option>)}
    </select>
  )}</Field>
);

const Words = ({ label, value, onChange, ...rest }) => (
  <Field label={label}>{(props) => (
    <textarea rows="2" maxLength={2000} {...props} {...rest} value={value}
      onChange={(e) => onChange(e.target.value)} />
  )}</Field>
);

function Form({ title, action, onSave, onCancel, children }) {
  const { run, busy, error } = useAction(onSave);
  return (
    <form className="card narrow" onSubmit={(event) => {
      event.preventDefault();
      run();
    }}>
      <h2>{title}</h2>
      {children}
      <ErrorBox error={error} />
      <div className="buttons">
        <button disabled={busy}>{busy ? "Saving…" : action}</button>
        <button type="button" className="quiet" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

export function DiagnosisForm({ patientId, onSaved, onCancel }) {
  const diseases = useApi("/diseases");
  const [values, setValues] = useState({ disease_id: "", severity: "",
    status: "Confirmed", method: "Clinical Examination", notes: "" });
  const set = (name) => (value) => setValues({ ...values, [name]: value });
  return (
    <Form title="Add a diagnosis" action="Save diagnosis" onCancel={onCancel}
      onSave={async () => {
        await post(`/patients/${patientId}/diagnoses`, { ...values,
          severity: values.severity || null, notes: values.notes.trim() || null });
        toast("The diagnosis was added.");
        onSaved();
      }}>
      <ErrorBox error={diseases.error} />
      <Field label="Disease">{(props) => (
        <select {...props} required value={values.disease_id}
          onChange={(e) => set("disease_id")(e.target.value)}>
          <option value="">Choose…</option>
          {diseases.data?.map((d) => (
            <option key={d.disease_id} value={d.disease_id}>{d.name} ({d.code})</option>
          ))}
        </select>
      )}</Field>
      <Choice label="Status" value={values.status} onChange={set("status")}
        options={["Confirmed", "Suspected", "Under Evaluation"]} />
      <Choice label="Severity" value={values.severity} onChange={set("severity")}
        first="Not stated" options={["Low", "Moderate", "High", "Critical"]} />
      <Choice label="Found by" value={values.method} onChange={set("method")}
        options={["Clinical Examination", "Laboratory", "Radiology", "Combined"]} />
      <Words label="Notes (optional)" value={values.notes} onChange={set("notes")} />
    </Form>
  );
}

/** Search the hospital's medicines and choose one. */
function MedicinePicker({ onChoose }) {
  const [text, setText] = useState("");
  const [found, setFound] = useState(null);
  const { run, busy, error } = useAction(async () => setFound(
    (await get("/medications", { search: text.trim(), page_size: 50 })).items));
  return (
    <>
      <Field label="Find a medicine">{(props) => (
        <span className="joined">
          <input {...props} type="search" value={text} maxLength={100}
            placeholder="At least 2 letters"
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== "Enter") return;
              e.preventDefault();
              if (text.trim().length > 1) run();
            }} />
          <button type="button" className="quiet" onClick={run}
            disabled={busy || text.trim().length < 2}>Find</button>
        </span>
      )}</Field>
      <ErrorBox error={error} />
      {found && (
        <Field label={found.length ? "Medicine" : "No medicine found"}>{(props) => (
          <select {...props} value="" onChange={(e) => {
            onChoose(found.find((m) => m.medication_id === e.target.value));
            setFound(null);
            setText("");
          }}>
            <option value="">Choose…</option>
            {found.map((m) => (
              <option key={m.medication_id} value={m.medication_id}>
                {[m.name, m.strength, m.dosage_form].filter(Boolean).join(", ")}
              </option>
            ))}
          </select>
        )}</Field>
      )}
    </>
  );
}

const ROUTES = ["Oral", "Injection", "Inhalation", "IV", "Topical"];
const FREQUENCIES = ["Once Daily", "Twice Daily", "Three Times Daily",
  "Before Meals", "After Meals"];

export function PrescriptionForm({ patientId, onSaved, onCancel }) {
  const diagnoses = useApi(`/patients/${patientId}/diagnoses`, { page_size: 100 });
  const allergies = useApi(`/patients/${patientId}/allergies`);
  const [diagnosis, setDiagnosis] = useState("");
  const [advice, setAdvice] = useState("");
  const [lines, setLines] = useState([]);
  const change = (at, values) => setLines(lines.map((line, i) =>
    (i === at ? { ...line, ...values } : line)));
  return (
    <Form title="Add a prescription" action="Save prescription"
      onCancel={onCancel} onSave={async () => {
        if (!lines.length) throw new Error("Find and choose a medicine first.");
        await post(`/patients/${patientId}/prescriptions`, {
          diagnosis_id: diagnosis, advice: advice.trim() || null,
          medications: lines.map(({ name, ...line }) => ({
            ...line, duration_days: Number(line.duration_days) })),
        });
        toast("The prescription was added.");
        onSaved();
      }}>
      <p className="note">
        <strong>Allergies: </strong>
        {allergies.error ? allergies.error.message
          : !allergies.data ? "Loading…"
            : allergies.data.map((a) => `${a.name} (${a.severity})`).join(", ")
              || "none recorded"}. This system does not check medicines
        against allergies or each other.
      </p>
      <ErrorBox error={diagnoses.error} />
      <Field label="For the diagnosis">{(props) => (
        <select {...props} required value={diagnosis}
          onChange={(e) => setDiagnosis(e.target.value)}>
          <option value="">Choose…</option>
          {diagnoses.data?.items.filter((d) => d.diagnosis_status !== "Ruled Out")
            .map((d) => (
              <option key={d.diagnosis_id} value={d.diagnosis_id}>
                {d.disease_name}, {day(d.diagnosis_date)}
              </option>
            ))}
        </select>
      )}</Field>
      {lines.map((line, at) => (
        <fieldset key={line.medication_id} className="inset">
          <legend>{line.name}</legend>
          <Field label="Dose">{(props) => (
            <input {...props} required maxLength={50} value={line.dosage}
              onChange={(e) => change(at, { dosage: e.target.value })} />
          )}</Field>
          <Choice label="How often" value={line.frequency} options={FREQUENCIES}
            onChange={(frequency) => change(at, { frequency })} />
          <Field label="Number of days">{(props) => (
            <input {...props} type="number" required min="1" max="365"
              value={line.duration_days}
              onChange={(e) => change(at, { duration_days: e.target.value })} />
          )}</Field>
          <Choice label="Route" value={line.route} options={ROUTES}
            onChange={(route) => change(at, { route })} />
          <button type="button" className="quiet"
            onClick={() => setLines(lines.filter((_, i) => i !== at))}>
            Remove {line.name}
          </button>
        </fieldset>
      ))}
      {lines.length < 10 && (
        <MedicinePicker onChoose={(m) => m
          && !lines.some((line) => line.medication_id === m.medication_id)
          && setLines([...lines, { medication_id: m.medication_id, name: m.name,
            dosage: "", frequency: FREQUENCIES[0], duration_days: "",
            route: "Oral" }])} />
      )}
      <Words label="Advice (optional)" value={advice} onChange={setAdvice} />
    </Form>
  );
}

/** Choose another status for a record; asks first. */
export function StatusChange({ path, what, options, current, onSaved }) {
  const { run, busy, error } = useAction(async (status) => {
    if (!await confirm({ title: `Set to “${status}”?`, action: "Change status",
      text: `${what}. The change is saved under your name.` })) return;
    await patch(path, { status });
    toast(`The status is now “${status}”.`);
    onSaved();
  });
  return (
    <>
      <select className="small" aria-label={`Change status: ${what}`} value=""
        disabled={busy} onChange={(e) => run(e.target.value)}>
        <option value="">Change…</option>
        {options.filter((option) => option !== current)
          .map((option) => <option key={option}>{option}</option>)}
      </select>
      <ErrorBox error={error} />
    </>
  );
}

const NOTE_TYPES = ["Consultation", "Progress", "Follow-Up", "General"];

/** Notes written in this system. Patients do not see them. */
export function Notes({ patientId, me }) {
  const [page, setPage] = useState(1);
  const [values, setValues] = useState({ note_type: NOTE_TYPES[0], text: "" });
  const [writing, setWriting] = useState(false);
  const notes = useApi(`/patients/${patientId}/notes`, { page });
  return (
    <>
      <p className="muted">
        Notes of doctors in this system. They cannot be changed afterwards, and
        the patient does not see them. The example notes in the database are
        generated text, so they are left out.
      </p>
      {writing ? (
        <Form title="Write a note" action="Save note"
          onCancel={() => setWriting(false)} onSave={async () => {
            await post(`/patients/${patientId}/notes`, values);
            toast("The note was saved.");
            setValues({ ...values, text: "" });
            setWriting(false);
            notes.reload();
          }}>
          <Choice label="Type" value={values.note_type} options={NOTE_TYPES}
            onChange={(note_type) => setValues({ ...values, note_type })} />
          <Words label="Note" value={values.text} required rows="6" maxLength={10000}
            onChange={(text) => setValues({ ...values, text })} />
        </Form>
      ) : me.can_review_risks && (
        <button onClick={() => setWriting(true)}>Write a note</button>
      )}
      <Loaded from={notes}>{(data) => (
        <>
          {!data.items.length && <Empty>No notes have been written.</Empty>}
          {data.items.map((n) => (
            <article key={n.note_id} className="card written">
              <strong>{n.note_type}</strong>
              <small>{dayAndTime(n.written_at)}, {n.doctor_name}</small>
              <p>{n.text}</p>
            </article>
          ))}
          <Pager data={data} onPage={setPage} />
        </>
      )}</Loaded>
    </>
  );
}
