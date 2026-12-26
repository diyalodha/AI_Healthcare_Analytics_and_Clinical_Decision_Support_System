import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { Bars } from "../charts.jsx";
import {
  Empty, Field, Level, Loaded, Pulse, Table, Tile, useApi,
} from "../components.jsx";
import {
  comparedWithAverage, day, dayAndTime, greeting, number, percent, sentence,
} from "../format.js";
import { ResultsByRisk } from "./Analytics.jsx";
import { RISKS } from "./Reviews.jsx";

function FollowUpList({ from, own }) {
  return (
    <section>
      <h2>Upcoming follow-ups</h2>
      <Loaded from={from}>{(data) => (
        <Table rows={data.items} rowKey={(f) => f.followup_id}
          empty="No follow-ups are planned." columns={[
            ["Date", (f) => day(f.planned_date)],
            ["Patient", (f) => (
              <Link to={`/patients/${f.patient_id}?tab=follow-ups`}>{f.patient_name}</Link>
            )],
            ["Purpose", (f) => f.purpose],
            !own && ["Doctor", (f) => f.doctor_name],
          ].filter(Boolean)} />
      )}</Loaded>
    </section>
  );
}

function DoctorDashboard() {
  const waiting = useApi("/risk-reviews", { page_size: 5 });
  const patients = useApi("/patients", { page_size: 1 });
  const followUps = useApi("/follow-ups", { page_size: 5 });
  return (
    <>
      <Loaded from={waiting}>{(data) => {
        const inLevel = (level) => data.counts.filter((c) => c.level === level)
          .reduce((sum, c) => sum + c.count, 0);
        return (
          <>
            <div className="tiles">
              <Tile name="Waiting for your review" icon="reviews" value={data.total} to="/reviews" />
              <Tile name="Of these, High" icon="alert" tone="rose" value={inLevel("High")} to="/reviews?level=High" />
              {patients.data && <Tile name="Your patients" icon="patients" tone="teal" value={patients.data.total} to="/patients" />}
            </div>
            <div className="cards">
              <section className="card">
                <h2>Most notable results</h2>
                {data.items.length ? (
                  <ul className="list">{data.items.map((r) => (
                    <li key={r.result_id}>
                      <Link to={`/patients/${r.patient_id}`}>{r.patient_name}</Link>
                      <Level level={r.level} />
                      <span>
                        {sentence(r.name)}: {percent(r.risk_percent)}, {
                          comparedWithAverage(r.risk_percent, r.average_percent)}
                      </span>
                    </li>
                  ))}</ul>
                ) : <Empty>Nothing is waiting for a review.</Empty>}
                <Link to="/reviews">All results waiting for review</Link>
              </section>
              {data.counts.length > 0 && (
                <section className="card">
                  <ResultsByRisk caption="Waiting for your review, by risk"
                    counts={data.counts.map((c) => ({ ...c, name: RISKS[c.risk] }))} />
                </section>
              )}
            </div>
          </>
        );
      }}</Loaded>
      <FollowUpList from={followUps} own />
    </>
  );
}

function NurseDashboard() {
  const [text, setText] = useState("");
  const navigate = useNavigate();
  const totals = useApi("/analytics/totals");
  const followUps = useApi("/follow-ups", { page_size: 10 });
  return (
    <>
      <form className="filters" onSubmit={(event) => {
        event.preventDefault();
        navigate(`/patients?${new URLSearchParams({ search: text.trim() })}`);
      }}>
        <Field label="Find a patient by first or last name">{(props) => (
          <input {...props} type="search" value={text} required minLength={2}
            maxLength={100} placeholder="At least 2 letters"
            onChange={(e) => setText(e.target.value)} />
        )}</Field>
        <button>Search</button>
      </form>
      <FollowUpList from={followUps} />
      <h2>All patients</h2>
      <Loaded from={totals}>{(data) => (
        <>
          <div className="tiles">
            <Tile name="Patients" icon="patients" tone="teal" value={data.patients} to="/patients" />
            {followUps.data && (
              <Tile name="Upcoming follow-ups" icon="calendar" value={followUps.data.total} />
            )}
          </div>
          <section className="card">
            <ResultsByRisk caption="Medium and High results, by risk"
              counts={data.results.map(
                (r) => ({ ...r, count: r.waiting + r.reviewed }))} />
          </section>
        </>
      )}</Loaded>
    </>
  );
}

function AdminDashboard() {
  const summary = useApi("/users/summary");
  const recent = useApi("/audit-log", { page_size: 8 });
  return (
    <>
      <Loaded from={summary}>{(data) => (
        <>
          <div className="tiles">
            <Tile name="Active users" icon="users" tone="teal" value={data.active} to="/users" />
            <Tile name="Waiting for first login" icon="key" value={data.waiting_for_first_login} to="/users" />
            <Tile name="Locked for now" icon="lock" tone="amber" value={data.locked} to="/users" />
          </div>
          <div className="cards">
            <section className="card">
              <Bars caption="Users by role" rows={data.roles.map((r) => ({
                key: r.role, name: r.role,
                parts: [{ value: r.users, tone: "main" }],
              }))} />
            </section>
            <section className="card">
              <h2>Last 24 hours</h2>
              <dl className="facts">
                <div><dt>Logins</dt><dd>{number(data.logins)}</dd></div>
                <div><dt>Failed logins</dt><dd>{number(data.failed_logins)}</dd></div>
                <div><dt>Refused requests</dt><dd>{number(data.refused_requests)}</dd></div>
              </dl>
            </section>
          </div>
        </>
      )}</Loaded>
      <section>
        <h2>Latest activity</h2>
        <Loaded from={recent}>{(data) => (
          <Table rows={data.items} rowKey={(e) => e.audit_id} columns={[
            ["Time", (e) => dayAndTime(e.action_timestamp)],
            ["Username", (e) => e.username],
            ["Description", (e) => e.action_description],
            ["Result", (e) => (e.action_status === "Failed"
              ? "Refused" : e.action_status)],
          ]} />
        )}</Loaded>
        <Link to="/audit-log">Full audit log</Link>
      </section>
    </>
  );
}

export default function Dashboard({ me }) {
  return (
    <>
      <div className="hero">
        <h1>Dashboard</h1>
        <p>{greeting()}, {me.full_name}</p>
        <span>{day(new Date().toISOString())}</span>
        <Pulse />
      </div>
      {me.can_review_risks ? <DoctorDashboard />
        : me.can_view_patients ? <NurseDashboard /> : <AdminDashboard />}
    </>
  );
}
