import { Component, useCallback, useEffect, useId, useState } from "react";

import { get } from "./api.js";
import { number } from "./format.js";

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
  <p className="muted" role="status">Loading…</p>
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
  if (!rows.length) return <p className="muted">{empty}</p>;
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
