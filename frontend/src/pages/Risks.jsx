import { useState } from "react";

import { get, post } from "../api.js";
import BodyMap from "../BodyMap.jsx";
import { ReasonsChart, RiskRing } from "../charts.jsx";
import {
  ErrorBox, Field, Level, Loaded, useAction, useApi,
} from "../components.jsx";
import {
  averageIn, comparedWithAverage, dayAndTime, percent, sentence,
} from "../format.js";
import { FollowUpForm } from "./FollowUps.jsx";

function ReviewForm({ estimate, onSaved, onCancel }) {
  const [comments, setComments] = useState("");
  const [helpful, setHelpful] = useState("");
  const { run, busy, error } = useAction(async (decision) => {
    if (decision === "Rejected" && !comments.trim()) {
      throw new Error("Please write why you reject this estimate.");
    }
    await post(`/risk-reviews/${estimate.result_id}`, {
      decision, comments: comments.trim() || null,
      explanation_helpful: helpful === "" ? null : helpful === "yes",
    });
    onSaved();
  });
  return (
    <form className="inset" onSubmit={(event) => event.preventDefault()}>
      <h4>Your review</h4>
      <Field label="Comment" hint="Required when you reject">{(props) => (
        <textarea {...props} rows="2" maxLength={2000} value={comments}
          onChange={(e) => setComments(e.target.value)} />
      )}</Field>
      <Field label="Were the reasons helpful?">{(props) => (
        <select {...props} value={helpful}
          onChange={(e) => setHelpful(e.target.value)}>
          <option value="">No answer</option>
          <option value="yes">Yes</option>
          <option value="no">No</option>
        </select>
      )}</Field>
      <ErrorBox error={error} />
      <div className="buttons">
        <button disabled={busy} onClick={() => run("Approved")}>Approve</button>
        <button disabled={busy} className="quiet"
          onClick={() => run("Rejected")}>Reject</button>
        <button className="quiet" onClick={onCancel}>Cancel</button>
      </div>
      <small>
        A review is final. It records your opinion of the estimate and does
        not add a diagnosis.
      </small>
    </form>
  );
}

function RiskCard({ patientId, estimate, me, onChange }) {
  const [reasons, setReasons] = useState(estimate.reasons);
  const [form, setForm] = useState(null);      // "review" or "follow-up"
  const [planned, setPlanned] = useState(false);
  const explain = useAction(async () => setReasons((await get(
    `/patients/${patientId}/risks/${estimate.risk}`)).reasons));
  const average = reasons && averageIn(reasons.explanation);
  // Low results need no review.
  const status = estimate.level === "Low" ? null : estimate.review_status;

  return (
    <article className={`card risk ${estimate.level.toLowerCase()}`} tabIndex={-1}
      id={`risk-${estimate.risk}`} aria-label={sentence(estimate.name)}>
      <header>
        <h3>{sentence(estimate.name)}</h3>
        <Level level={estimate.level} />
        {status && (
          <span className="status">
            {status === "Pending" ? "Waiting for review" : status}
          </span>
        )}
      </header>
      <div className="figure">
        <RiskRing risk={estimate.risk_percent} average={average} level={estimate.level} />
        {average && (
          <p>
            <strong>{sentence(comparedWithAverage(estimate.risk_percent, average))}</strong>
            <span className="muted">
              The mark on the ring shows the average, {percent(average)}.
            </span>
          </p>
        )}
      </div>
      {reasons ? <ReasonsChart reasons={reasons} /> : (
        <>
          <ErrorBox error={explain.error} />
          <button className="quiet" disabled={explain.busy}
            onClick={() => explain.run()}>
            {explain.busy ? "Working out the reasons…" : "Show the reasons"}
          </button>
        </>
      )}
      {estimate.review_comments && (
        <p className="note">Doctor's comment: {estimate.review_comments}</p>
      )}
      {planned && <p className="note" role="status">The follow-up was planned.</p>}
      {me.can_review_risks && estimate.result_id && !form && (
        <div className="buttons">
          {status === "Pending" && (
            <button onClick={() => setForm("review")}>Review</button>
          )}
          <button className="quiet" onClick={() => {
            setPlanned(false);
            setForm("follow-up");
          }}>Plan a follow-up</button>
        </div>
      )}
      {form === "review" && status === "Pending" && (
        <ReviewForm estimate={estimate} onCancel={() => setForm(null)}
          onSaved={() => {
            setForm(null);
            onChange();
          }} />
      )}
      {form === "follow-up" && (
        <FollowUpForm patientId={patientId} resultId={estimate.result_id}
          purpose={`Check risk of ${estimate.name}`}
          onCancel={() => setForm(null)}
          onSaved={() => {
            setForm(null);
            setPlanned(true);
          }} />
      )}
    </article>
  );
}

export default function Risks({ patientId, me }) {
  const risks = useApi(`/patients/${patientId}/risks`);
  return (
    <Loaded from={risks}>{(data) => {
      const groups = [
        ["Diseases this patient may have", data.diseases],
        ["After the latest hospital stay", data.readmission],
      ].filter(([, group]) => group);
      return (
        <>
          <p className="note">{data.note}</p>
          {!groups.length && (
            <p className="muted">
              There are no estimates. The patient may be under 18, have no
              usable BMI, or have all of these diseases recorded already.
            </p>
          )}
          {groups.map(([title, group]) => (
            <section key={title}>
              <h2>{title}</h2>
              <p className="muted">
                Estimated {dayAndTime(group.estimated_at)} by {group.model}.
                {group === data.diseases
                  && " Diseases already recorded are left out."}
              </p>
              {group === data.diseases && <BodyMap estimates={group.estimates} />}
              <div className="cards">
                {group.estimates.map((estimate) => (
                  <RiskCard key={estimate.risk} estimate={estimate} me={me}
                    patientId={patientId} onChange={risks.reload} />
                ))}
              </div>
            </section>
          ))}
        </>
      );
    }}</Loaded>
  );
}
