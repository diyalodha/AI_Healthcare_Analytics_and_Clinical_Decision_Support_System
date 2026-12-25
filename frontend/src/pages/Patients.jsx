import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Field, Loaded, Pager, Table, useApi } from "../components.jsx";
import { age, day } from "../format.js";

export default function Patients() {
  const [query, setQuery] = useSearchParams();
  const search = query.get("search") ?? "";
  const gender = query.get("gender") ?? "";
  const [text, setText] = useState(search);
  const patients = useApi("/patients",
    { search, gender, page: query.get("page") ?? 1 });
  const change = (values) => setQuery(Object.fromEntries(
    Object.entries({ search, gender, ...values }).filter(([, v]) => v)));
  useEffect(() => setText(search), [search]);

  return (
    <>
      <h1>Patients</h1>
      <form className="filters" onSubmit={(event) => {
        event.preventDefault();
        change({ search: text.trim() });
      }}>
        <Field label="First or last name">{(props) => (
          <input {...props} type="search" value={text} minLength={2}
            maxLength={100} placeholder="At least 2 letters"
            onChange={(e) => setText(e.target.value)} />
        )}</Field>
        <Field label="Gender">{(props) => (
          <select {...props} value={gender}
            onChange={(e) => change({ gender: e.target.value })}>
            <option value="">All</option>
            <option>Female</option>
            <option>Male</option>
            <option>Other</option>
          </select>
        )}</Field>
        <button>Search</button>
      </form>
      <Loaded from={patients}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(p) => p.patient_id}
            empty="No patients found." columns={[
              ["Name", (p) => (
                <Link to={`/patients/${p.patient_id}`}>
                  {p.last_name}, {p.first_name}
                </Link>
              )],
              ["Age", (p) => age(p.date_of_birth), "number"],
              ["Born", (p) => day(p.date_of_birth)],
              ["Gender", (p) => p.gender],
              ["Blood group", (p) => p.blood_group],
              ["City", (p) => p.city],
            ]} />
          <Pager data={data} onPage={(page) => change({ page })} />
        </>
      )}</Loaded>
    </>
  );
}
