import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { get, post } from "../../api.js";
import {
  Empty, ErrorBox, Field, Level, Loaded, Pager, Table, useAction, useApi,
} from "../../components.jsx";
import { toast } from "../../feedback.jsx";
import {
  age, day, dayAndTime, number, percent, sentence, sortRows,
} from "../../format.js";
import { RISKS } from "../Reviews.jsx";
import { RiskCard } from "../Risks.jsx";

function PatientPicker({ onChoose }) {
  const [text, setText] = useState("");
  const [found, setFound] = useState(null);
  const { run, busy, error } = useAction(async () => setFound(
    (await get("/patients", { search: text.trim(), page_size: 8 })).items));
  return (
    <section className="card">
      <form className="filters" onSubmit={(event) => {
        event.preventDefault();
        run();
      }}>
        <Field label="Find a patient by name">{(props) => (
          <input {...props} type="search" required minLength={2} maxLength={100}
            value={text} placeholder="At least 2 letters"
            onChange={(e) => setText(e.target.value)} />
        )}</Field>
        <button disabled={busy}>Search</button>
      </form>
      <ErrorBox error={error} />
      {found && !found.length && <Empty>No patients found.</Empty>}
      {found?.length > 0 && (
        <ul className="choose">{found.map((p) => (
          <li key={p.patient_id}>
            <button type="button" className="quiet" onClick={() => {
              setFound(null);
              setText("");
              onChoose(p.patient_id);
            }}>
              {p.first_name} {p.last_name}
              <small>{age(p.date_of_birth)} years, {p.city ?? p.gender}</small>
            </button>
          </li>
        ))}</ul>
      )}
    </section>
  );
}

/** What the models know about the patient. */
function Inputs({ patientId }) {
  const inputs = useApi(`/patients/${patientId}/what-if`);
  return (
    <section className="card">
      <h2>What the disease models use</h2>
      {[404, 503].includes(inputs.error?.status) ? (
        <Empty>{inputs.error.message}</Empty>
      ) : (
        <Loaded from={inputs}>{({ recorded: r }) => (
          <>
            <dl className="facts">
              <div><dt>Age</dt><dd>{r.age}</dd></div>
              <div><dt>BMI</dt><dd>{r.bmi.toFixed(1)}</dd></div>
              <div><dt>Smoking</dt><dd>{r.smoking}</dd></div>
              <div>
                <dt>Recorded diseases</dt>
                <dd>{r.recorded.map((key) => RISKS[key]).join(", ") || "None of the seven"}</dd>
              </div>
            </dl>
            <p className="muted">
              The models also use the patient's sex. They do not use lab results
              or vital signs, because the public data they learned from does
              not have them.
            </p>
            <Link to={`/patients/${patientId}?tab=what-if`}>Try other inputs in the what-if lab</Link>
          </>
        )}</Loaded>
      )}
    </section>
  );
}

/** Whether the models learned from enough people like the patient. */
function Familiarity({ patientId, risk }) {
  const found = useApi(`/patients/${patientId}/familiarity`);
  if ([404, 503].includes(found.error?.status)) return null;
  return (
    <section className="card">
      <h2>Does the model know patients like this?</h2>
      <Loaded from={found}>{(data) => {
        const same = data.same_diseases.find((d) => d.risk === risk);
        const unusual = Math.min(data.same_person, same?.people ?? Infinity) < data.few;
        const { expected, real } = data.tested_few;
        return (
          <>
            <p>
              <span className={unusual ? "tag outside" : "tag"}>
                {unusual ? "◆ Unusual patient" : "✓ Yes"}</span>
            </p>
            <dl className="facts">
              <div>
                <dt>Same age group, sex, smoking and {data.bmi}</dt>
                <dd>{number(data.same_person)} people</dd>
              </div>
              {same && (
                <div>
                  <dt>Aged {data.ages}, same diseases besides {same.name}</dt>
                  <dd>{number(same.people)} people</dd>
                </div>
              )}
            </dl>
            {unusual && (
              <p className="note">
                Be careful with this estimate. For people with fewer
                than {data.few} similar people, the models expected {number(expected)} cases
                in the test data, but there were {number(real)}.
              </p>
            )}
            <small>
              Out of {number(data.learned_from)} people that the disease models
              learned from. {data.note}
              {!same && " The readmission model learned from other data, so this does not cover it."}
            </small>
          </>
        );
      }}</Loaded>
    </section>
  );
}

const STATUS = { Pending: "Waiting", Approved: "Approved",
  Modified: "Changed", Rejected: "Rejected" };

