import { useState } from "react";
import { Link, useLocation } from "react-router";

import { get, patch, post } from "../api.js";
import {
  ErrorBox, Field, Loaded, Pager, Table, useAction, useApi,
} from "../components.jsx";
import { confirm, toast } from "../feedback.jsx";
import { dayAndTime } from "../format.js";

const ROLES = ["Doctor", "Nurse", "Data Analyst", "Admin"];
const NAME_RULE = "3 to 50 letters, numbers, dots, dashes or underscores";

const Text = ({ label, hint, value, onChange, ...rest }) => (
  <Field label={label} hint={hint}>{(props) => (
    <input {...props} {...rest} value={value}
      onChange={(e) => onChange(e.target.value)} />
  )}</Field>
);

/** Find the doctor record that a doctor's account belongs to. */
function DoctorPicker({ value, onChange }) {
  const [text, setText] = useState("");
  const { run, busy, error } = useAction(async () =>
    setFound((await get("/doctors",
      { search: text.trim(), page_size: 50 })).items));
  const [found, setFound] = useState(null);
  return (
    <>
      <Field label="Find the doctor by name">{(props) => (
        <span className="joined">
          <input {...props} type="search" value={text}
            placeholder="At least 2 letters"
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== "Enter") return;
              e.preventDefault();
              if (text.trim().length > 1) run();
            }} />
          <button type="button" className="quiet"
            disabled={busy || text.trim().length < 2} onClick={() => run()}>
            Find
          </button>
        </span>
      )}</Field>
      <ErrorBox error={error} />
      {found && (
        <Field label={found.length ? "Doctor" : "No doctor found"}>{(props) => (
          <select {...props} required value={value}
            onChange={(e) => onChange(e.target.value)}>
            <option value="">Choose…</option>
            {found.map((d) => (
              <option key={d.doctor_id} value={d.doctor_id}>
                {d.first_name} {d.last_name}, {d.specialization}, {d.department_name}
              </option>
            ))}
          </select>
        )}</Field>
      )}
    </>
  );
}

