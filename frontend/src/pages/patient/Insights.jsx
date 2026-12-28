import { HundredPeople } from "../../charts.jsx";
import { Empty, Level, Loaded, useApi } from "../../components.jsx";
import { comparedWithAverage, day, percent, sentence } from "../../format.js";

const MEANING = {
  Low: "Your doctor does not see a raised risk at the moment.",
  Medium: "Your risk is somewhat higher than for many other people.",
  High: "Your risk is clearly higher than for most other people. Talk to your doctor about what to do.",
};

/** Estimates only appear here after a doctor has looked at them. */
export default function Insights() {
  const insights = useApi("/me/insights");
  return (
    <>
      <h1>Health insights</h1>
      <Loaded from={insights}>{(data) => (
        <>
          <p className="note">{data.note}</p>
          <h2>Your reviewed estimates</h2>
          {data.insights.length ? (
            <div className="cards">{data.insights.map((i) => (
              <article key={i.risk} className="card step">
                <header><h3>{sentence(i.name)}</h3><Level level={i.level} /></header>
                <p>{MEANING[i.level]}</p>
                {i.similar && <HundredPeople {...i} />}
                <small>
                  {i.changed_by_doctor
                    ? "Your doctor set this level instead of the computer's."
                    : `Your doctor agreed. The computer estimated ${percent(i.risk_percent)}, ${comparedWithAverage(i.risk_percent, i.average_percent)}.`}
                </small>
                <small>Estimated on {day(i.estimated_at)}</small>
              </article>
            ))}</div>
          ) : (
            <Empty>
              Nothing to show yet. An estimate appears here after your doctor has
              reviewed it.
            </Empty>
          )}
          <h2>Next steps from your doctor</h2>
          {data.steps.length ? (
            <ul className="list card">{data.steps.map((s) => (
              <li key={s.url + s.decided_at}>
                <strong>{s.action}</strong>
                <span>{day(s.decided_at)}</span>
                <span>
                  Dr. {s.doctor_name}, based on <a href={s.url} target="_blank"
                    rel="noreferrer">{s.source}</a>
                </span>
              </li>
            ))}</ul>
          ) : <Empty>Your doctor has not added a next step.</Empty>}
        </>
      )}</Loaded>
    </>
  );
}
