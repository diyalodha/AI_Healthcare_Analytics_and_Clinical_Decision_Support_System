import { Component, useCallback, useEffect, useId, useState } from "react";
import { Link } from "react-router";

import { get } from "./api.js";
import { day, dayAndTime, number, percent } from "./format.js";
import Icon from "./icons.jsx";

/** Load data; keeps the old data on screen while new data is loading. */
export function useApi(path, params = {}) {
  const [state, setState] = useState({ loading: true });
  const [turn, setTurn] = useState(0);
  const key = JSON.stringify(params);

  useEffect(() => {
    const stop = new AbortController();
    setState((old) => ({
      loading: true, data: old.path === path ? old.data : undefined, path,
    }));
    get(path, JSON.parse(key), stop.signal)
      .then((data) => {
        // A cancelled request must never replace a newer one.
        if (!stop.signal.aborted) setState({ data, path });
      })
      .catch((error) => {
        if (!stop.signal.aborted) setState({ error, path });
      });
    return () => stop.abort();
  }, [path, key, turn]);

  const reload = useCallback(() => setTurn((n) => n + 1), []);
  return { ...state, reload };
}

/** Send something once; keeps the error to show beside the form. */
export function useAction(action) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const run = async (...values) => {
    setBusy(true);
    setError(null);
    try {
      return await action(...values);
    } catch (problem) {
      setError(problem);
      return undefined;
    } finally {
      setBusy(false);
    }
  };
  return { run, busy, error };
}

export const Loading = () => (
  <div className="skeleton" role="status">
    <span className="unseen">Loading…</span><i /><i /><i />
  </div>
);

export const ErrorBox = ({ error, retry }) => error && (
  <div className="error" role="alert">
    {error.message}
    {retry && <button className="quiet" onClick={retry}>Try again</button>}
  </div>
);

/** Loading, error, or the content once there is data. */
export function Loaded({ from, children }) {
  if (from.error) return <ErrorBox error={from.error} retry={from.reload} />;
  if (from.data === undefined) return <Loading />;
  return (
    <div className={from.loading ? "refreshing" : undefined}
      aria-busy={Boolean(from.loading)}>
      {children(from.data)}
    </div>
  );
}

/** Shows a message instead of an empty page if something breaks. */
export class SafetyNet extends Component {
  state = { broken: false };

  static getDerivedStateFromError() {
    return { broken: true };
  }

  render() {
    if (!this.state.broken) return this.props.children;
    return (
      <ErrorBox error={{ message: "Something went wrong on this page." }}
        retry={() => window.location.reload()} />
    );
  }
}

export const Brand = () => (
  <div className="brand">
    <img src="/assets/icon.svg" alt="" width="34" height="34" />
    <span>Healthcare AI</span>
  </div>
);

/** A heartbeat line, as decoration. */
export const Pulse = () => (
  <svg className="pulse" viewBox="0 0 600 120" aria-hidden="true">
    <path pathLength="100" d="M0 70h120l14-26 16 26h40l12 14 22-76 24 98 16-36h60l14-26 16 26h36l12 14 22-76 24 98 16-36h136" />
  </svg>
);

export const Avatar = ({ name }) => (
  <span className="avatar" aria-hidden="true">
    {name.split(/\s+/).filter(Boolean).map((part) => part[0])
      .filter((_, i, all) => i === 0 || i === all.length - 1).join("")}
  </span>
);

/** One number; with "to" it leads to the page behind it.
 * change: percent against the time before; note: small text below. */
export function Tile({ name, value, icon, tone = "blue", to, change, note }) {
  const content = (
    <>
      <span>{name}</span>
      <i className={`chip ${tone}`}><Icon name={icon} /></i>
      <strong>{typeof value === "number" ? number(value) : value}</strong>
      {(note || change !== undefined) && (
        <small>
          {change !== undefined && (
            <b>{change > 0 ? "↑" : change < 0 ? "↓" : "→"} {percent(Math.abs(change))} </b>
          )}
          {note}
        </small>
      )}
    </>
  );
  return to ? <Link className={`tile ${tone}`} to={to}>{content}</Link>
    : <div className={`tile ${tone}`}>{content}</div>;
}

/** Title of a dashboard with today's date and the time of the numbers. */
export const PageHead = ({ title, children }) => {
  const now = new Date().toISOString();
  return (
    <div className="page-head">
      <div><h1>{title}</h1><p>{children}</p></div>
      <div className="today">
        <Icon name="calendar" />
        <div><strong>{day(now)}</strong><small>Opened at {dayAndTime(now).split(", ")[1]}</small></div>
      </div>
    </div>
  );
};

export const Empty = ({ children }) => (
  <p className="empty"><Icon name="empty" />{children}</p>
);

const ICONS = { High: "▲", Medium: "◆", Low: "▽" };

export const Level = ({ level }) => (
  <span className={`level ${level.toLowerCase()}`}>
    <span aria-hidden="true">{ICONS[level]}</span> {level}
  </span>
);

export function Field({ label, hint, children }) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children({ id, "aria-describedby": hint ? `${id}-hint` : undefined })}
      {hint && <small id={`${id}-hint`}>{hint}</small>}
    </div>
  );
}

/** columns: [title, function giving the content, optional "number"] */
export function Table({ columns, rows, rowKey, empty = "Nothing found." }) {
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    // Focusable, so that a wide table can be scrolled with the keyboard.
    <div className="scroll" tabIndex={0} role="group" aria-label="Table">
      <table>
        <thead>
          <tr>{columns.map(([title, , kind]) => (
            <th key={title} scope="col" className={kind}>{title}</th>
          ))}</tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)}>{columns.map(([title, content, kind]) => (
              <td key={title} className={kind}>{content(row) ?? "–"}</td>
            ))}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Pager({ data, onPage }) {
  const last = Math.max(1, Math.ceil(data.total / data.page_size));
  if (data.total <= data.page_size && data.page === 1) return null;
  return (
    <nav className="pager" aria-label="Pages">
      <button className="quiet" disabled={data.page <= 1}
        onClick={() => onPage(data.page - 1)}>Previous</button>
      <span>Page {number(data.page)} of {number(last)} ({number(data.total)} in total)</span>
      <button className="quiet" disabled={data.page >= last}
        onClick={() => onPage(data.page + 1)}>Next</button>
    </nav>
  );
}
