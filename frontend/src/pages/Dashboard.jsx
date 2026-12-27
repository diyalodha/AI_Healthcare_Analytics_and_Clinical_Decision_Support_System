import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { AreaChart, Bars, Columns } from "../charts.jsx";
import {
  Empty, Field, Level, Loaded, PageHead, Table, Tile, useApi,
} from "../components.jsx";
import {
  changeIn, comparedWithAverage, day, dayAndTime, greeting, number, percent,
  sentence, today,
} from "../format.js";
import { ResultsByRisk } from "./Analytics.jsx";
import { NextVisits } from "./Appointments.jsx";
import { RISKS } from "./Reviews.jsx";

function FollowUpList({ from, own, title = "Upcoming follow-ups" }) {
  return (
    <section>
      <h2>{title}</h2>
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

/** Only there if a planned date has passed. */
function OverdueFollowUps({ own }) {
  const overdue = useApi("/follow-ups", { overdue: true, page_size: 10 });
  return overdue.data?.total > 0 && (
    <FollowUpList from={overdue} own={own} title="Follow-ups whose date has passed" />
  );
}

function DoctorDashboard({ me }) {
  const waiting = useApi("/risk-reviews", { page_size: 5 });
  const patients = useApi("/patients", { page_size: 1 });
  const followUps = useApi("/follow-ups", { page_size: 5 });
  const visits = useApi("/appointments",
    { from: today(), to: today(), status: "Scheduled", page_size: 1 });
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
              {visits.data && <Tile name="Visits today" icon="calendar" tone="violet" value={visits.data.total} to="/appointments" />}
            </div>
            <div className="cards">
              <section className="card">
                <h2>Most notable results</h2>
                {data.items.length ? (
                  <ul className="list">{data.items.map((r) => (
                    <li key={r.result_id}>
                      <Link to={`/decision-support?patient=${r.patient_id}&risk=${r.risk}`}>{r.patient_name}</Link>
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
              <div className="stack">
                <NextVisits me={me} onlyToday />
                {data.counts.length > 0 && (
                  <section className="card">
                    <ResultsByRisk caption="Waiting for your review, by risk"
                      counts={data.counts.map((c) => ({ ...c, name: RISKS[c.risk] }))} />
                  </section>
                )}
              </div>
            </div>
          </>
        );
      }}</Loaded>
      <OverdueFollowUps own />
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
      <OverdueFollowUps />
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

function HospitalOverview() {
  const overview = useApi("/overview");
  return (
    <Loaded from={overview}>{(data) => {
      const admissions = data.days.reduce((sum, d) => sum + d.admissions, 0);
      const { beds } = data;
      return (
        <>
          <div className="tiles five">
            <Tile name="Total patients" icon="patients" value={data.patients} note="On record" />
            <Tile name="Admissions, 30 days" icon="admission" tone="teal"
              value={admissions} change={changeIn(admissions, data.previous)}
              note="against the 30 days before" to="/analytics?view=hospital" />
            <Tile name="Available doctors" icon="doctors" tone="violet"
              value={data.doctors_available} to="/doctors"
              note={`of ${number(data.doctors)} doctors`} />
            <Tile name="Bed occupancy" icon="bed" tone="amber"
              value={beds?.total ? percent(100 * beds.occupied / beds.total) : "–"}
              note={beds ? `${number(beds.occupied)} of ${number(beds.total)} beds`
                : "Run backend.setup_portals to see it"} />
            <Tile name="Appointments today" icon="calendar" tone="rose"
              value={data.appointments_today ?? "–"} note="Booked in this system" />
          </div>
          {admissions > 0 && (
            <>
              <div className="cards wide-first">
                <section className="card">
                  <AreaChart caption="Patient admissions, 30 days" unit="admissions"
                    days={data.days.map((d) => ({ day: d.day, value: d.admissions }))} />
                </section>
                <section className="card">
                  <Columns caption="Types of admission" rows={data.types} />
                </section>
              </div>
              <section className="card">
                <Bars caption="Departments with the most admissions, 30 days"
                  rows={data.departments.slice(0, 8).map((d) => ({
                    key: d.name, name: d.name,
                    parts: [{ value: d.count, tone: "main" }],
                  }))} />
                <small>
                  The records end on {day(data.admissions_until)}, so “30 days”
                  means the 30 days up to then.
                </small>
              </section>
            </>
          )}
        </>
      );
    }}</Loaded>
  );
}

function AdminDashboard() {
  const summary = useApi("/users/summary");
  const recent = useApi("/audit-log", { page_size: 8 });
  return (
    <>
      <HospitalOverview />
      <h2>Users and security</h2>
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
  const [title, about, Content] = me.can_review_risks
    ? ["Doctor dashboard", "Here is what waits for you.", DoctorDashboard]
    : me.can_view_patients
      ? ["Nurse dashboard", "Find a patient or see who comes next.", NurseDashboard]
      : ["Hospital dashboard", "Here is your hospital at a glance.", AdminDashboard];
  return (
    <>
      <PageHead title={title}>{greeting()}, {me.full_name}. {about}</PageHead>
      <Content me={me} />
    </>
  );
}
