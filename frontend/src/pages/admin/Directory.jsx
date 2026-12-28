import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";

import {
  AgeField, Field, Loaded, Pager, Table, useApi,
} from "../../components.jsx";

/** Who is registered. The API sends an admin nothing medical. */
export default function Directory() {
  const [query, setQuery] = useSearchParams();
  const navigate = useNavigate();
  const filters = {
    search: query.get("search") ?? "", age: query.get("age") ?? "",
    status: query.get("status") ?? "",
    sort: query.get("sort") ?? "name",
  };
  const [text, setText] = useState(filters.search);
  const [wanted, setWanted] = useState(filters.age);
  const patients = useApi("/patient-directory",
    { ...filters, page: query.get("page") ?? 1 });
  const change = (values) => setQuery(Object.fromEntries(
    Object.entries({ ...filters, ...values }).filter(([, v]) => v)));

  return (
    <>
      <h1>Patient directory</h1>
      <p className="muted">
        Who is registered at the hospital. An admin cannot see medical records
        or contact details.
      </p>
      <form className="filters" onSubmit={(event) => {
        event.preventDefault();
        change({ search: text.trim(), age: wanted });
      }}>
        <Field label="Name">{(props) => (
          <input {...props} type="search" value={text} minLength={2}
            maxLength={100} placeholder="First, last or both"
            onChange={(e) => setText(e.target.value)} />
        )}</Field>
        <AgeField value={wanted} onChange={setWanted} />
        <Field label="Status">{(props) => (
          <select {...props} value={filters.status}
            onChange={(e) => change({ status: e.target.value })}>
            <option value="">All</option>
            <option>Active</option>
            <option>Inactive</option>
            <option>Deceased</option>
          </select>
        )}</Field>
        <button>Search</button>
      </form>
      <Loaded from={patients}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(p) => p.patient_id}
            empty="No patients found." sort={filters.sort}
            onSort={(sort) => change({ sort })} columns={[
              ["Name", (p) => `${p.last_name}, ${p.first_name}`, , "name"],
              ["Age", (p) => p.age, "number", "age"],
              ["City", (p) => p.city, , "city"],
              ["Status", (p) => p.status],
              ["Login", (p) => {
                const name = `${p.first_name} ${p.last_name}`;
                return (
                  <button type="button" className="quiet" aria-label={`Create login for ${name}`}
                    onClick={() => navigate("/users",
                      { state: { patient: { id: p.patient_id, name } } })}>
                    Create login
                  </button>
                );
              }],
            ]} />
          <Pager data={data} onPage={(page) => change({ page })} />
        </>
      )}</Loaded>
    </>
  );
}
