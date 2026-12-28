import { useState } from "react";
import { Link } from "react-router";

import { get, post } from "../api.js";
import BodyMap from "../BodyMap.jsx";
import { HundredPeople, ReasonsChart, RiskRing } from "../charts.jsx";
import {
  ErrorBox, Field, Level, Loaded, useAction, useApi,
} from "../components.jsx";
import { toast } from "../feedback.jsx";
import {
  averageIn, comparedWithAverage, dayAndTime, LEVELS, percent, sentence,
} from "../format.js";
import { FollowUpForm } from "./FollowUps.jsx";

function ReviewForm({ estimate, onSaved, onCancel }) {
  const [comments, setComments] = useState("");
  const [helpful, setHelpful] = useState("");
  const [level, setLevel] = useState(estimate.level);
  const changed = level !== estimate.level;
  const { run, busy, error } = useAction(async (decision) => {
    if (decision !== "Approved" && !comments.trim()) {
      throw new Error(decision === "Rejected"
        ? "Please write why you reject this estimate."
        : "Please write why you change the level.");
    }
    await post(`/risk-reviews/${estimate.result_id}`, {
      decision, comments: comments.trim() || null,
      level: decision === "Modified" ? level : null,
      explanation_helpful: helpful === "" ? null : helpful === "yes",
    });
    toast("Your review was saved.");
    onSaved();
  });
  return (
    <form className="inset" onSubmit={(event) => event.preventDefault()}>
      <h4>Your review</h4>
      <Field label="Level that you find right">{(props) => (
        <select {...props} value={level} onChange={(e) => setLevel(e.target.value)}>
          {LEVELS.map((name) => (
            <option key={name} value={name}>
              {name}{name === estimate.level ? " (as estimated)" : ""}
            </option>
          ))}
        </select>
      )}</Field>
      <Field label="Comment" hint="Required when you change the level or reject">{(props) => (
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
        {changed ? (
          <button disabled={busy} onClick={() => run("Modified")}>Save with my level</button>
        ) : (
          <button disabled={busy} onClick={() => run("Approved")}>Approve</button>
        )}
        <button disabled={busy} className="quiet"
          onClick={() => run("Rejected")}>Reject</button>
        <button className="quiet" onClick={onCancel}>Cancel</button>
      </div>
      <small>
        A review is final. It records your opinion of the estimate and does
        not add a diagnosis. If you approve or change the level, the patient can
        see the level, but not your comment.
      </small>
    </form>
  );
}

export function RiskCard({ patientId, estimate, me, onChange }) {
  const [reasons, setReasons] = useState(estimate.reasons);
  const [form, setForm] = useState(null);      // "review" or "follow-up"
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
            {status === "Pending" ? "Waiting for review"
              : status === "Modified" ? `Changed to ${estimate.doctor_level} by a doctor`
                : status}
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
      {estimate.similar && (
        <details>
          <summary>Show as 100 people</summary>
          <HundredPeople {...estimate} />
        </details>
      )}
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
      {me.can_review_risks && estimate.result_id && !form && (
        <div className="buttons">
          {status === "Pending" && (
            <button onClick={() => setForm("review")}>Review</button>
          )}
          <button className="quiet" onClick={() => setForm("follow-up")}>Plan a follow-up</button>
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
          onSaved={() => setForm(null)} />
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
          <p><Link to={`/decision-support?patient=${patientId}`}>Open in AI decision support, with next steps and history</Link></p>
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
