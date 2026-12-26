import { useState } from "react";
import { useSearchParams } from "react-router";

import { patch } from "../api.js";
import {
  ErrorBox, Field, Loaded, Pager, Table, useAction, useApi,
} from "../components.jsx";
import { toast } from "../feedback.jsx";
import { number } from "../format.js";

const AVAILABILITY = ["Available", "Busy", "On Leave", "Emergency Duty"];
const STATUS = ["Active", "Inactive", "On Leave"];

function EditDoctor({ doctor, departments, onDone, onCancel }) {
  const [form, setForm] = useState({
    department_id: doctor.department_id, status: doctor.status,
    availability_status: doctor.availability_status,
  });
  const { run, busy, error } = useAction(async () => {
    await patch(`/doctors/${doctor.doctor_id}`, form);
    onDone(`${doctor.first_name} ${doctor.last_name} was changed.`);
  });
  const field = (key, label, options) => (
    <Field label={label}>{(props) => (
      <select {...props} value={form[key] ?? ""}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}>
        {options.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </select>
    )}</Field>
  );
  return (
    <form className="card" onSubmit={(event) => {
      event.preventDefault();
      run();
    }}>
      <h2>Dr. {doctor.first_name} {doctor.last_name}</h2>
      <div className="filters">
        {field("department_id", "Department",
          departments.map((d) => [d.department_id, d.department_name]))}
        {field("availability_status", "Availability", AVAILABILITY.map((v) => [v, v]))}
        {field("status", "Status", STATUS.map((v) => [v, v]))}
      </div>
      <ErrorBox error={error} />
      <div className="buttons">
        <button disabled={busy}>Save</button>
        <button type="button" className="quiet" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

export default function Doctors() {
  const [query, setQuery] = useSearchParams();
  const filters = {
    search: query.get("search") ?? "",
    department_id: query.get("department_id") ?? "",
    sort: query.get("sort") ?? "name",
  };
  const [text, setText] = useState(filters.search);
  const [editing, setEditing] = useState(null);
  const departments = useApi("/departments");
  const doctors = useApi("/doctors", { ...filters, page: query.get("page") ?? 1 });
  const change = (values) => setQuery(Object.fromEntries(
    Object.entries({ ...filters, ...values }).filter(([, v]) => v)));

  return (
    <>
      <h1>Doctors</h1>
      <Loaded from={departments}>{(list) => (
        <>
          <form className="filters" onSubmit={(event) => {
            event.preventDefault();
            change({ search: text.trim() });
          }}>
            <Field label="First or last name">{(props) => (
              <input {...props} type="search" value={text} minLength={2}
                maxLength={100} placeholder="At least 2 letters"
                onChange={(e) => setText(e.target.value)} />
            )}</Field>
            <Field label="Department">{(props) => (
              <select {...props} value={filters.department_id}
                onChange={(e) => change({ department_id: e.target.value })}>
                <option value="">All departments</option>
                {list.map((d) => (
                  <option key={d.department_id} value={d.department_id}>
                    {d.department_name} ({number(d.doctors)})
                  </option>
                ))}
              </select>
            )}</Field>
            <button>Search</button>
          </form>
          {editing && (
            <EditDoctor key={editing.doctor_id} doctor={editing} departments={list}
              onCancel={() => setEditing(null)} onDone={(done) => {
                setEditing(null);
                toast(done);
                doctors.reload();
                departments.reload();
              }} />
          )}
        </>
      )}</Loaded>
      <Loaded from={doctors}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(d) => d.doctor_id}
            empty="No doctors found." sort={filters.sort}
            onSort={(sort) => change({ sort })} columns={[
              ["Name", (d) => `${d.last_name}, ${d.first_name}`, , "name"],
              ["Specialization", (d) => d.specialization, , "specialization"],
              ["Department", (d) => d.department_name, , "department"],
              ["Availability", (d) => d.availability_status],
              ["Status", (d) => d.status],
              ["Change", (d) => (
                <button className="quiet" onClick={() => {
                  setEditing(d);
                  window.scrollTo({ top: 0 });
                }} aria-label={`Edit ${d.first_name} ${d.last_name}`}>Edit</button>
              )],
            ]} />
          <Pager data={data} onPage={(page) => change({ page })} />
        </>
      )}</Loaded>
    </>
  );
}
