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

/** One estimate against the average, on a 0 to 100% scale. */
export function RiskMeter({ risk, average }) {
  return (
    <div className="meter" role="img"
      aria-label={`${percent(risk)}, average ${percent(average)}`}>
      <i style={{ width: `${Math.min(risk, 100)}%` }} />
      <b style={{ left: `${Math.min(average, 100)}%` }}
        title={`Average ${percent(average)}`} />
    </div>
  );
}
