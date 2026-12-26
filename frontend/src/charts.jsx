import { number, percent, reasonList, sentence } from "./format.js";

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

/** Horizontal bars. rows: {key, name, parts: [{name, value, tone}]} */
export function Bars({ rows, caption, legend }) {
  const total = (row) => row.parts.reduce((sum, p) => sum + p.value, 0);
  const largest = Math.max(1, ...rows.map(total));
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
            `${p.name ? `${p.name} ` : ""}${number(p.value)}`).join(", ");
          return (
            <li key={row.key} title={text} aria-label={text}>
              <span className="label">{row.name}</span>
              <span className="plot" aria-hidden="true">
                {row.parts.filter((p) => p.value > 0).map((p) => (
                  <i key={p.name ?? "all"} className={`bar ${p.tone}`}
                    style={{ width: `${82 * p.value / largest}%` }} />
                ))}
                <span className="value">{number(total(row))}</span>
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