/** All estimates of a patient; choosing one shows it in detail. */
function Estimates({ estimates, chosen, onChoose }) {
  return (
    <section className="card">
      <h2>Estimated risks</h2>
      <ul className="risk-list">{estimates.map((e) => (
        <li key={e.risk}>
          <button type="button" aria-pressed={e.risk === chosen}
            onClick={() => onChoose(e.risk)}>
            <span>{sentence(e.name)}</span>
            <Level level={e.level} />
            <span className="track" aria-hidden="true">
              <i className={e.level.toLowerCase()} style={{ width: `${e.risk_percent}%` }} />
            </span>
            <strong>{percent(e.risk_percent)}</strong>
            <small>{e.level === "Low" ? "No review needed" : STATUS[e.review_status]}</small>
          </button>
        </li>
      ))}</ul>
      <small>
        Each bar runs from 0 to 100%. The level compares the estimate with other
        people, so a small percentage can still be High for a rare disease.
      </small>
    </section>
  );
}

function Decide({ suggestion: s, path, onSaved }) {
  const [changing, setChanging] = useState(null);    // "Modified", "Rejected"
  const [text, setText] = useState("");
  const { run, busy, error } = useAction(async (decision) => {
    await post(`${path}/${s.key}`, { decision,
      action: decision === "Modified" ? text : null,
      comments: decision === "Rejected" ? text : null });
    toast("Your decision was saved.");
    onSaved();
  });
  if (!changing) {
    return (
      <>
        <ErrorBox error={error} />
        <div className="buttons">
          <button disabled={busy} aria-label={`Accept: ${s.action}`}
            onClick={() => run("Accepted")}>Accept</button>
          <button className="quiet" aria-label={`Change: ${s.action}`} onClick={() => {
            setText(s.action);
            setChanging("Modified");
          }}>Change</button>
          <button className="quiet" aria-label={`Reject: ${s.action}`} onClick={() => {
            setText("");
            setChanging("Rejected");
          }}>Reject</button>
        </div>
      </>
    );
  }
  return (
    <form onSubmit={(event) => {
      event.preventDefault();
      run(changing);
    }}>
      <Field label={changing === "Modified" ? "What you will do instead"
        : "Why it does not fit"}>{(props) => (
        <textarea {...props} rows="3" required maxLength={2000} value={text}
          onChange={(e) => setText(e.target.value)} />
      )}</Field>
      <ErrorBox error={error} />
      <div className="buttons">
        <button disabled={busy}>Save</button>
        <button type="button" className="quiet" onClick={() => setChanging(null)}>Back</button>
      </div>
    </form>
  );
}

