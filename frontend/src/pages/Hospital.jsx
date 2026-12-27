import { useState } from "react";

import { Bars } from "../charts.jsx";
import { Empty, Field, Loaded, Tile, useApi } from "../components.jsx";
import { day, dayAndTime, sumBy } from "../format.js";
import LabResults from "./LabResults.jsx";
import Stays from "./Stays.jsx";

const bars = (rows) => rows.map(([name, value]) => (
  { key: name, name: String(name), parts: [{ value, tone: "main" }] }));

const Chart = ({ caption, rows }) => (
  <div className="card"><Bars caption={caption} rows={bars(rows)} /></div>
);

const FILTERS = { year: "Year", department: "Department", admission_type: "Type of admission" };

function Admissions({ data }) {
  const [chosen, setChosen] = useState({});
  const found = data.admissions.filter((a) => Object.entries(chosen)
    .every(([key, value]) => !value || String(a[key]) === value));
  const total = (rows, part) => rows.reduce((sum, a) => sum + a[part], 0);
  const admissions = total(found, "admissions");
  const byName = (a, b) => String(a).localeCompare(String(b));
  const years = sumBy(found, "year").sort((a, b) => a[0] - b[0]);
  return (
    <section>
      <h2>Admissions</h2>
      <div className="filters">
        {Object.entries(FILTERS).map(([key, label]) => (
          <Field key={key} label={label}>{(props) => (
            <select {...props} value={chosen[key] ?? ""}
              onChange={(e) => setChosen({ ...chosen, [key]: e.target.value })}>
              <option value="">All</option>
              {[...new Set(data.admissions.map((a) => a[key]))].sort(byName)
                .map((value) => <option key={value}>{value}</option>)}
            </select>
          )}</Field>
        ))}
      </div>
      {admissions ? (
        <>
          <div className="tiles">
            <Tile name="Admissions" icon="admission" tone="amber" value={admissions} />
            <Tile name="Days in hospital" icon="calendar" value={total(found, "days")} />
            <Tile name="Average days per stay" icon="analytics" tone="teal"
              value={Math.round(10 * total(found, "days") / admissions) / 10} />
          </div>
          <div className="cards">
            {!(chosen.year && chosen.admission_type) && (
              <div className="stack">
                {!chosen.year && <Chart caption="Admissions by year" rows={years} />}
                {!chosen.admission_type && (
                  <Chart caption="Admissions by type" rows={sumBy(found, "admission_type")} />
                )}
              </div>
            )}
            {!chosen.department && (
              <Chart caption="Admissions by department" rows={sumBy(found, "department")} />
            )}
          </div>
          {data.latest_admission && (
            <p className="muted">
              The latest admission is from {day(data.latest_admission)}, so
              that year is not complete.
            </p>
          )}
        </>
      ) : <Empty>There are no admissions like this.</Empty>}
    </section>
  );
}

export default function Hospital() {
  const totals = useApi("/analytics/hospital");
  return (
    <Loaded from={totals}>{(data) => (
      <>
        <Admissions data={data} />
        <Stays />
        <LabResults />
        <section>
          <h2>Patients and diagnoses</h2>
          <div className="cards">
            <Chart caption="Most frequent diagnoses"
              rows={data.diagnoses.map((d) => [d.name, d.count])} />
            <Chart caption="Patients by gender"
              rows={data.genders.map((g) => [g.name, g.count])} />
          </div>
        </section>
        <p className="muted">
          Synthetic hospital records, counted {dayAndTime(data.counted_at)}.
          They show how the system works, not what happens in a real hospital.
        </p>
      </>
    )}</Loaded>
  );
}
