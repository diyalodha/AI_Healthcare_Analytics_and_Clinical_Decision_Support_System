import { Link, useSearchParams } from "react-router";

import { Field, Level, Loaded, Pager, Table, useApi } from "../components.jsx";
import {
  comparedWithAverage, day, number, percent, sentence,
} from "../format.js";

export const RISKS = {
  hypertension: "High blood pressure", heart_disease: "Coronary heart disease",
  stroke: "Stroke", diabetes: "Diabetes", copd: "COPD", asthma: "Asthma",
  kidney_disease: "Chronic kidney disease",
  readmission: "Readmission within 30 days",
};

export default function Reviews() {
  // Filters live in the address, so the back button restores them.
  const [query, setQuery] = useSearchParams();
  const filters = {
    level: query.get("level") ?? "", risk: query.get("risk") ?? "",
  };
  const waiting = useApi("/risk-reviews",
    { ...filters, page: query.get("page") ?? 1 });
  const change = (values) => setQuery(Object.fromEntries(
    Object.entries({ ...filters, ...values }).filter(([, v]) => v)));

  return (
    <>
      <h1>Results waiting for your review</h1>
      <p className="muted">
        Medium and High estimates for your own patients. High comes first, then
        the results furthest above average.
      </p>
      <Loaded from={waiting}>{(data) => {
        const count = (test) => data.counts.filter(test)
          .reduce((sum, c) => sum + c.count, 0);
        const inLevel = (c) => !filters.level || c.level === filters.level;
        return (
          <>
            <div className="tiles">
              <div className="tile"><span>Waiting</span><strong>{number(count(() => true))}</strong></div>
              <div className="tile"><span>High</span><strong>{number(count((c) => c.level === "High"))}</strong></div>
              <div className="tile"><span>Medium</span><strong>{number(count((c) => c.level === "Medium"))}</strong></div>
            </div>
            <div className="filters">
              <Field label="Level">{(props) => (
                <select {...props} value={filters.level}
                  onChange={(e) => change({ level: e.target.value })}>
                  <option value="">High and Medium</option>
                  <option>High</option>
                  <option>Medium</option>
                </select>
              )}</Field>
              <Field label="Risk">{(props) => (
                <select {...props} value={filters.risk}
                  onChange={(e) => change({ risk: e.target.value })}>
                  <option value="">All risks</option>
                  {Object.entries(RISKS).map(([key, name]) => (
                    <option key={key} value={key}>
                      {name} ({number(count((c) => c.risk === key && inLevel(c)))})
                    </option>
                  ))}
                </select>
              )}</Field>
            </div>
            <Table rows={data.items} rowKey={(r) => r.result_id}
              empty="Nothing is waiting for a review here."
              columns={[
                ["Patient", (r) => (
                  <Link to={`/patients/${r.patient_id}`}>{r.patient_name}</Link>
                )],
                ["Risk of", (r) => sentence(r.name)],
                ["Level", (r) => <Level level={r.level} />],
                ["Estimate", (r) => percent(r.risk_percent), "number"],
                ["Compared", (r) =>
                  comparedWithAverage(r.risk_percent, r.average_percent)],
                ["Estimated on", (r) => day(r.estimated_at)],
              ]} />
            <Pager data={data} onPage={(page) => change({ page })} />
          </>
        );
      }}</Loaded>
    </>
  );
}