/** Steps from published guidelines; a doctor decides on each. */
function Suggestions({ patientId, me, turn }) {
  const path = `/patients/${patientId}/suggestions`;
  // A review can change which steps fit, so they load again after one.
  const suggestions = useApi(path, {}, turn);
  return (
    <section>
      <h2>Next steps from published guidelines</h2>
      <p className="muted">
        Fixed rules that compare the record and the Medium and High estimates
        with official guidelines. They are not written by the AI models, and
        they only count once a doctor accepts them. The patient sees accepted
        steps.
      </p>
      <Loaded from={suggestions}>{(found) => (found.length ? (
        <div className="cards">{found.map((s) => (
          <article key={s.key} className="card step">
            <header><span className="tag">{s.kind}</span>
              {s.status !== "Open" && <strong>{STATUS[s.status] ?? s.status} by {s.doctor_name}, {day(s.decided_at)}</strong>}
            </header>
            <p className={s.doctor_action ? "replaced" : undefined}>{s.action}</p>
            {s.doctor_action && <p><strong>Instead: </strong>{s.doctor_action}</p>}
            {s.comments && <p className="note">Doctor's comment: {s.comments}</p>}
            <small>Why: {s.reason}</small>
            <small>Source: <a href={s.url} target="_blank" rel="noreferrer">{s.source}</a></small>
            {s.status === "Open" && me.can_review_risks && (
              <Decide suggestion={s} path={path} onSaved={suggestions.reload} />
            )}
          </article>
        ))}</div>
      ) : <Empty>No guideline step fits this patient's record and estimates.</Empty>)}</Loaded>
    </section>
  );
}

function PredictionHistory({ patientId, name }) {
  const runs = useApi(`/patients/${patientId}/prediction-history`);
  return (
    <section>
      <h2>Prediction history</h2>
      <Loaded from={runs}>{(data) => {
        const rows = data.map((run) => ({ ...run,
          found: run.estimates.find((e) => e.name === name) }))
          .filter((run) => run.found);
        return (
          <Table rows={rows} rowKey={(r) => r.model + r.estimated_at}
            empty="No earlier estimates." columns={[
              ["Made on", (r) => dayAndTime(r.estimated_at)],
              ["Model", (r) => r.model],
              [sentence(name), (r) => percent(r.found.risk_percent), "number"],
              ["Level", (r) => <Level level={r.found.level} />],
              ["Status", (r) => (r.is_current ? "In use" : "Replaced by a newer run")],
            ]} />
        );
      }}</Loaded>
    </section>
  );
}

function FeedbackHistory({ turn }) {
  const [page, setPage] = useState(1);
  const history = useApi("/risk-feedback", { page, page_size: 10 }, turn);
  return (
    <section>
      <h2>Your feedback history</h2>
      <Loaded from={history}>{(data) => (
        <>
          <Table rows={data.items} rowKey={(r) => r.reviewed_at + r.patient_id + r.name}
            empty="You have not reviewed a result yet." columns={[
              ["Date", (r) => dayAndTime(r.reviewed_at)],
              ["Patient", (r) => (
                <Link to={`/decision-support?patient=${r.patient_id}`}>{r.patient_name}</Link>
              )],
              ["Estimate", (r) => r.result],
              ["Decision", (r) => (r.doctor_level ? `Changed to ${r.doctor_level}` : r.decision)],
              ["Comment", (r) => r.comments],
            ]} />
          <Pager data={data} onPage={setPage} />
        </>
      )}</Loaded>
    </section>
  );
}

const NOTABLE = { High: 0, Medium: 1, Low: 2 };

function Workplace({ patientId, me, risk, onRisk, turn, onReviewed }) {
  const patient = useApi(`/patients/${patientId}`);
  const risks = useApi(`/patients/${patientId}/risks`, {}, turn);
  return (
    <>
      <Loaded from={patient}>{(p) => (
        <h2>
          <Link to={`/patients/${patientId}`}>{p.first_name} {p.last_name}</Link>
          , {age(p.date_of_birth)} years, {p.gender}
        </h2>
      )}</Loaded>
      <Loaded from={risks}>{(data) => {
        const groups = [data.diseases, data.readmission].filter(Boolean);
        const estimates = sortRows(groups.flatMap((g) => g.estimates),
          (e) => NOTABLE[e.level]);
        if (!estimates.length) {
          return (
            <Empty>
              There are no estimates. The patient may be under 18, have no usable
              BMI, or have all of these diseases recorded already.
            </Empty>
          );
        }
        const shown = estimates.find((e) => e.risk === risk) ?? estimates[0];
        const group = groups.find((g) => g.estimates.includes(shown));
        return (
          <>
            <p className="note">{data.note}</p>
            <div className="cards">
              <div className="stack">
                <Estimates estimates={estimates} chosen={shown.risk} onChoose={onRisk} />
                <Inputs patientId={patientId} />
                <Familiarity patientId={patientId} risk={shown.risk} />
              </div>
              <div>
                <RiskCard key={shown.risk + shown.review_status} estimate={shown} me={me}
                  patientId={patientId} onChange={onReviewed} />
                <small className="muted">
                  Estimated {dayAndTime(group.estimated_at)} by {group.model}. The
                  models give no confidence for one patient; how well they work in
                  general is under <Link to="/analytics">Analytics</Link>.
                </small>
              </div>
            </div>
            <Suggestions patientId={patientId} me={me} turn={turn} />
            <PredictionHistory patientId={patientId} name={shown.name} />
          </>
        );
      }}</Loaded>
    </>
  );
}

/** The most notable results that wait, to start with one click. */
function StartHere({ onChoose, turn }) {
  const waiting = useApi("/risk-reviews", { page_size: 6 }, turn);
  return (
    <section className="card">
      <h2>Start with the most notable results</h2>
      <Loaded from={waiting}>{({ items }) => (items.length ? (
        <ul className="choose">{items.map((r) => (
          <li key={r.result_id}>
            <button type="button" className="quiet"
              onClick={() => onChoose(r.patient_id, r.risk)}>
              {r.patient_name}
              <small>{sentence(r.name)}, {percent(r.risk_percent)}, {r.level}</small>
            </button>
          </li>
        ))}</ul>
      ) : <Empty>Nothing is waiting for a review.</Empty>)}</Loaded>
    </section>
  );
}

/** Estimates, reasons, review, next steps and history on one page. */
export default function DecisionSupport({ me }) {
  const [query, setQuery] = useSearchParams();
  const [turn, setTurn] = useState(0);
  const patient = query.get("patient");
  const choose = (id, risk) => setQuery({ patient: id, ...(risk && { risk }) });
  return (
    <>
      <h1>AI decision support</h1>
      <p className="muted">
        What the trained models estimate for one patient, why, and what you
        decide about it.
      </p>
      <PatientPicker onChoose={choose} />
      {patient ? (
        <Workplace key={patient} patientId={patient} me={me} risk={query.get("risk")}
          turn={turn} onRisk={(risk) => choose(patient, risk)}
          onReviewed={() => setTurn(turn + 1)} />
      ) : me.can_review_risks && <StartHere onChoose={choose} turn={turn} />}
      {me.can_review_risks && <FeedbackHistory turn={turn} />}
    </>
  );
}
