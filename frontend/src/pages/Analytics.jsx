import { useState } from "react";
import { useSearchParams } from "react-router";

import {
  Bars, ConfusionChart, GroupChart, HonestyChart, ScoreChart,
} from "../charts.jsx";
import {
  Empty, Field, Loaded, Table, Tile, useApi,
} from "../components.jsx";
import {
  day, dayAndTime, LEVELS, number, percent, sentence,
} from "../format.js";
import Hospital from "./Hospital.jsx";
import RealData from "./RealData.jsx";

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
        <div className="card"><ConfusionChart model={model} /></div>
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
      <h3>All measures</h3>
      <Table rows={models} rowKey={(m) => m.risk} columns={[
        ["Risk", (m) => sentence(m.name)],
        ["Trained on", (m) => day(m.trained_on), , (m) => m.trained_on],
        ["AUC", (m) => m.auc.toFixed(3), "number", (m) => m.auc],
        ["F1", (m) => m.f1.toFixed(3), "number", (m) => m.f1],
        ["Specificity", (m) => percent(m.specificity_percent), "number", (m) => m.specificity_percent],
        ["Accuracy", (m) => percent(m.accuracy_percent), "number", (m) => m.accuracy_percent],
        ["Accuracy of always “no”", (m) => percent(m.accuracy_if_always_no_percent),
          "number", (m) => m.accuracy_if_always_no_percent],
      ]} />
      <p className="muted">
        Accuracy alone misleads here: because most people do not have a
        disease, always answering “no” can be right more often, but it would
        find nobody. AUC and the cases found say more.
      </p>
    </>
  );
}

/** How many patients of each age have a High estimate. */
function HighByAge({ high, ages }) {
  const rows = ages.map((all) => ({ ...all,
    high: high.find((h) => h.ages === all.ages)?.patients ?? 0 }));
  if (!high.length) return null;
  return (
    <div className="card">
      <Bars caption="Patients with a High estimate for at least one disease, by age"
        show={(value) => percent(value)} rows={rows.map((r) => ({
          key: r.ages, name: r.ages,
          parts: [{ value: 100 * r.high / r.patients, tone: "strong" }],
        }))} />
      <small>
        Share of all patients of that age. Diseases are only estimated for
        adults.
      </small>
    </div>
  );
}

const METHODS = [["logistic_regression", "Logistic regression (in use)"],
  ["gradient_boosting", "Gradient boosting"],
  ["neural_network", "Neural network (ANN)"]];
const MEASURES = { auc: "AUC", accuracy_percent: "Accuracy",
  precision_percent: "Precision", recall_percent: "Recall", f1: "F1" };

/** The method in use beside two others. */
function Methods({ data }) {
  const [measure, setMeasure] = useState("auc");
  const show = (value) => (measure.endsWith("percent") ? percent(value) : value.toFixed(3));
  const value = (row, method) => row.methods.find((m) => m.method === method)[measure];
  const gain = Math.max(...data.map((row) =>
    value(row, "neural_network") - value(row, "logistic_regression")));
  return (
    <>
      <h3>Would another method be better?</h3>
      <div className="filters">
        <Field label="Measure">{(props) => (
          <select {...props} value={measure} onChange={(e) => setMeasure(e.target.value)}>
            {Object.entries(MEASURES).map(([key, name]) => (
              <option key={key} value={key}>{name}</option>
            ))}
          </select>
        )}</Field>
      </div>
      <Table rows={data} rowKey={(row) => row.risk} columns={[
        ["Risk", (row) => sentence(row.name)],
        ...METHODS.map(([method, name]) => [name, (row) => show(value(row, method)),
          "number", (row) => value(row, method)]),
      ]} />
      <p className="muted">
        All three learned from the same real people and were tested on the
        same people they had never seen. {measure === "auc" && (
          <>The neural network is better by at most {gain.toFixed(3)}. </>)}
        Logistic regression is used, because its reasons can be worked out
        exactly.
      </p>
    </>
  );
}

/** When the models last ran, and what doctors answered. */
function Activity({ data }) {
  const answered = data.answers.filter((a) => a.agreed + a.changed + a.disagreed);
  return (
    <div className="cards">
      <div className="card">
        <h3>Latest estimates</h3>
        <dl className="facts">
          {data.runs.map((run) => (
            <div key={run.estimates + run.version}>
              <dt>{run.estimates === "diseases" ? "Disease risks" : "Readmission"}, {run.version}</dt>
              <dd>{number(run.patients)} patients on {day(run.latest)}</dd>
            </div>
          ))}
        </dl>
        {!data.runs.length && <Empty>No estimates have been made yet.</Empty>}
      </div>
      <div className="card">
        {answered.length ? (
          <Bars caption="Answers of doctors" legend={[["Agreed", "strong"], ["Changed", "main"], ["Disagreed", "soft"]]}
            rows={answered.map((a) => ({
              key: a.risk, name: sentence(a.name),
              parts: [{ name: "agreed", value: a.agreed, tone: "strong" },
                { name: "changed", value: a.changed, tone: "main" },
                { name: "disagreed", value: a.disagreed, tone: "soft" }],
            }))} />
        ) : (
          <><h3>Answers of doctors</h3><Empty>No doctor has reviewed a result yet.</Empty></>
        )}
      </div>
    </div>
  );
}

function AiModels() {
  const activity = useApi("/analytics/predictions");
  const totals = useApi("/analytics/totals");
  const models = useApi("/analytics/models");
  const methods = useApi("/analytics/comparison");
  const high = useApi("/analytics/high-by-age");
  return (
    <>
      <section>
        <h2>Results in this system</h2>
        <Loaded from={totals}>{(data) => <Totals data={data} />}</Loaded>
        <Loaded from={high}>{(data) => (
          totals.data ? <HighByAge high={data} ages={totals.data.ages} /> : null
        )}</Loaded>
        <Loaded from={activity}>{(data) => <Activity data={data} />}</Loaded>
      </section>
      <section>
        <h2>The models</h2>
        <Loaded from={models}>{(data) => <Models data={data} />}</Loaded>
        <Loaded from={methods}>{(data) => <Methods data={data} />}</Loaded>
      </section>
    </>
  );
}

const VIEWS = { models: "AI models", data: "Real data", hospital: "Hospital" };

export default function Analytics({ title = "Analytics" }) {
  const [query, setQuery] = useSearchParams();
  const view = query.get("view") in VIEWS ? query.get("view") : "models";
  return (
    <>
      <h1>{title}</h1>
      <nav className="tabs" aria-label="Analytics">
        {Object.entries(VIEWS).map(([key, name]) => (
          <button key={key} aria-current={key === view ? "page" : undefined}
            onClick={() => setQuery({ view: key })}>{name}</button>
        ))}
      </nav>
      {view === "models" && <AiModels />}
      {view === "data" && <RealData />}
      {view === "hospital" && <Hospital />}
    </>
  );
}
