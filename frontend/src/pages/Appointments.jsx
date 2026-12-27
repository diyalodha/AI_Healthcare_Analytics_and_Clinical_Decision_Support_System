import { useState } from "react";
import { Link } from "react-router";

import { patch, post } from "../api.js";
import {
  DateRange, Download, Empty, ErrorBox, Field, Loaded, Pager, Table,
  useAction, useApi,
} from "../components.jsx";
import { confirm, toast } from "../feedback.jsx";
import { day, plusDays, today } from "../format.js";

/** A day and one of the doctor's free times on it. */
function DayAndTime({ doctorId, value, onChange }) {
  const free = useApi(doctorId && value.date
    ? `/doctors/${doctorId}/free-times` : null, { day: value.date });
  return (
    <>
      <Field label="Day">{(props) => (
        <input {...props} type="date" required min={today()}
          max={plusDays(today(), 365)} value={value.date}
          onChange={(e) => onChange({ date: e.target.value, time: "" })} />
      )}</Field>
      <ErrorBox error={free.error} />
      <Field label="Time" hint={free.data?.length === 0
        ? "No time is free on this day." : "Free times of 30 minutes"}>{(props) => (
        <select {...props} required value={value.time} disabled={!free.data?.length}
          onChange={(e) => onChange({ ...value, time: e.target.value })}>
          <option value="">Choose…</option>
          {free.data?.map((time) => <option key={time}>{time}</option>)}
        </select>
      )}</Field>
    </>
  );
}

/** Book a visit: a doctor for one of their patients, or a patient for
 * themselves. doctors: the ones to choose from. */
