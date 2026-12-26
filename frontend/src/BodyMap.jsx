import { Level } from "./components.jsx";
import { LEVELS, percent, sentence } from "./format.js";

/** Which disease belongs to which part of the drawing. */
const ORGANS = {
  stroke: "brain", heart_disease: "heart", hypertension: "vessels",
  copd: "lungs", asthma: "lungs", kidney_disease: "kidneys",
  diabetes: "pancreas",
};
const SHAPES = {
  vessels: "M100 92v150M100 112 62 128 48 206M100 112l38 16 14 78M100 242 82 268 78 372M100 242l18 26 4 104",
  brain: "M100 22c-14 0-20 8-20 17s7 15 20 15 20-6 20-15-6-17-20-17z",
  lungs: "M92 108c-14 4-22 22-21 46 8 5 16 3 21-3zM108 108c14 4 22 22 21 46-8 5-16 3-21-3z",
  heart: "M104 152c-9-7-13-12-11-18 2-5 8-5 11 0 3-5 10-5 12 0 2 6-4 11-12 18z",
  pancreas: "M80 184c8-8 18-2 26-5s12-3 15 1c-3 8-11 7-18 8s-16 5-23-4z",
  kidneys: "M80 200c-7 0-9 7-8 13s6 9 10 6 1-6 1-9 2-10-3-10zM120 200c7 0 9 7 8 13s-6 9-10 6-1-6-1-9-2-10 3-10z",
};

/** The disease estimates on a drawing of the body; a click opens the card. */
export default function BodyMap({ estimates }) {
  // The lungs stand for two diseases and show the higher level.
  const levelOf = (organ) => LEVELS.findLast((level) => estimates.some(
    (e) => ORGANS[e.risk] === organ && e.level === level));
  const open = (risk) => {
    const card = document.getElementById(`risk-${risk}`);
    card?.scrollIntoView({ block: "center" });
    card?.focus({ preventScroll: true });
  };
  return (
    <section className="card body-map">
      <svg viewBox="0 0 200 400" aria-hidden="true">
        <g className="figure-shape">
          <circle cx="100" cy="42" r="29" />
          <path d="M90 66h20v18c22 4 44 10 48 30l12 92c1 10-13 12-15 3l-17-72-4 100 6 128c0 12-22 12-24 1l-14-106h-4l-14 106c-2 11-24 11-24-1l6-128-4-100-17 72c-2 9-16 7-15-3l12-92c4-20 26-26 48-30z" />
        </g>
        {Object.entries(SHAPES).map(([organ, path]) => (
          <path key={organ} d={path}
            className={`organ ${organ} ${levelOf(organ)?.toLowerCase() ?? "none"}`} />
        ))}
      </svg>
      <div>
        <h3>Where the risks are</h3>
        <p className="muted">
          Choose a disease to see its reasons. Grey parts have no estimate,
          for example because the disease is already recorded.
        </p>
        <ul className="organ-list">
          {estimates.map((e) => (
            <li key={e.risk}>
              <button type="button" onClick={() => open(e.risk)}>
                <span>{sentence(e.name)}</span>
                <Level level={e.level} />
                <span className="number">{percent(e.risk_percent)}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
