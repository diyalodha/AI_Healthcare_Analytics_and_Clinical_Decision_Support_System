import { Component, useCallback, useEffect, useId, useState } from "react";
import { Link } from "react-router";

import { get } from "./api.js";
import { toast } from "./feedback.jsx";
import {
  day, dayAndTime, number, percent, sortRows, toCsv,
} from "./format.js";
import Icon from "./icons.jsx";

/** Load data; keeps the old data on screen while new data is loading.
 * Without a path nothing is loaded. When version changes, it loads again. */
export function useApi(path, params = {}, version = 0) {
  const [state, setState] = useState({ loading: true });
  const [turn, setTurn] = useState(0);
  const key = JSON.stringify(params);

  useEffect(() => {
    if (!path) {
      setState({});
      return undefined;
    }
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
  }, [path, key, turn, version]);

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

/** Sahetu is Sanskrit for "having a reason". */
export const Brand = () => (
  <div className="brand">
    <img src="/assets/icon.svg" alt="" width="34" height="34" />
    <span>Sahetu</span>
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
      <Pulse />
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

const NOTES = { Normal: "In range", Above: "▲ Above range",
  Below: "▼ Below range", Outside: "◆ Outside range",
  Check: "◆ Check reading" };

/** Where a value lies compared with its normal range. */
export const RangeNote = ({ note }) => note && (
  <span className={note === "Normal" ? "tag" : "tag outside"}>{NOTES[note]}</span>
);

const MOST_PAGES = 10;

/** Saves all pages of a list, up to 1,000 rows, as a file. */
export function Download({ path, params = {}, name }) {
  const { run, busy, error } = useAction(async () => {
    const rows = [];
    let total = 0;
    for (let page = 1; page <= MOST_PAGES; page += 1) {
      const data = await get(path, { ...params, page, page_size: 100 });
      rows.push(...data.items);
      total = data.total;
      if (rows.length >= total || !data.items.length) break;
    }
    if (!rows.length) {
      toast("There is nothing to download.");
      return;
    }
    // The first character tells Excel that the text is UTF-8.
    const url = URL.createObjectURL(new Blob(["\ufeff", toCsv(rows)],
      { type: "text/csv" }));
    Object.assign(document.createElement("a"),
      { href: url, download: `${name}.csv` }).click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(rows.length < total
      ? `Downloaded the first ${number(rows.length)} of ${number(total)} rows.`
      : `Downloaded ${number(rows.length)} rows.`);
  });
  return (
    <>
      <button type="button" className="quiet" disabled={busy} onClick={run}>
        <Icon name="download" />{busy ? "Preparing…" : "Download"}
      </button>
      <ErrorBox error={error} />
    </>
  );
}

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

/** Many patients share a name; the age tells them apart. */
export const AgeField = ({ value, onChange }) => (
  <Field label="Age">{(props) => (
    <input {...props} type="number" min="0" max="120" value={value}
      placeholder="Any" onChange={(e) => onChange(e.target.value)} />
  )}</Field>
);

/** A password that can be shown, to find typing mistakes. */
export function PasswordInput(props) {
  const [shown, setShown] = useState(false);
  return (
    <span className="joined">
      <input {...props} type={shown ? "text" : "password"} />
      <button type="button" className="quiet" aria-pressed={shown}
        aria-controls={props.id} onClick={() => setShown(!shown)}>
        {shown ? "Hide" : "Show"}
      </button>
    </span>
  );
}

/** Choose the days to show; both can be left empty. value: {from, to} */
export function DateRange({ value, onChange }) {
  const field = (key, label, limits) => (
    <Field label={label}>{(props) => (
      <input {...props} {...limits} type="date" value={value[key]}
        onChange={(e) => onChange({ ...value, [key]: e.target.value })} />
    )}</Field>
  );
  return (
    <>
      {field("from", "From", { max: value.to || undefined })}
      {field("to", "To", { min: value.from || undefined })}
      {(value.from || value.to) && (
        <button type="button" className="quiet"
          onClick={() => onChange({ from: "", to: "" })}>All dates</button>
      )}
    </>
  );
}

/** columns: [title, function giving the content, optional "number", sort]
 *
 * sort is a name that the API can sort by, with the props sort ("-name" is
 * highest first) and onSort. In a table that already has all its rows, it is
 * a function giving the value to compare. */
export function Table({
  columns, rows, rowKey, empty = "Nothing found.", sort, onSort,
}) {
  const [own, setOwn] = useState("");
  if (!rows.length) return <Empty>{empty}</Empty>;
  const sorted = onSort ? sort : own;
  const by = sorted.replace("-", "");
  const chosen = columns.find(([title, , , value]) =>
    typeof value === "function" && title === by);
  const ordered = chosen
    ? sortRows(rows, chosen[3], sorted.startsWith("-")) : rows;
  const heading = ([title, , kind, value]) => {
    const key = typeof value === "function" ? title : value;
    const active = Boolean(key) && key === by;
    const down = sorted.startsWith("-");
    return (
      <th key={title} scope="col" className={kind}
        aria-sort={active ? (down ? "descending" : "ascending") : undefined}>
        {key ? (
          <button type="button" className="sort" onClick={() =>
            (onSort ?? setOwn)(active && !down ? `-${key}` : key)}>
            {title}<span aria-hidden="true">{active ? (down ? "↓" : "↑") : "↕"}</span>
          </button>
        ) : title}
      </th>
    );
  };
  return (
    // Focusable, so that a wide table can be scrolled with the keyboard.
    <div className="scroll" tabIndex={0} role="group" aria-label="Table">
      <table>
        <thead>
          <tr>{columns.map(heading)}</tr>
        </thead>
        <tbody>
          {ordered.map((row) => (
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