/** patient: {id, name} if the account is for a patient. */
function NewUser({ patient, onSaved, onCancel }) {
  const [values, setValues] = useState({
    username: "", full_name: patient?.name ?? "",
    role: patient ? "Patient" : "Doctor", temporary_password: "",
    doctor_id: "",
  });
  const set = (name) => (value) => setValues({ ...values, [name]: value });
  const { run, busy, error } = useAction(async () => {
    const isDoctor = values.role === "Doctor";
    if (isDoctor && !values.doctor_id) {
      throw new Error("Find and choose the doctor this account is for.");
    }
    const user = await post("/users",
      { ...values, doctor_id: isDoctor ? values.doctor_id : null,
        patient_id: patient?.id ?? null });
    onSaved(`${user.username} was created. Give them the temporary password; `
      + "they choose their own at first login.");
  });
  return (
    <form className="card narrow" onSubmit={(event) => {
      event.preventDefault();
      run();
    }}>
      <h2>{patient ? `Login for the patient ${patient.name}` : "New user"}</h2>
      {patient ? (
        <p className="muted">The patient will see their own record only.</p>
      ) : (
        <>
          <Field label="Role">{(props) => (
            <select {...props} value={values.role}
              onChange={(e) => set("role")(e.target.value)}>
              {ROLES.map((role) => <option key={role}>{role}</option>)}
            </select>
          )}</Field>
          <p className="muted">
            For a patient, start from the <Link to="/directory">patient directory</Link>.
          </p>
        </>
      )}
      {values.role === "Doctor" && (
        <DoctorPicker value={values.doctor_id} onChange={set("doctor_id")} />
      )}
      <Text label="Full name" required maxLength={150}
        value={values.full_name} onChange={set("full_name")} />
      <Text label="Username" hint={NAME_RULE} required autoComplete="off"
        pattern="[A-Za-z0-9._\-]{3,50}" value={values.username}
        onChange={set("username")} />
      <Text label="Temporary password" hint="At least 12 characters" required
        type="password" autoComplete="new-password" minLength={12}
        maxLength={128} value={values.temporary_password}
        onChange={set("temporary_password")} />
      <ErrorBox error={error} />
      <div className="buttons">
        <button disabled={busy}>{busy ? "Creating…" : "Create user"}</button>
        <button type="button" className="quiet" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function EditUser({ user, me, onSaved, onCancel }) {
  const [names, setNames] = useState(
    { username: user.username, full_name: user.full_name });
  const [password, setPassword] = useState("");
  const isMe = user.user_id === me.user_id;
  const active = user.account_status === "Active";
  const url = `/users/${user.user_id}`;
  const save = useAction(async () => {
    await patch(url, names);
    onSaved("The names were saved.");
  });
  const reset = useAction(async () => {
    if (!await confirm({
      title: "Reset this password?", action: "Reset password",
      text: `${user.username} is logged out and must use the temporary password once.`,
    })) return;
    await post(`${url}/reset-password`, { temporary_password: password });
    onSaved(`${user.username} has a new temporary password.`);
  });
  const status = useAction(async () => {
    if (active && !await confirm({
      title: "Deactivate this account?", action: "Deactivate",
      text: `${user.username} is logged out and cannot log in until the account is activated again.`,
    })) return;
    await patch(`${url}/status`,
      { account_status: active ? "Inactive" : "Active" });
    onSaved(`${user.username} is now ${active ? "inactive" : "active"}.`);
  });
  return (
    <section className="card narrow">
      <h2>Edit {user.username}</h2>
      <form onSubmit={(event) => {
        event.preventDefault();
        save.run();
      }}>
        <Text label="Full name" required maxLength={150}
          value={names.full_name}
          onChange={(full_name) => setNames({ ...names, full_name })} />
        <Text label="Username" hint={`${NAME_RULE}. Used at the next login.`}
          required autoComplete="off" pattern="[A-Za-z0-9._\-]{3,50}"
          value={names.username}
          onChange={(username) => setNames({ ...names, username })} />
        <ErrorBox error={save.error} />
        <div className="buttons">
          <button disabled={save.busy}>Save names</button>
          <button type="button" className="quiet" onClick={onCancel}>Close</button>
        </div>
      </form>
      {isMe ? (
        <p className="muted">Change your own password under My account.</p>
      ) : (
        <>
          <form className="inset" onSubmit={(event) => {
            event.preventDefault();
            reset.run();
          }}>
            <h4>Reset password</h4>
            <Text label="New temporary password" required type="password"
              hint="At least 12 characters. This also unlocks the account."
              autoComplete="new-password" minLength={12} maxLength={128}
              value={password} onChange={setPassword} />
            <ErrorBox error={reset.error} />
            <button className="quiet" disabled={reset.busy}>Reset password</button>
          </form>
          <div className="inset">
            <h4>{active ? "Deactivate" : "Activate"} account</h4>
            <p>{active ? "The user is logged out and cannot log in."
              : "The user can log in again."}</p>
            <ErrorBox error={status.error} />
            <button className="quiet" disabled={status.busy}
              onClick={() => status.run()}>
              {active ? "Deactivate" : "Activate"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

export default function Users({ me }) {
  const [page, setPage] = useState(1);
  // The patient directory sends the patient who needs a login.
  const patient = useLocation().state?.patient;
  const [open, setOpen] = useState(patient ? "new" : null);   // or a user
  const [forPatient, setForPatient] = useState(patient);
  const users = useApi("/users", { page });
  const close = () => {
    setOpen(null);
    setForPatient(null);
  };
  const saved = (text) => {
    toast(text);
    close();
    users.reload();
  };
  return (
    <>
      <h1>Users</h1>
      {open === "new" && <NewUser patient={forPatient} onSaved={saved} onCancel={close} />}
      {open && open !== "new" && (
        <EditUser key={open.user_id} user={open} me={me} onSaved={saved}
          onCancel={close} />
      )}
      {!open && <button onClick={() => setOpen("new")}>New user</button>}
      <Loaded from={users}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(u) => u.user_id} columns={[
            ["Username", (u) => u.username],
            ["Full name", (u) => u.full_name],
            ["Role", (u) => u.role],
            ["Status", (u) => (u.is_locked ? "Locked for now"
              : u.must_change_password && u.account_status === "Active"
                ? "Waiting for first login" : u.account_status)],
            ["Last login (UTC)", (u) => dayAndTime(u.last_login) || null],
            ["Change", (u) => (
              <button className="quiet" aria-label={`Edit ${u.username}`}
                onClick={() => setOpen(u)}>Edit</button>
            )],
          ]} />
          <Pager data={data} onPage={setPage} />
        </>
      )}</Loaded>
    </>
  );
}
