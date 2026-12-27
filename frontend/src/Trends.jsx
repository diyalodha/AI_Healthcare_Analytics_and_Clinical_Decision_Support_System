import { useState } from "react";

import { Loaded, useApi } from "./components.jsx";
import { day, dayAndTime, series } from "./format.js";

/** A line for each series over time. points: {time, values}, oldest first. */
function TrendChart({ title, unit, points, names = [""], normal }) {
  const [at, setAt] = useState(null);
  const times = points.map((p) => new Date(p.time).getTime());
  const values = points.flatMap((p) => p.values).concat(normal ?? []);
  const spread = Math.max(...values) - Math.min(...values) || 1;
  const low = Math.min(...values) - spread * 0.12;
  const high = Math.max(...values) + spread * 0.12;
  const x = (time) => 100 * (time - times[0]) / (times.at(-1) - times[0]);
  const y = (value) => 100 * (high - value) / (high - low);
  const shown = points[at ?? points.length - 1];
  const text = (p) => `${p.values.join("/")} ${unit}`;

  const onPointerMove = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    const place = 100 * (event.clientX - box.left) / box.width;
    const distance = times.map((time) => Math.abs(x(time) - place));
    setAt(distance.indexOf(Math.min(...distance)));
  };
  return (
    <figure className="card trend">
      <figcaption>
        <strong>{title}</strong>
        <span className="value">{text(shown)}</span>
        <small>{at === null ? "Latest, " : ""}{dayAndTime(shown.time)}</small>
      </figcaption>
      <div className="trend-plot" role="img" onPointerMove={onPointerMove}
        onPointerLeave={() => setAt(null)}
        aria-label={`${title}: ${points.length} values, first ${text(points[0])}, latest ${text(points.at(-1))}`}>
        {normal && (
          <i className="normal" style={{ top: `${y(normal[1])}%`, height: `${y(normal[0]) - y(normal[1])}%` }} />
        )}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none">
          {names.map((name, s) => (
            <polyline key={name} className={s ? "second" : "first"}
              points={points.map((p, i) => `${x(times[i])},${y(p.values[s])}`).join(" ")} />
          ))}
        </svg>
        {at !== null && <i className="cross" style={{ left: `${x(times[at])}%` }} />}
        {shown.values.map((value, s) => (
          <i key={names[s]} className={`point ${s ? "second" : "first"}`} style={{
            left: `${x(new Date(shown.time).getTime())}%`, top: `${y(value)}%` }} />
        ))}
      </div>
      <div className="trend-axis">
        <span>{day(points[0].time)}</span><span>{day(points.at(-1).time)}</span>
      </div>
      {names.length > 1 && (
        <span className="legend">{names.map((name, s) => (
          <span key={name}><i className={`swatch ${s ? "soft" : "strong"}`} /> {name}</span>
        ))}</span>
      )}
      {normal && (
        <span className="legend"><span><i className="swatch normal" /> Normal range, {normal[0]} to {normal[1]}</span></span>
      )}
    </figure>
  );
}

const VITALS = [
  ["Blood pressure", "mmHg", ["blood_pressure_systolic", "blood_pressure_diastolic"], ["Upper", "Lower"]],
  ["Heart rate", "beats/min", ["heart_rate_bpm"]],
  ["Oxygen", "%", ["oxygen_saturation"]],
  ["Temperature", "°C", ["temperature_c"]],
  ["Breathing", "breaths/min", ["respiratory_rate"]],
  ["Glucose", "", ["blood_glucose"]],
];

const vitalCharts = (items) => VITALS.map(([title, unit, keys, names]) => ({
  title, unit, names, points: series(items, "recorded_datetime", keys) }));

/** One chart for each test, with the range printed on its results. */
const labCharts = (items) => [...Map.groupBy(
  items, (r) => JSON.stringify([r.test_name, r.unit, r.reference_min_value,
    r.reference_max_value]))].map(([key, found]) => {
  const [title, unit, low, high] = JSON.parse(key);
  return {
    key, title, unit: unit ?? "",
    normal: low !== null && high !== null ? [low, high] : undefined,
    points: series(found, "test_date", ["numeric_result_value"]),
  };
}).sort((a, b) => b.points.length - a.points.length);

const MOST = 10;
const AT_FIRST = 6;

/** Tick the charts to show; all of them if there are only a few. */
function Charts({ charts }) {
  const id = (chart) => chart.key ?? chart.title;
  const [chosen, setChosen] = useState(charts.slice(0, AT_FIRST).map(id));
  return (
    <>
      {charts.length > AT_FIRST && (
        <fieldset>
          <legend>Tests to show, up to {MOST}</legend>
          <div className="choices">{charts.map((chart) => {
            const shown = chosen.includes(id(chart));
            return (
              <label key={id(chart)}>
                <input type="checkbox" checked={shown}
                  disabled={!shown && chosen.length >= MOST}
                  onChange={() => setChosen(shown
                    ? chosen.filter((one) => one !== id(chart)) : [...chosen, id(chart)])} />
                <span>{chart.title}</span>
              </label>
            );
          })}</div>
        </fieldset>
      )}
      <div className="trends">{charts.filter((c) => chosen.includes(id(c))).map((chart) => (
        <TrendChart {...chart} key={id(chart)} />
      ))}</div>
    </>
  );
}

export default function Trends({ patientId, tab, days }) {
  const records = useApi(`/patients/${patientId}/${tab}`,
    { ...days, page_size: 100 });
  return (
    <Loaded from={records}>{(data) => {
      const charts = (tab === "vital-signs" ? vitalCharts : labCharts)(data.items)
        .filter((c) => c.points.length > 1);
      return charts.length > 0 && (
        <Charts key={charts.map((c) => c.key ?? c.title).join()} charts={charts} />
      );
    }}</Loaded>
  );
}
