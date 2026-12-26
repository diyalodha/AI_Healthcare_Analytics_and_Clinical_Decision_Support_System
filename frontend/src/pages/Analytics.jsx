import { useState } from "react";
import { useSearchParams } from "react-router";

import { Bars, GroupChart, HonestyChart, ScoreChart } from "../charts.jsx";
import { Field, Loaded, Table, Tile, useApi } from "../components.jsx";
import { dayAndTime, LEVELS, number, percent, sentence } from "../format.js";
import Hospital from "./Hospital.jsx";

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
        <Tile name="Patients" icon="patients" value={data.patients} />
        <Tile name="Medium and High results" icon="alert" tone="rose"
          value={sum("waiting") + sum("reviewed")} />
        <Tile name="Reviewed by doctors" icon="reviews" tone="teal" value={sum("reviewed")} />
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

function OneModel({ models }) {
  const [risk, setRisk] = useState(models[0].risk);
  const model = models.find((m) => m.risk === risk);
  return (
    <>
      <div className="filters">
        <Field label="Look closer at one model">{(props) => (
          <select {...props} value={risk} onChange={(e) => setRisk(e.target.value)}>
            {models.map((m) => (
              <option key={m.risk} value={m.risk}>{sentence(m.name)}</option>
            ))}
          </select>
        )}</Field>
      </div>
      <div className="cards">
        <div className="card"><HonestyChart model={model} /></div>
        <div className="card"><GroupChart model={model} /></div>
      </div>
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
      <OneModel models={models} />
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

function AiModels() {
  const totals = useApi("/analytics/totals");
  const models = useApi("/analytics/models");
  return (
    <>
      <section>
        <h2>Results in this system</h2>
        <Loaded from={totals}>{(data) => <Totals data={data} />}</Loaded>
      </section>
      <section>
        <h2>The models</h2>
        <Loaded from={models}>{(data) => <Models data={data} />}</Loaded>
      </section>
    </>
  );
}

const VIEWS = { models: "AI models", hospital: "Hospital" };

export default function Analytics({ title = "Analytics" }) {
  const [query, setQuery] = useSearchParams();
  const view = query.get("view") === "hospital" ? "hospital" : "models";
  return (
    <>
      <h1>{title}</h1>
      <nav className="tabs" aria-label="Analytics">
        {Object.entries(VIEWS).map(([key, name]) => (
          <button key={key} aria-current={key === view ? "page" : undefined}
            onClick={() => setQuery({ view: key })}>{name}</button>
        ))}
      </nav>
      {view === "hospital" ? <Hospital /> : <AiModels />}
    </>
  );
}
