import { useState } from "react";

import {
  DateRange, Field, Loaded, Pager, Table, useApi,
} from "../components.jsx";
import { dayAndTime } from "../format.js";

const ACTIONS = {
  LOGIN: "Login", LOGOUT: "Logout", VIEW: "View", INSERT: "Add",
  UPDATE: "Change",
};

export default function AuditLog() {
  const [text, setText] = useState("");
  const [filters, setFilters] = useState(
    { username: "", action_type: "", from: "", to: "", page: 1 });
  const entries = useApi("/audit-log", { ...filters, page_size: 50 });
  return (
    <>
      <h1>Audit log</h1>
      <p className="muted">
        Who logged in, viewed a patient or changed something. Entries cannot
        be edited or deleted here.
      </p>
      <form className="filters" onSubmit={(event) => {
        event.preventDefault();
        setFilters({ ...filters, username: text.trim(), page: 1 });
      }}>
        <Field label="Username">{(props) => (
          <input {...props} type="search" maxLength={100} value={text}
            onChange={(e) => setText(e.target.value)} />
        )}</Field>
        <Field label="Action">{(props) => (
          <select {...props} value={filters.action_type}
            onChange={(e) => setFilters(
              { ...filters, action_type: e.target.value, page: 1 })}>
            <option value="">All</option>
            {Object.entries(ACTIONS).map(([key, name]) => (
              <option key={key} value={key}>{name}</option>
            ))}
          </select>
        )}</Field>
        <DateRange value={{ from: filters.from, to: filters.to }}
          onChange={(days) => setFilters({ ...filters, ...days, page: 1 })} />
        <button>Search</button>
      </form>
      <Loaded from={entries}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(e) => e.audit_id} columns={[
            ["Time", (e) => dayAndTime(e.action_timestamp)],
            ["Username", (e) => e.username],
            ["Role", (e) => e.user_role],
            ["Action", (e) => ACTIONS[e.action_type] ?? e.action_type],
            ["Description", (e) => e.action_description],
            ["Record", (e) => e.record_id && <code>{e.record_id}</code>],
            ["Result", (e) => (e.action_status === "Failed"
              ? "Refused" : e.action_status)],
          ]} />
          <Pager data={data} onPage={(page) => setFilters({ ...filters, page })} />
        </>
      )}</Loaded>
    </>
  );
}
