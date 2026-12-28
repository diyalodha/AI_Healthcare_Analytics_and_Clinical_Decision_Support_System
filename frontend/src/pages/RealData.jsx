import { useState } from "react";

import { Bars } from "../charts.jsx";
import { Field, Loaded, Tile, useApi } from "../components.jsx";
import { number, percent, sentence } from "../format.js";

const share = (part, whole) => 100 * part / whole;

/** The share of people with one disease in each group. */
function Shares({ caption, groups, disease }) {
  return (
    <Bars caption={caption} show={(value) => percent(value)}
      rows={groups.map((g) => ({
        key: g.group, name: g.group,
        parts: [{ value: share(g.cases[disease], g.people), tone: "main" }],
      }))} />
  );
}

/** All diseases by age at once; a stronger colour is a larger share. */
function AgeTable({ survey, names }) {
  const shares = Object.keys(names).map((disease) => ({
    disease, values: survey.by_age.map((g) => share(g.cases[disease], g.people)) }));
  return (
    <div className="scroll" tabIndex={0} role="group" aria-label="Diseases by age">
      <table className="heat">
        <thead><tr>
          <th scope="col">Has or had</th>
          {survey.by_age.map((g) => <th key={g.group} scope="col" className="number">{g.group}</th>)}
        </tr></thead>
        <tbody>{shares.map(({ disease, values }) => {
          const largest = Math.max(...values);
          return (
            <tr key={disease}>
              <th scope="row">{sentence(names[disease])}</th>
              {values.map((value, i) => (
                <td key={survey.by_age[i].group} className="number"
                  style={{ "--part": `${45 * value / largest}%` }}>
                  {percent(value)}
                </td>
              ))}
            </tr>
          );
        })}</tbody>
      </table>
    </div>
  );
}

function Data({ data: { survey, hospital, names } }) {
  const [disease, setDisease] = useState("diabetes");
  const name = names[disease];
  const top = survey.by_age.reduce((a, b) => (
    share(b.cases[disease], b.people) > share(a.cases[disease], a.people) ? b : a));
  const with2 = survey.number_of_diseases.slice(2).reduce((a, b) => a + b, 0);
  const others = Object.entries(survey.together[disease])
    .sort((a, b) => b[1] - a[1]);
  return (
    <>
      <p className="muted">
        The real people the models learned from, not the patients of this
        system. The survey shares describe those who took part; they are not
        weighted to represent a whole population. They show links, not causes.
      </p>
      <div className="tiles">
        <Tile name="People in the survey" icon="patients" value={survey.took_part}
          note={survey.name} />
        <Tile name="With complete answers" icon="reviews" tone="teal" value={survey.used}
          note={`${percent(share(survey.used, survey.took_part))}; nothing was filled in`} />
        <Tile name="With two or more diseases" icon="alert" tone="rose"
          value={percent(share(with2, survey.used))} note="Of the seven" />
        <Tile name="Real hospital stays" icon="bed" tone="violet" value={hospital.stays}
          note={`${percent(share(hospital.readmitted, hospital.stays))} back within 30 days`} />
      </div>

      <h2>Which age groups are most affected?</h2>
      <div className="filters">
        <Field label="Disease">{(props) => (
          <select {...props} value={disease} onChange={(e) => setDisease(e.target.value)}>
            {Object.entries(names).map(([key, text]) => (
              <option key={key} value={key}>{sentence(text)}</option>
            ))}
          </select>
        )}</Field>
      </div>
      <p>
        <strong>{sentence(name)}</strong> is most common at ages {top.group}:{" "}
        {percent(share(top.cases[disease], top.people))} of the people of that
        age, against {percent(share(survey.cases[disease], survey.used))} of all.
      </p>
      <div className="cards">
        <div className="stack">
          <div className="card">
            <Shares caption={`${sentence(name)} by age`} groups={survey.by_age} disease={disease} />
          </div>
          <div className="card">
            <Bars caption={`People with ${name} who also have`} show={(v) => percent(v)}
              rows={others.map(([key, people]) => ({ key, name: sentence(names[key]),
                parts: [{ value: share(people, survey.cases[disease]), tone: "main" }] }))} />
          </div>
        </div>
        <div className="stack">
          <div className="card">
            <Shares caption="By body mass index (BMI)" groups={survey.by_bmi} disease={disease} />
          </div>
          <div className="card">
            <Shares caption="By smoking" groups={survey.by_smoking} disease={disease} />
          </div>
          <div className="card">
            <Shares caption="By sex" groups={survey.by_sex} disease={disease} />
          </div>
        </div>
      </div>
      <h3>All seven diseases by age</h3>
      <AgeTable survey={survey} names={names} />
      <p className="muted">
        A stronger colour means a larger share within the row. A lower share
        among the oldest can also mean that people with the disease died
        earlier or could not take part.
      </p>

      <h2>Who comes back to hospital within 30 days?</h2>
      <div className="cards">
        {[["By earlier stays in the past year", "by_prior_stays"],
          ["By days in hospital", "by_days"]].map(([caption, key]) => (
          <div className="card" key={key}>
            <Bars caption={caption} show={(v) => percent(v)}
              rows={hospital[key].map((g) => ({ key: g.group, name: g.group,
                parts: [{ value: share(g.readmitted, g.stays), tone: "main" }] }))} />
          </div>
        ))}
      </div>
      <p className="muted">{hospital.name}: patients with diabetes.</p>

      <h2>Who is in the survey data?</h2>
      <div className="cards">
        <div className="card">
          <Bars caption="How many of the seven diseases people have"
            rows={survey.number_of_diseases.map((people, n) => ({ key: n, name: `${n}`,
              parts: [{ value: people, tone: "main" }] }))} />
        </div>
        <div className="card">
          <Bars caption="People left out because an answer was missing"
            rows={Object.entries(survey.missing).sort((a, b) => b[1] - a[1])
              .map(([key, people]) => ({ key, name: names[key] ? sentence(names[key]) : key,
                parts: [{ value: people, tone: "main" }] }))} />
          <small>
            {number(survey.took_part - survey.used)} people had at least one
            missing answer. They were left out, because a guessed answer would
            not be real data.
          </small>
        </div>
      </div>
    </>
  );
}

export default function RealData() {
  const data = useApi("/analytics/exploration");
  return <Loaded from={data}>{(found) => <Data data={found} />}</Loaded>;
}
