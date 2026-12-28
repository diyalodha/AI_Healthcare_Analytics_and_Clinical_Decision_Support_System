// Turns values from the API into text. Tested in format.test.js.

export const LEVELS = ["Low", "Medium", "High"];

const FEATURES = {
  Hypertension: "High blood pressure", HeartDisease: "Coronary heart disease",
  Stroke: "Stroke", Diabetes: "Diabetes", COPD: "COPD", Asthma: "Asthma",
  KidneyDisease: "Chronic kidney disease", DaysInHospital: "Days in hospital",
  PriorInpatient: "Earlier hospital stays", Emergency: "Type of admission",
};
// Smaller effects are not mentioned in the explanation.
const SMALLEST_EFFECT = 0.05;

export const sentence = (text) =>
  text ? text[0].toUpperCase() + text.slice(1) : "";

export const number = (value) => value.toLocaleString("en-IN");

export const percent = (value, digits = 1) => `${value.toFixed(digits)}%`;

export function day(value) {
  if (!value) return "";
  // A date without a time must not move to another day in this time zone.
  const date = new Date(value.length === 10 ? `${value}T00:00` : value);
  return date.toLocaleDateString("en-GB",
    { day: "numeric", month: "short", year: "numeric" });
}

/** "Jun 2026" */
export const monthName = (value) => day(value).split(" ").slice(1).join(" ");

export function dayAndTime(value) {
  if (!value) return "";
  const time = new Date(value).toLocaleTimeString("en-GB",
    { hour: "2-digit", minute: "2-digit" });
  return `${day(value)}, ${time}`;
}

