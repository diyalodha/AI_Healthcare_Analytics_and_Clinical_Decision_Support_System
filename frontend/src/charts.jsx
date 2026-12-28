import { useState } from "react";

import {
  asHundred, axisTop, day, monthName, number, percent, reasonList, sentence,
} from "./format.js";

/** How much each input raised (right) or lowered (left) one estimate. */
export function ReasonsChart({ reasons }) {
  const list = reasonList(reasons);
  if (!list.length) {
    return <p className="muted">No single input changed this estimate much.</p>;
  }
  const largest = Math.max(...list.map((r) => Math.abs(r.effect)));
  return (
    <figure className="chart">
      <figcaption>
        <strong>Why this estimate?</strong>
        <span className="legend">
          <span><i className="swatch lowers" /> Lowers the risk</span>
          <span><i className="swatch raises" /> Raises the risk</span>
        </span>
      </figcaption>
      <ul className="reasons">
        {list.map(({ feature, label, effect, odds }) => {
          const raises = effect > 0;
          const text = `${label}: ${raises ? "raises" : "lowers"} the risk, `
            + `odds × ${odds.toFixed(2)}`;
          return (
            <li key={feature} title={text} aria-label={text}>
              <span className="label">{label}</span>
              <span className="plot" aria-hidden="true">
                <i className={raises ? "bar raises" : "bar lowers"}
                  style={{ width: `${50 * Math.abs(effect) / largest}%` }} />
              </span>
              <span className="value" aria-hidden="true">× {odds.toFixed(2)}</span>
            </li>
          );
        })}
      </ul>
      <small>
        Compared with an average person in the training data. “× 2” means this
        input doubles the odds. The reasons describe the model; they do not
        prove a cause.
      </small>
    </figure>
  );
}

/** Horizontal bars. rows: {key, name, parts: [{name, value, tone}]}
 * show turns a value into text. */
