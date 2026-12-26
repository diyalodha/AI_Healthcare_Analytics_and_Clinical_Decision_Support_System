import { Bars, ScoreChart } from "../charts.jsx";
import { Loaded, Table, useApi } from "../components.jsx";
import { dayAndTime, LEVELS, number, percent, sentence } from "../format.js";

const TONES = { High: "strong", Medium: "soft" };

/** Medium and High results for each risk, most first. */
export function ResultsByRisk({ caption, counts }) {
  const risks = new Map(counts.map((c) => [c.risk, c.name]));
  const count = (risk, level) => counts.find(
    (c) => c.risk === risk && c.level === level)?.count ?? 0;
  const rows = [...risks].map(([risk, name]) => ({
    key: risk,
    name: sentence(name),
    parts: ["High", "Medium"].map((level) => (
      { name: level, value: count(risk, level), tone: TONES[level] })),
  }));
  const total = (row) => row.parts[0].value + row.parts[1].value;
  rows.sort((a, b) => total(b) - total(a));
  return (
    <Bars caption={caption} rows={rows}
      legend={[["High", "strong"], ["Medium", "soft"]]} />
  );
}

function Totals({ data }) {
  const sum = (part) => data.results.reduce((n, r) => n + r[part], 0);
  return (
    <>
      <div className="tiles">
        <div className="tile"><span>Patients</span><strong>{number(data.patients)}</strong></div>
        <div className="tile"><span>Medium and High results</span><strong>{number(sum("waiting") + sum("reviewed"))}</strong></div>
        <div className="tile"><span>Reviewed by doctors</span><strong>{number(sum("reviewed"))}</strong></div>
      </div>
      <div className="cards">
        <div className="card">
          <ResultsByRisk caption="Results by risk" counts={data.results.map(
            (r) => ({ ...r, count: r.waiting + r.reviewed }))} />
        </div>
        <div className="card">
          <Bars caption="Patients by age" rows={data.ages.map((group) => ({
            key: group.ages, name: group.ages,
            parts: [{ value: group.patients, tone: "main" }],
          }))} />
        </div>
      </div>
      <p className="muted">
        Synthetic patients, counted {dayAndTime(data.counted_at)}. A patient
        can have several results.
      </p>
    </>
  );
}

function Models({ data }) {
  const models = [...data].sort((a, b) => b.auc - a.auc);
  return (
    <>
      <p className="muted">
        Tested on real people who were not used for training: {
          [...new Map(data.map((m) => [m.data, m.test_records]))]
            .map(([name, rows]) => `${name} (${number(rows)} records)`)
            .join(" and ")}.
      </p>
      <div className="card"><ScoreChart models={models} /></div>
      <h3>How many people really had it, by estimated level</h3>
      <Table rows={models} rowKey={(m) => m.risk} columns={[
        ["Risk", (m) => sentence(m.name)],
        ...LEVELS.map((level) => [level, (m) => percent(
          m.levels.find((l) => l.level === level).actual_percent), "number"]),
        ["Cases found", (m) => percent(m.recall_percent), "number"],
        ["Correct when flagged", (m) => percent(m.precision_percent), "number"],
      ]} />
      <p className="muted">
        “Cases found” and “Correct when flagged” (recall and precision) use a
        threshold chosen to find about 75% of real cases. A Low estimate does
        not rule a disease out.
      </p>
    </>
  );
}

export default function Analytics({ title = "Analytics" }) {
  const totals = useApi("/analytics/totals");
  const models = useApi("/analytics/models");
  return (
    <>
      <h1>{title}</h1>
      <section>
        <h2>This system</h2>
        <Loaded from={totals}>{(data) => <Totals data={data} />}</Loaded>
      </section>
      <section>
        <h2>The models</h2>
        <Loaded from={models}>{(data) => <Models data={data} />}</Loaded>
      </section>
    </>
  );
}