/** Today as the API writes it, in this computer's time zone. */
export function today(now = new Date()) {
  const two = (value) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

export function age(born, today = new Date()) {
  const [year, month, date] = born.split("-").map(Number);
  const before = today.getMonth() + 1 < month
    || (today.getMonth() + 1 === month && today.getDate() < date);
  return today.getFullYear() - year - (before ? 1 : 0);
}

/** Records with all the wanted numbers as {time, values}, oldest first. */
export function series(items, timeKey, keys) {
  return items
    .filter((r) => keys.every((key) => typeof r[key] === "number"))
    .map((r) => ({ time: r[timeKey], values: keys.map((key) => r[key]) }))
    .sort((a, b) => a.time.localeCompare(b.time));
}

/** Admissions for each value of a key as [value, sum], most first. */
export function sumBy(rows, key) {
  const sums = new Map();
  for (const row of rows) {
    sums.set(row[key], (sums.get(row[key]) ?? 0) + row.admissions);
  }
  return [...sums].sort((a, b) => b[1] - a[1]);
}

/** Lab counts added up for each value of a key, in order of that value. */
export function addUp(counts, key) {
  const sums = new Map();
  for (const row of counts) {
    const sum = sums.get(row[key])
      ?? { [key]: row[key], results: 0, below: 0, above: 0 };
    for (const part of ["results", "below", "above"]) sum[part] += row[part];
    sums.set(row[key], sum);
  }
  return sortRows([...sums.values()], (row) => row[key]);
}

/** Leaves out the month in which the records end, and later months. */
export const fullMonths = (months, latest) =>
  months.filter((m) => m.month.slice(0, 7) < (latest ?? "").slice(0, 7));

/** Rows in order of a value; rows without one always come last. */
export function sortRows(rows, value, down) {
  const missing = (v) => v === null || v === undefined || v === "";
  return [...rows].sort((a, b) => {
    const [x, y] = [value(a), value(b)];
    if (missing(x) || missing(y)) return missing(x) - missing(y);
    const order = typeof x === "number" ? x - y
      : String(x).localeCompare(String(y));
    return down ? -order : order;
  });
}

/** Where a lab result lies: "Below" or "Above" its normal range, or "". */
export function outsideRange({
  numeric_result_value: value, reference_min_value: low,
  reference_max_value: high,
}) {
  if (typeof value !== "number") return "";
  if (typeof low === "number" && value < low) return "Below";
  return typeof high === "number" && value > high ? "Above" : "";
}

// Adults at rest. Blood sugar is left out, because its normal range depends
// on whether the person has eaten, which is not recorded.
export const VITALS = {
  source: "https://medlineplus.gov/ency/article/002341.htm",
  oxygenSource: "https://medlineplus.gov/lab-tests/pulse-oximetry/",
  ranges: {
    blood_pressure_systolic: [90, 120], blood_pressure_diastolic: [60, 80],
    heart_rate_bpm: [60, 100], respiratory_rate: [12, 18],
    temperature_c: [36.5, 37.3], oxygen_saturation: [95, 100],
  },
};

/** "Normal", "Above", "Below" or "Outside" (both); "" if not known. "Check"
 * if the lower blood pressure is not below the upper one, which cannot be. */
export function vitalNote(record, keys) {
  const notes = keys.map((key) => {
    const range = VITALS.ranges[key];
    if (!range || typeof record[key] !== "number") return "";
    if (record[key] < range[0]) return "Below";
    return record[key] > range[1] ? "Above" : "Normal";
  });
  if (notes.includes("")) return "";
  if (keys.includes("blood_pressure_diastolic")
    && record.blood_pressure_diastolic >= record.blood_pressure_systolic) return "Check";
  const outside = new Set(notes.filter((note) => note !== "Normal"));
  if (!outside.size) return "Normal";
  return outside.size === 1 ? [...outside][0] : "Outside";
}

/** What happened to people with a similar estimate, as 100 people. */
export function asHundred(risk, name, similar) {
  const { from_percent: from, to_percent: to } = similar;
  const count = Math.round(100 * similar.had_it / similar.people);
  const what = risk === "readmission"
    ? "were back in hospital within 30 days" : `had ${name}`;
  let range = `${from}% to ${to}%`;
  if (!from) range = `below ${to}%`;
  if (to === null) range = `${from}% or more`;
  return { count, range,
    text: `${count || "Fewer than 1"} of 100 people with a similar estimate ${what}.` };
}

/** The newest result of each test, those outside their range first. */
export function latestTests(results) {
  const newest = new Map();
  for (const r of results) {
    if (typeof r.numeric_result_value !== "number") continue;
    const old = newest.get(r.test_name);
    if (!old || r.test_date > old.test_date) newest.set(r.test_name, r);
  }
  return [...newest.values()].sort((a, b) =>
    Boolean(outsideRange(b)) - Boolean(outsideRange(a))
      || a.test_name.localeCompare(b.test_name));
}

/** The day after a number of days, both as "2026-12-27". */
export function plusDays(from, days) {
  const [year, month, date] = from.slice(0, 10).split("-").map(Number);
  return today(new Date(year, month - 1, date + days));
}

/** Medicines whose planned days are not over, from active prescriptions. */
export const currentMedicines = (prescriptions, now = today()) =>
  prescriptions.filter((p) => p.prescription_status === "Active")
    .flatMap((p) => p.medications.map((m) => ({
      ...m, key: `${p.prescription_id}-${m.medication_id}`,
      doctor_name: p.doctor_name, disease_name: p.disease_name,
      last_day: plusDays(p.prescription_date, m.duration_days - 1) })))
    .filter((m) => m.last_day >= now)
    .sort((a, b) => a.last_day.localeCompare(b.last_day));

/** "a, b and c" */
export const listing = (words) => (words.length < 2 ? words.join("")
  : `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`);

const VITAL_NAMES = [
  ["blood pressure", ["blood_pressure_systolic", "blood_pressure_diastolic"]],
  ["heart rate", ["heart_rate_bpm"]], ["oxygen", ["oxygen_saturation"]],
  ["temperature", ["temperature_c"]], ["breathing rate", ["respiratory_rate"]],
];

/**
 * A record in a few plain sentences, as [topic, text].
 *
 * Fixed rules only repeat what is recorded; nothing is guessed. estimates:
 * {name, level, risk_percent, reasons} that this reader may see.
 */
export function summarise({
  patient: p, allergies, diagnoses, prescriptions, vitals, results,
  followUps, estimates, now = today(),
}) {
  const [year, month, date] = now.split("-").map(Number);
  const years = age(p.date_of_birth, new Date(year, month - 1, date));
  const names = (status) => [...new Set(diagnoses.filter((d) =>
    d.diagnosis_status === status).map((d) => d.disease_name))];
  const lines = [["Patient", [
    `${years} years old`, p.gender?.toLowerCase(),
    typeof p.bmi === "number" && `BMI ${p.bmi}`,
    p.smoking_status && `smoking: ${p.smoking_status.toLowerCase()}`,
  ].filter(Boolean).join(", ") + "."]];

  const diseases = [["Confirmed", "Confirmed"], ["Under Evaluation", "Being checked"],
    ["Resolved", "Resolved"]].map(([status, word]) => [word, names(status)])
    .filter(([, found]) => found.length)
    .map(([word, found]) => `${word}: ${listing(found)}.`);
  lines.push(["Diagnoses", diseases.join(" ") || "None are recorded."]);
  lines.push(["Allergies", allergies.length ? `${listing(allergies.map((a) =>
    `${a.name} (${a.severity.toLowerCase()})`))}.` : "None are recorded."]);

  const medicines = [...new Set(currentMedicines(prescriptions, now)
    .map((m) => m.medication_name))];
  lines.push(["Medicines", medicines.length ? `Now taking ${listing(medicines)}.`
    : "No prescribed medicine is planned for today."]);

  const [latest] = vitals;
  if (latest) {
    // The normal ranges are for adults.
    const notes = years < 18 ? [] : VITAL_NAMES.map(([name, keys]) =>
      [name, vitalNote(latest, keys)]).filter(([, note]) => note && note !== "Normal")
      .map(([name, note]) => (note === "Check" ? `${name} needs checking`
        : `${name} ${note === "Outside" ? "outside" : note.toLowerCase()} the normal range`));
    lines.push(["Vital signs", `On ${day(latest.recorded_datetime)}: ${
      years < 18 ? "recorded; the normal ranges here are for adults only"
        : listing(notes) || "nothing outside the normal ranges"}.`]);
  }
  const outside = latestTests(results).filter(outsideRange);
  if (results.length) {
    lines.push(["Lab", outside.length ? `Latest result outside its range: ${listing(
      outside.map((r) => `${r.test_name} (${outsideRange(r).toLowerCase()})`))}.`
      : "No latest result is outside its range."]);
  }

  const high = estimates.filter((e) => e.level === "High");
  const notable = high.length ? high : estimates.filter((e) => e.level === "Medium");
  if (notable.length) {
    lines.push([`${notable[0].level} estimates`, notable.map((e) => {
      const why = (e.reasons ? reasonList(e.reasons) : [])
        .filter((r) => r.effect > 0).slice(0, 3).map((r) => r.label);
      const size = typeof e.risk_percent === "number"
        ? ` ${percent(e.risk_percent)}` : ", set by the doctor";
      return `${sentence(e.name)}${size}${
        why.length ? `, raised most by: ${listing(why)}` : ""}.`;
    }).join(" ")]);
  }
  const next = followUps.filter((f) => f.status === "Scheduled")
    .sort((a, b) => a.planned_date.localeCompare(b.planned_date))[0];
  lines.push(["Next step", next
    ? `${next.purpose || "Follow-up"}, planned for ${day(next.planned_date)}.`
    : "No follow-up is planned."]);
  return lines;
}

/** Rows as a file for spreadsheet programs, without internal numbers. */
export function toCsv(rows) {
  if (!rows.length) return "";
  const keys = Object.keys(rows[0]).filter((key) => !key.endsWith("_id"));
  const text = (value) => {
    if (value === null || value === undefined) return "";
    if (typeof value === "number") return String(value);
    let words = Array.isArray(value)
      ? value.map((one) => Object.entries(one)
        .filter(([key]) => !key.endsWith("_id"))
        .map(([, part]) => part).join(" ")).join("; ")
      : String(value);
    // A spreadsheet would run a text that starts like this as a formula.
    if (/^[=+\-@\t\r]/.test(words)) words = `'${words}`;
    return /[",\r\n]/.test(words) ? `"${words.replaceAll('"', '""')}"` : words;
  };
  return [keys.map((key) => sentence(key.replaceAll("_", " "))),
    ...rows.map((row) => keys.map((key) => text(row[key])))]
    .map((line) => line.join(",")).join("\r\n");
}

/** Change in percent, or undefined if there is nothing to compare with. */
export const changeIn = (now, before) =>
  before ? 100 * (now - before) / before : undefined;

/** A round number at or above the largest value, for the top of an axis. */
export function axisTop(largest) {
  if (largest <= 0) return 1;
  const size = 10 ** Math.floor(Math.log10(largest));
  // Half of the axis is labelled as well, and half of 3 is not a whole number.
  return size * [1, 2, 3, 4, 6, 8, 10].find((step) =>
    largest <= step * size && (step !== 3 || size > 1));
}

export function greeting(hour = new Date().getHours()) {
  if (hour < 12) return "Good morning";
  return hour < 17 ? "Good afternoon" : "Good evening";
}

/** "2.4 times the average", or below it. */
export function comparedWithAverage(risk, average) {
  const times = risk / average;
  if (times >= 1.05) return `${times.toFixed(1)} times the average`;
  return times > 0.95 ? "about average" : "below average";
}

export function averageIn(explanation) {
  const found = /training data is ([\d.]+)%/.exec(explanation);
  return found ? Number(found[1]) : null;
}

/**
 * The reasons for one estimate, strongest first, for the chart.
 *
 * The explanation lists the same inputs in words ("age 80 or older"), in the
 * same order, split into those that raise and lower the risk.
 */
export function reasonList({ explanation, contributions }) {
  const parts = /Raises the risk: (.*)\. Lowers the risk: (.*)\.$/
    .exec(explanation);
  const words = (text) => (!text || text === "none" ? [] : text.split("; "));
  const up = words(parts?.[1]);
  const down = words(parts?.[2]);
  const shown = Object.entries(contributions)
    .filter(([, effect]) => Math.abs(effect) >= SMALLEST_EFFECT)
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  const matches = shown.filter(([, e]) => e > 0).length === up.length
    && shown.filter(([, e]) => e < 0).length === down.length;
  return shown.map(([feature, effect]) => ({
    feature,
    effect,
    label: sentence(matches ? (effect > 0 ? up : down).shift()
      : FEATURES[feature] ?? feature),
    // Effects are logarithms of odds, so this is how the odds change.
    odds: Math.exp(effect),
  }));
}
