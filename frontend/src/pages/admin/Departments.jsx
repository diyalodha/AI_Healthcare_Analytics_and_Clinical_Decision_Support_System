import { useState } from "react";
import { Link } from "react-router";

import { Field, Loaded, Table, Tile, useApi } from "../../components.jsx";
import { day, number } from "../../format.js";

export default function Departments() {
  const [type, setType] = useState("");
  const departments = useApi("/departments");
  const overview = useApi("/overview");
  // The overview only names departments that had admissions.
  const admissions = (d) => overview.data && (overview.data.departments
    .find((found) => found.name === d.department_name)?.count ?? 0);

  return (
    <>
      <h1>Departments</h1>
      <Loaded from={departments}>{(data) => (
        <>
          <div className="tiles">
            <Tile name="Departments" icon="departments" value={data.length} />
            <Tile name="Open 24 hours" icon="calendar" tone="teal"
              value={data.filter((d) => d.open_all_day).length} />
            <Tile name="Doctors" icon="doctors" tone="violet" to="/doctors"
              value={data.reduce((sum, d) => sum + d.doctors, 0)} />
          </div>
          <div className="filters">
            <Field label="Type of department">{(props) => (
              <select {...props} value={type} onChange={(e) => setType(e.target.value)}>
                <option value="">All</option>
                {[...new Set(data.map((d) => d.department_type))].sort()
                  .map((name) => <option key={name}>{name}</option>)}
              </select>
            )}</Field>
          </div>
          <Table rowKey={(d) => d.department_id}
            rows={data.filter((d) => !type || d.department_type === type)}
            columns={[
              ["Department", (d) => (
                <><strong>{d.department_name}</strong><small>{d.department_code}</small></>
              ), , (d) => d.department_name],
              ["Type", (d) => d.department_type, , (d) => d.department_type],
              ["Floor", (d) => d.floor_number, "number", (d) => d.floor_number],
              ["Extension", (d) => d.extension],
              ["Open", (d) => (d.open_all_day ? "24 hours"
                : d.opens && `${d.opens} to ${d.closes}`)],
              ["Doctors", (d) => (
                <Link to={`/doctors?department_id=${d.department_id}`}
                  aria-label={`${d.doctors} doctors of ${d.department_name}`}>
                  {number(d.doctors)}
                </Link>
              ), "number", (d) => d.doctors],
              ["Admissions, 30 days", (d) => admissions(d) ?? "–", "number", admissions],
              ["Status", (d) => d.status],
            ]} />
          {overview.data?.admissions_until && (
            <p className="muted">
              Doctors are counted from the doctors' own records. The
              admissions end on {day(overview.data.admissions_until)}, so “30
              days” means the 30 days up to then.
            </p>
          )}
        </>
      )}</Loaded>
    </>
  );
}
