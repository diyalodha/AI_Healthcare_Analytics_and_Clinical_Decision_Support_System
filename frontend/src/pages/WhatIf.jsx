import { useEffect, useId, useState } from "react";

import { Level, Loaded, useApi } from "../components.jsx";
import { percent, sentence } from "../format.js";
import { RISKS } from "./Reviews.jsx";

const SMOKING = ["Never", "Former", "Current"];

/** The value after it has stopped changing for a moment. */
function useSettled(value, wait = 200) {
  const [settled, setSettled] = useState(value);
  const key = JSON.stringify(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(JSON.parse(key)), wait);
    return () => clearTimeout(timer);
  }, [key, wait]);
  return settled;
}

function Slider({ label, shown, ...props }) {
  const id = useId();
  return (
    <div className="slider">
      <label htmlFor={id}>{label}</label>
      <output htmlFor={id}>{shown}</output>
      <input {...props} id={id} type="range" />
    </div>
  );
}

function Change({ estimate: e }) {
  if (e.now_percent === null && e.then_percent === null) {
    return <p className="muted">Recorded, so it is not estimated.</p>;
  }
  if (e.then_percent === null) {
    return <p className="muted">Counted as recorded in this what-if.</p>;
  }
  const change = e.now_percent === null ? null : e.then_percent - e.now_percent;
  const same = change !== null && Math.abs(change) < 0.05;
  return (
    <>
      <div className="track" aria-hidden="true">
        <i className={e.then_level.toLowerCase()} style={{ width: `${e.then_percent}%` }} />
        {e.now_percent !== null && <b style={{ left: `${e.now_percent}%` }} />}
      </div>
      <p className="change">
        <strong>{percent(e.then_percent)}</strong> <Level level={e.then_level} />
        <span className="muted">
          {change === null ? "Not estimated today"
            : same ? "No change"
              : `${change > 0 ? "▲" : "▼"} ${Math.abs(change).toFixed(1)} points, today ${percent(e.now_percent)}`}
        </span>
      </p>
    </>
  );
}

function Lab({ data, changes, setChanges }) {
  const { recorded } = data;
  const age = changes.age ?? recorded.age;
  const bmi = changes.bmi ?? recorded.bmi;
  const smoking = changes.smoking ?? recorded.smoking;
  const switched = changes.switched ?? [];
  const set = (values) => setChanges({ ...changes, ...values });
  const changed = Object.values(changes).some((v) => (
    Array.isArray(v) ? v.length : v !== undefined));
  return (
    <div className="lab">
      <section className="card">
        <h2>Change the inputs</h2>
        <Slider label="Age" shown={age} value={age}
          min="18" max={Math.max(90, recorded.age)}
          onChange={(e) => set({ age: Number(e.target.value) })} />
        <Slider label="BMI" shown={bmi.toFixed(1)} value={bmi} step="0.1"
          min={Math.min(15, recorded.bmi)} max={Math.max(50, recorded.bmi)}
          onChange={(e) => set({ bmi: Number(e.target.value) })} />
        <fieldset>
          <legend>Smoking</legend>
          <div className="choices">{SMOKING.map((name) => (
            <label key={name}>
              <input type="radio" name="smoking" checked={smoking === name}
                onChange={() => set({ smoking: name })} />
              <span>{name}</span>
            </label>
          ))}</div>
        </fieldset>
        <fieldset>
          <legend>Recorded diseases</legend>
          <div className="choices">{Object.keys(RISKS).filter((k) => k !== "readmission").map((key) => (
            <label key={key}>
              <input type="checkbox"
                checked={recorded.recorded.includes(key) !== switched.includes(key)}
                onChange={() => set({ switched: switched.includes(key)
                  ? switched.filter((k) => k !== key) : [...switched, key] })} />
              <span>{RISKS[key]}</span>
            </label>
          ))}</div>
        </fieldset>
        <button type="button" className="quiet" disabled={!changed}
          onClick={() => setChanges({})}>Back to the record</button>
      </section>
      <section className="card" aria-label="Estimates with these inputs">
        <h2>What the models say</h2>
        <ul className="results">
          {data.estimates.map((estimate) => (
            <li key={estimate.risk} data-risk={estimate.risk}>
              <h3>{sentence(estimate.name)}</h3>
              <Change estimate={estimate} />
            </li>
          ))}
        </ul>
        <small>The black or white line marks today's estimate.</small>
      </section>
    </div>
  );
}

/** Runs the real models again with other inputs. Nothing is saved. */
export default function WhatIf({ patientId }) {
  const [changes, setChanges] = useState({});
  const result = useApi(`/patients/${patientId}/what-if`, useSettled(changes));
  return (
    <Loaded from={result}>{(data) => (
      <>
        <p className="note">{data.note}</p>
        <Lab data={data} changes={changes} setChanges={setChanges} />
      </>
    )}</Loaded>
  );
}