export function Bars({ rows, caption, legend, show = number }) {
  const total = (row) => row.parts.reduce((sum, p) => sum + p.value, 0);
  const largest = Math.max(...rows.map(total)) || 1;
  return (
    <figure className="chart">
      <figcaption>
        <strong>{caption}</strong>
        {legend && (
          <span className="legend">
            {legend.map(([name, tone]) => (
              <span key={name}><i className={`swatch ${tone}`} /> {name}</span>
            ))}
          </span>
        )}
      </figcaption>
      <ul className="bars">
        {rows.map((row) => {
          const text = `${row.name}: ` + row.parts.map((p) =>
            `${p.name ? `${p.name} ` : ""}${show(p.value)}`).join(", ");
          return (
            <li key={row.key} title={text} aria-label={text}>
              <span className="label">{row.name}</span>
              <span className="plot" aria-hidden="true">
                {row.parts.filter((p) => p.value > 0).map((p) => (
                  <i key={p.name ?? "all"} className={`bar ${p.tone}`}
                    style={{ width: `${82 * p.value / largest}%` }} />
                ))}
                <span className="value">{show(total(row))}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}

/** Test score of each model with its 95% range, from 0.5 to 1. */
export function ScoreChart({ models }) {
  const at = (score) => `${100 * (score - 0.5) / 0.5}%`;
  return (
    <figure className="chart">
      <figcaption>
        <strong>How well each model ranks people (AUC, 95% range)</strong>
      </figcaption>
      <ul className="scores">
        {models.map((m) => {
          const text = `${sentence(m.name)}: ${m.auc.toFixed(3)}, 95% range `
            + `${m.auc_low.toFixed(3)} to ${m.auc_high.toFixed(3)}`;
          return (
            <li key={m.risk} title={text} aria-label={text}>
              <span className="label">{sentence(m.name)}</span>
              <span className="plot" aria-hidden="true">
                <i className="range" style={{
                  left: at(m.auc_low),
                  width: `${200 * (m.auc_high - m.auc_low)}%`,
                }} />
                <i className="dot" style={{ left: at(m.auc) }} />
              </span>
              <span className="value" aria-hidden="true">{m.auc.toFixed(3)}</span>
            </li>
          );
        })}
        <li className="axis" aria-hidden="true">
          <span className="label" />
          <span className="plot">
            {[0.5, 0.6, 0.7, 0.8, 0.9, 1].map((tick) => (
              <span key={tick} style={{ left: at(tick) }}>{tick}</span>
            ))}
          </span>
          <span className="value" />
        </li>
      </ul>
      <small>0.5 is guessing and 1 is perfect.</small>
    </figure>
  );
}

/** One estimate as a ring from 0 to 100%, with a mark at the average. */
export function RiskRing({ risk, average, level }) {
  return (
    <div className="ring">
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <circle cx="60" cy="60" r="50" pathLength="100" />
        <circle cx="60" cy="60" r="50" pathLength="100"
          className={`value ${level.toLowerCase()}`}
          strokeDasharray={`${Math.min(risk, 100)} 100`} />
        {average && (
          <line x1="60" y1="2" x2="60" y2="18"
            transform={`rotate(${3.6 * average} 60 60)`} />
        )}
      </svg>
      <strong>{percent(risk)}</strong>
    </div>
  );
}

/** 100 people with a similar estimate; the coloured ones had the disease. */
export function HundredPeople({ risk, name, level, similar }) {
  const { count, range, text } = asHundred(risk, name, similar);
  return (
    <figure className="hundred">
      <svg viewBox="0 0 200 65" aria-hidden="true">
        {Array.from({ length: 100 }, (_, i) => (
          <path key={i} className={i < count ? level.toLowerCase() : undefined}
            transform={`translate(${10 * (i % 20)} ${13 * Math.floor(i / 20)})`}
            d="M5 .8a2 2 0 1 1 0 4a2 2 0 1 1 0-4zM1.8 11.5v-3a2.6 2.6 0 0 1 2.6-2.6h1.2a2.6 2.6 0 0 1 2.6 2.6v3z" />
        ))}
      </svg>
      <figcaption>
        <strong>{text}</strong>
        <small>
          Counted among {number(similar.people)} real people the model had
          never seen, with an estimate of {range}.
        </small>
      </figcaption>
    </figure>
  );
}

/** Do the estimates come true? Ten equal groups of test records. */
export function HonestyChart({ model }) {
  const largest = Math.max(...model.bands.flatMap(
    (b) => [b.estimated_percent, b.actual_percent]));
  const at = (value) => 100 * value / largest;
  return (
    <figure className="chart">
      <figcaption>
        <strong>Does it happen as often as estimated?</strong>
        <span className="legend">
          <span><i className="swatch strong" /> Estimated</span>
          <span><i className="swatch soft" /> Really had it</span>
        </span>
      </figcaption>
      <ul className="pairs">
        {model.bands.map((b, i) => {
          const text = `Group ${i + 1}: estimated ${percent(b.estimated_percent)}, `
            + `really ${percent(b.actual_percent)}`;
          return (
            <li key={b.estimated_percent} title={text} aria-label={text}>
              <span className="plot" aria-hidden="true">
                <i className="bar strong" style={{ height: `${at(b.estimated_percent)}%` }} />
                <i className="bar soft" style={{ height: `${at(b.actual_percent)}%` }} />
              </span>
              <span className="value" aria-hidden="true">{percent(b.actual_percent, 0)}</span>
            </li>
          );
        })}
      </ul>
      <small>
        Test records in ten equal groups, from the lowest estimates on the
        left to the highest on the right. Bars of the same height mean that
        the estimates can be taken at face value.
      </small>
    </figure>
  );
}

/** How many real cases the model finds in each group of people. */
export function GroupChart({ model }) {
  const lowest = model.groups.reduce(
    (a, b) => (b.recall_percent < a.recall_percent ? b : a));
  return (
    <figure className="chart">
      <figcaption><strong>Does it work equally well for everyone?</strong></figcaption>
      <ul className="bars">
        {model.groups.map((g) => {
          const text = `${g.group}: finds ${percent(g.recall_percent, 0)} of cases, `
            + `AUC ${g.auc.toFixed(3)}, ${number(g.records)} records`;
          return (
            <li key={g.group} title={text} aria-label={text}>
              <span className="label">{g.group}</span>
              <span className="plot" aria-hidden="true">
                <i className="bar main" style={{ width: `${0.8 * g.recall_percent}%` }} />
                <span className="value">{percent(g.recall_percent, 0)}</span>
              </span>
            </li>
          );
        })}
      </ul>
      <small>
        Share of real cases that the model finds, by sex and age. It misses
        most among: {lowest.group}, where it finds {percent(lowest.recall_percent, 0)}.
      </small>
    </figure>
  );
}

const Scale = ({ top }) => (
  <div className="scale" aria-hidden="true">
    {[top, top / 2, 0].map((value) => <span key={value}>{number(value)}</span>)}
  </div>
);

/** One value for each day as a filled line. days: {day, value} */
export function AreaChart({ caption, days, unit }) {
  const [at, setAt] = useState(null);
  const top = axisTop(Math.max(...days.map((d) => d.value)));
  const x = (i) => (days.length > 1 ? 100 * i / (days.length - 1) : 50);
  const y = (value) => 100 - 100 * value / top;
  // Curves that never go above or below the values they connect.
  const line = days.map(({ value }, i) => {
    if (!i) return `M${x(0)},${y(value)}`;
    const middle = (x(i - 1) + x(i)) / 2;
    return `C${middle},${y(days[i - 1].value)} ${middle},${y(value)} ${x(i)},${y(value)}`;
  }).join("");
  const shown = at === null ? null : days[at];
  return (
    <figure className="chart">
      <figcaption><strong>{caption}</strong></figcaption>
      <div className="axes">
        <Scale top={top} />
        <div className="area" aria-hidden="true"
          onPointerLeave={() => setAt(null)}
          onPointerMove={(event) => {
            const box = event.currentTarget.getBoundingClientRect();
            const place = (event.clientX - box.left) / box.width;
            setAt(Math.round(
              Math.min(1, Math.max(0, place)) * (days.length - 1)));
          }}>
          <svg viewBox="0 0 100 100" preserveAspectRatio="none">
            <defs>
              <linearGradient id="area-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" /><stop offset="1" />
              </linearGradient>
            </defs>
            <path className="fill" d={`${line}L${x(days.length - 1)},100L${x(0)},100Z`} />
            <path className="line" d={line} />
          </svg>
          {shown && (
            <>
              <i className="cross" style={{ left: `${x(at)}%` }} />
              <i className="point" style={{ left: `${x(at)}%`, top: `${y(shown.value)}%` }} />
              <span className={x(at) > 50 ? "tip left" : "tip"} style={{ left: `${x(at)}%` }}>
                <strong>{number(shown.value)}</strong> {unit}<br />{day(shown.day)}
              </span>
            </>
          )}
        </div>
        <div className="ends">
          <span>{day(days[0].day)}</span><span>{day(days.at(-1).day)}</span>
        </div>
      </div>
      <details>
        <summary>Show as a table</summary>
        <div className="scroll short" tabIndex={0} role="group" aria-label={caption}>
          <table>
            <thead><tr><th scope="col">Day</th><th scope="col" className="number">{sentence(unit)}</th></tr></thead>
            <tbody>{days.map((d) => (
              <tr key={d.day}><td>{day(d.day)}</td><td className="number">{number(d.value)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}

/** Admissions beside discharges. rows: {month, admissions, discharges} */
export function MonthChart({ caption, rows }) {
  const top = axisTop(Math.max(...rows.flatMap((r) => [r.admissions, r.discharges])));
  return (
    <figure className="chart">
      <figcaption>
        <strong>{caption}</strong>
        <span className="legend">
          <span><i className="swatch strong" /> Admissions</span>
          <span><i className="swatch soft" /> Discharges</span>
        </span>
      </figcaption>
      <div className="axes">
        <Scale top={top} />
        <ul className="months">
          {rows.map((r) => {
            const text = `${monthName(r.month)}: ${number(r.admissions)} admissions, `
              + `${number(r.discharges)} discharges`;
            return (
              <li key={r.month} title={text} aria-label={text}>
                <span className="plot" aria-hidden="true">
                  <i className="bar strong" style={{ height: `${100 * r.admissions / top}%` }} />
                  <i className="bar soft" style={{ height: `${100 * r.discharges / top}%` }} />
                </span>
                <span className="label" aria-hidden="true">{monthName(r.month).slice(0, 3)}</span>
              </li>
            );
          })}
        </ul>
        <div className="ends">
          <span>{monthName(rows[0].month)}</span><span>{monthName(rows.at(-1).month)}</span>
        </div>
      </div>
      <details>
        <summary>Show as a table</summary>
        <div className="scroll short" tabIndex={0} role="group" aria-label={caption}>
          <table>
            <thead><tr>
              <th scope="col">Month</th>
              <th scope="col" className="number">Admissions</th>
              <th scope="col" className="number">Discharges</th>
            </tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.month}>
                <td>{monthName(r.month)}</td>
                <td className="number">{number(r.admissions)}</td>
                <td className="number">{number(r.discharges)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}

/** Confusion matrix: what the model said against what was true. */
export function ConfusionChart({ model }) {
  const c = model.confusion;
  const rows = [
    ["Really had it", [c.true_positive, "found"], [c.false_negative, "missed"]],
    ["Did not have it", [c.false_positive, "false alarm"], [c.true_negative, "correctly not flagged"]],
  ];
  return (
    <figure className="chart">
      <figcaption><strong>Where is it right and wrong?</strong></figcaption>
      <table className="confusion">
        <thead><tr>
          <th scope="col">Test records</th>
          <th scope="col">Flagged</th>
          <th scope="col">Not flagged</th>
        </tr></thead>
        <tbody>{rows.map(([name, ...cells]) => (
          <tr key={name}>
            <th scope="row">{name}</th>
            {cells.map(([count, meaning]) => {
              const part = 100 * count / (cells[0][0] + cells[1][0]);
              return (
                <td key={meaning} style={{ "--part": `${0.45 * part}%` }}>
                  <strong>{number(count)}</strong>
                  <small>{percent(part, 0)} {meaning}</small>
                </td>
              );
            })}
          </tr>
        ))}</tbody>
      </table>
      <small>
        The percentages add up to 100 in each row. A stronger colour means a
        larger share of the row.
      </small>
    </figure>
  );
}

/** Upright bars for a few named groups. A name keeps its colour, also when
 * another group becomes the largest. rows: {name, count} */
export function Columns({ caption, rows }) {
  const top = axisTop(Math.max(...rows.map((r) => r.count)));
  const names = rows.map((r) => r.name).sort();
  return (
    <figure className="chart">
      <figcaption><strong>{caption}</strong></figcaption>
      <div className="axes">
        <Scale top={top} />
        <ul className="columns">
          {rows.map(({ name, count }) => (
            <li key={name} title={`${name}: ${number(count)}`}>
              <i className={`bar group-${names.indexOf(name) + 1}`}
                style={{ height: `${100 * count / top}%` }}>
                <span className="value">{number(count)}</span>
              </i>
              <span className="label">{name}</span>
            </li>
          ))}
        </ul>
      </div>
    </figure>
  );
}
