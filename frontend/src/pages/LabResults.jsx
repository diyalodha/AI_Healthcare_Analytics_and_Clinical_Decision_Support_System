import { useState } from "react";

import { Bars } from "../charts.jsx";
import { Field, Loaded, Table, Tile, useApi } from "../components.jsx";
import { addUp, number, percent } from "../format.js";

const LEGEND = [["Below", "soft"], ["Above", "strong"]];
const share = (row, part) => 100 * row[part] / row.results;
const bars = (rows, name) => rows.map((row) => ({
  key: row[name], name: String(row[name]),
  parts: [
    { name: "below", value: share(row, "below"), tone: "soft" },
    { name: "above", value: share(row, "above"), tone: "strong" },
  ],
}));

/** Lab results outside their normal range, by test and by year. */
export default function LabResults() {
  const lab = useApi("/analytics/lab");
  const [chosen, setChosen] = useState({ year: "", test: "" });
  const select = (key, label, all, options) => (
    <Field label={label}>{(props) => (
      <select {...props} value={chosen[key]}
        onChange={(e) => setChosen({ ...chosen, [key]: e.target.value })}>
        <option value="">{all}</option>
        {options.map((value) => <option key={value}>{value}</option>)}
      </select>
    )}</Field>
  );
  return (
    <section>
      <h2>Lab results outside the normal range</h2>
      {lab.loading && !lab.data && (
        <p className="muted">Counting every lab result. This takes some seconds the first time.</p>
      )}
      <Loaded from={lab}>{({ counts }) => {
        const tests = addUp(counts.filter(
          (c) => !chosen.year || String(c.year) === chosen.year), "test");
        const years = addUp(counts.filter(
          (c) => !chosen.test || c.test === chosen.test), "year");
        const [all] = addUp(counts.map((c) => ({ ...c, all: "all" })), "all");
        return all && (
          <>
            <div className="tiles">
              <Tile name="Lab results" icon="lab" tone="violet" value={all.results} />
              <Tile name="Outside the range" icon="alert" tone="amber"
                value={all.below + all.above}
                note={`${percent(share(all, "below") + share(all, "above"))} of all results`} />
            </div>
            <div className="filters">
              {select("year", "Year of the first chart", "All years", years.map((y) => y.year))}
              {select("test", "Test of the second chart", "All tests",
                addUp(counts, "test").map((t) => t.test))}
            </div>
            <div className="cards">
              <div className="card">
                <Bars caption="Outside the range, by test" legend={LEGEND}
                  rows={bars(tests, "test")} show={percent} />
              </div>
              <div className="card">
                <Bars caption="Outside the range, by year" legend={LEGEND}
                  rows={bars(years, "year")} show={percent} />
              </div>
            </div>
            <Table rows={tests} rowKey={(t) => t.test} columns={[
              ["Test", (t) => t.test, , (t) => t.test],
              ["Results", (t) => number(t.results), "number", (t) => t.results],
              ["Below", (t) => number(t.below), "number", (t) => t.below],
              ["Above", (t) => number(t.above), "number", (t) => t.above],
              ["Outside the range", (t) => percent(share(t, "below") + share(t, "above")),
                "number", (t) => share(t, "below") + share(t, "above")],
            ]} />
            <p className="muted">
              Each value was compared with the normal range that is saved with it.
            </p>
          </>
        );
      }}</Loaded>
    </section>
  );
}