export function BookingForm({ path, doctorId, doctors, onSaved, onCancel }) {
  const [slot, setSlot] = useState({ date: "", time: "" });
  const [doctor, setDoctor] = useState(doctorId ?? "");
  const [type, setType] = useState("Consultation");
  const [reason, setReason] = useState("");
  const { run, busy, error } = useAction(async () => {
    await post(path, { ...slot, appointment_type: type, reason,
      ...(doctors && { doctor_id: doctor }) });
    toast(`Booked for ${day(slot.date)} at ${slot.time}.`);
    onSaved();
  });
  return (
    <form className="card narrow" onSubmit={(event) => {
      event.preventDefault();
      run();
    }}>
      <h2>Book a visit</h2>
      {doctors && (
        <Field label="Doctor" hint="Doctors who have treated you">{(props) => (
          <select {...props} required value={doctor} onChange={(e) => {
            setDoctor(e.target.value);
            setSlot({ ...slot, time: "" });
          }}>
            <option value="">Choose…</option>
            {doctors.map((d) => (
              <option key={d.doctor_id} value={d.doctor_id}>
                {d.name}, {d.specialization}
              </option>
            ))}
          </select>
        )}</Field>
      )}
      <Field label="Type">{(props) => (
        <select {...props} value={type} onChange={(e) => setType(e.target.value)}>
          <option>Consultation</option>
          <option>Follow-up</option>
          <option value="Telemedicine">Telemedicine (online)</option>
        </select>
      )}</Field>
      <DayAndTime doctorId={doctor} value={slot} onChange={setSlot} />
      <Field label="Reason">{(props) => (
        <textarea {...props} rows="2" required maxLength={2000} value={reason}
          onChange={(e) => setReason(e.target.value)} />
      )}</Field>
      <ErrorBox error={error} />
      <div className="buttons">
        <button disabled={busy}>{busy ? "Booking…" : "Book"}</button>
        <button type="button" className="quiet" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function MoveForm({ appointment: a, onSaved, onCancel }) {
  const [slot, setSlot] = useState({ date: a.date, time: "" });
  const { run, busy, error } = useAction(async () => {
    await patch(`/appointments/${a.appointment_id}`, slot);
    toast(`Moved to ${day(slot.date)} at ${slot.time}.`);
    onSaved();
  });
  return (
    <form className="card narrow" onSubmit={(event) => {
      event.preventDefault();
      run();
    }}>
      <h2>Move the visit of {day(a.date)}, {a.time}</h2>
      <DayAndTime doctorId={a.doctor_id} value={slot} onChange={setSlot} />
      <ErrorBox error={error} />
      <div className="buttons">
        <button disabled={busy}>Move</button>
        <button type="button" className="quiet" onClick={onCancel}>Close</button>
      </div>
    </form>
  );
}

const other = (me, a) => (me.patient_id ? a.doctor_name : a.patient_name);

/** The buttons for one visit that is still planned. */
function Actions({ appointment: a, me, onMove, onSaved }) {
  const close = useAction(async (status) => {
    if (status === "Cancelled" && !await confirm({
      title: "Cancel this visit?", action: "Cancel the visit",
      text: `${day(a.date)} at ${a.time}, ${other(me, a)}. The time becomes free for others.`,
    })) return;
    await patch(`/appointments/${a.appointment_id}`, { status });
    toast(status === "Cancelled" ? "The visit was cancelled."
      : "The visit was updated.");
    onSaved();
  });
  if (a.status !== "Scheduled") return null;
  const label = (what) => `${what} ${day(a.date)} ${a.time}, ${other(me, a)}`;
  const button = (text, act) => (
    <button type="button" className="quiet" disabled={close.busy}
      aria-label={label(text)} onClick={act}>{text}</button>
  );
  return (
    <div className="row-buttons">
      {me.doctor_id && a.date <= today() && (
        <>
          {button("Done", () => close.run("Completed"))}
          {button("No show", () => close.run("No Show"))}
        </>
      )}
      {button("Move", () => onMove(a))}
      {button("Cancel", () => close.run("Cancelled"))}
      <ErrorBox error={close.error} />
    </div>
  );
}

const upcoming = () => ({ from: today(), status: "Scheduled" });

/** The next visits, for a dashboard. */
export function NextVisits({ me, onlyToday }) {
  const visits = useApi("/appointments", { ...upcoming(),
    ...(onlyToday && { to: today() }), page_size: onlyToday ? 20 : 3 });
  return (
    <section className="card">
      <h2>{onlyToday ? "Today's visits" : "Next visits"}</h2>
      <Loaded from={visits}>{({ items }) => (items.length ? (
        <ul className="list">{items.map((a) => (
          <li key={a.appointment_id}>
            {me.patient_id ? <strong>{a.doctor_name}</strong>
              : <Link to={`/patients/${a.patient_id}`}>{a.patient_name}</Link>}
            <strong>{onlyToday ? a.time : `${day(a.date)}, ${a.time}`}</strong>
            <span>{[a.appointment_type, a.reason].filter(Boolean).join(": ")}</span>
          </li>
        ))}</ul>
      ) : <Empty>{onlyToday ? "No visits are booked for today." : "No visits are booked."}</Empty>)}</Loaded>
      <Link to="/appointments">All appointments</Link>
    </section>
  );
}

function BookMyself({ onSaved, onCancel }) {
  const doctors = useApi("/me/doctors");
  return (
    <Loaded from={doctors}>{(found) => (found.length ? (
      <BookingForm path="/me/appointments" doctors={found} onSaved={onSaved}
        onCancel={onCancel} />
    ) : (
      <Empty>No doctor has treated you here yet, so a first visit must be booked at the hospital.</Empty>
    ))}</Loaded>
  );
}

const VIEWS = { upcoming: "Upcoming", all: "All" };

export default function Appointments({ me }) {
  const [view, setView] = useState("upcoming");
  const [days, setDays] = useState({ from: "", to: "" });
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState(null);       // "new" or an appointment
  const filters = view === "upcoming" ? upcoming()
    : { ...days, newest_first: true };
  const visits = useApi("/appointments", { ...filters, page });
  const canChange = me.patient_id || me.doctor_id || me.can_manage_users;
  const close = () => setOpen(null);
  const saved = () => {
    close();
    visits.reload();
  };
  return (
    <>
      <h1>Appointments</h1>
      {!me.patient_id && !me.can_manage_users && (
        <p className="muted">
          {me.doctor_id ? "Visits of your patients to you. Book a new one from the patient's record."
            : "Visits to all doctors. Doctors and patients book and change them."}
        </p>
      )}
      {me.can_manage_users && (
        <p className="muted">
          Visits to all doctors. You can move or cancel them. The reason for a
          visit is medical, so it is not shown to you.
        </p>
      )}
      {open === "new" && <BookMyself onSaved={saved} onCancel={close} />}
      {open && open !== "new" && (
        <MoveForm key={open.appointment_id} appointment={open} onSaved={saved}
          onCancel={close} />
      )}
      <nav className="tabs" aria-label="Appointments">
        {Object.entries(VIEWS).map(([key, name]) => (
          <button key={key} aria-current={key === view ? "page" : undefined}
            onClick={() => {
              setView(key);
              setPage(1);
            }}>{name}</button>
        ))}
      </nav>
      <div className="filters">
        {me.patient_id && !open && (
          <button type="button" onClick={() => setOpen("new")}>Book a visit</button>
        )}
        {view === "all" && (
          <DateRange value={days} onChange={(chosen) => {
            setDays(chosen);
            setPage(1);
          }} />
        )}
        <Download path="/appointments" params={filters} name="appointments" />
      </div>
      <Loaded from={visits}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(a) => a.appointment_id}
            empty={view === "upcoming" ? "No visits are booked." : "No visits found."}
            columns={[
              ["Day", (a) => day(a.date)],
              ["Time", (a) => a.time],
              !me.patient_id && ["Patient", (a) => (me.can_view_patients
                ? <Link to={`/patients/${a.patient_id}`}>{a.patient_name}</Link>
                : a.patient_name)],
              !me.doctor_id && ["Doctor", (a) => a.doctor_name],
              ["Department", (a) => a.department_name],
              ["Type", (a) => a.appointment_type],
              !me.can_manage_users && ["Reason", (a) => a.reason],
              ["Status", (a) => a.status],
              canChange && ["Change", (a) => (
                <Actions appointment={a} me={me} onMove={setOpen} onSaved={visits.reload} />
              )],
            ].filter(Boolean)} />
          <Pager data={data} onPage={setPage} />
        </>
      )}</Loaded>
    </>
  );
}
