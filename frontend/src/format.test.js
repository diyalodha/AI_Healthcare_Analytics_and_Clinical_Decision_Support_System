import assert from "node:assert/strict";
import test from "node:test";

import {
  asHundred,
  addUp, age, averageIn, axisTop, changeIn, comparedWithAverage,
  currentMedicines, day, fullMonths, latestTests, plusDays, toCsv, today,
  vitalNote,
  greeting, listing, monthName, summarise, reasonList, series, outsideRange, sortRows, sumBy,
} from "./format.js";

const explanation = "Estimated risk of COPD: 31.2%. The average in the "
  + "training data is 7.6%. Raises the risk: current smoker; BMI 45.7. "
  + "Lowers the risk: no asthma recorded.";

test("reasons use the words of the explanation, strongest first", () => {
  const list = reasonList({
    explanation,
    contributions: { Asthma: -0.3, Smoking: 1.1, BMI: 0.2, Sex: 0.01 },
  });
  assert.deepEqual(list.map((r) => r.label),
    ["Current smoker", "No asthma recorded", "BMI 45.7"]);
  assert.equal(list[0].odds.toFixed(2), "3.00");
});

test("words that do not fit the numbers are never mixed up", () => {
  const list = reasonList({
    explanation, contributions: { Smoking: 1.1, Asthma: -0.3 },
  });
  assert.deepEqual(list.map((r) => r.label), ["Smoking", "Asthma"]);
});

test("no reasons", () => {
  const none = "Raises the risk: none. Lowers the risk: none.";
  assert.deepEqual(
    reasonList({ explanation: none, contributions: { Sex: 0.01 } }), []);
});

test("age counts completed years", () => {
  const today = new Date(2026, 11, 25);
  assert.equal(age("2008-12-25", today), 18);
  assert.equal(age("2008-12-26", today), 17);
});

test("a date stays on the same day in every time zone", () => {
  assert.equal(day("2026-01-02"), "2 Jan 2026");
});

test("comparison with the average", () => {
  assert.equal(averageIn(explanation), 7.6);
  assert.equal(comparedWithAverage(53.6, 4.2), "12.8 times the average");
  assert.equal(comparedWithAverage(4.2, 4.2), "about average");
  assert.equal(comparedWithAverage(1, 4.2), "below average");
});

test("a trend leaves out records without a number, oldest first", () => {
  const items = [
    { at: "2026-03-01T08:00:00", a: 120, b: 80 },
    { at: "2026-02-01T08:00:00", a: null, b: 70 },
    { at: "2026-01-01T08:00:00", a: 0, b: 60 },
  ];
  assert.deepEqual(series(items, "at", ["a", "b"]), [
    { time: "2026-01-01T08:00:00", values: [0, 60] },
    { time: "2026-03-01T08:00:00", values: [120, 80] },
  ]);
});

test("greeting by the time of day", () => {
  assert.deepEqual([0, 11, 12, 16, 17, 23].map(greeting).map((g) => g.slice(5)),
    ["morning", "morning", "afternoon", "afternoon", "evening", "evening"]);
});

test("admissions are added up for each value, most first", () => {
  assert.deepEqual(sumBy([
    { year: 2025, admissions: 2 }, { year: 2026, admissions: 5 },
    { year: 2025, admissions: 4 },
  ], "year"), [[2025, 6], [2026, 5]]);
});

test("change against the time before", () => {
  assert.equal(changeIn(110, 100), 10);
  assert.equal(changeIn(75, 100), -25);
  assert.equal(changeIn(5, 0), undefined);
});

test("the top of an axis is round and not below the largest value", () => {
  assert.deepEqual([0, 3, 90, 100, 101, 778, 2450].map(axisTop),
    [1, 4, 100, 100, 200, 800, 3000]);
});

test("the month in which the records end is left out", () => {
  const months = ["2026-05-01", "2026-06-01", "2026-07-01", "2026-08-01"]
    .map((month) => ({ month }));
  assert.deepEqual(fullMonths(months, "2026-07-22").map((m) => monthName(m.month)),
    ["May 2026", "Jun 2026"]);
  assert.deepEqual(fullMonths(months, null), []);
});

test("lab counts are added up in order", () => {
  const row = (year, results, below, above) => ({ year, results, below, above });
  assert.deepEqual(addUp([row(2025, 5, 1, 0), row(2024, 3, 0, 2), row(2025, 4, 0, 1)],
    "year"), [row(2024, 3, 0, 2), row(2025, 9, 1, 1)]);
});

test("sorting keeps empty values last in both directions", () => {
  const rows = [{ v: 2 }, { v: null }, { v: 10 }, { v: 1 }];
  const values = (down) => sortRows(rows, (r) => r.v, down).map((r) => r.v);
  assert.deepEqual(values(false), [1, 2, 10, null]);
  assert.deepEqual(values(true), [10, 2, 1, null]);
});

test("a lab result on the edge of its range is normal", () => {
  const where = (value, low = 70, high = 120) => outsideRange({
    numeric_result_value: value, reference_min_value: low,
    reference_max_value: high });
  assert.deepEqual([69.9, 70, 120, 120.1, null].map((v) => where(v)),
    ["Below", "", "", "Above", ""]);
  assert.equal(where(500, null, null), "");
});

test("vital signs against their normal range", () => {
  const pressure = ["blood_pressure_systolic", "blood_pressure_diastolic"];
  const note = (upper, lower) => vitalNote(
    { blood_pressure_systolic: upper, blood_pressure_diastolic: lower }, pressure);
  assert.equal(note(120, 80), "Normal");
  assert.equal(note(121, 80), "Above");
  assert.equal(note(100, 59), "Below");
  assert.equal(note(150, 50), "Outside");
  assert.equal(note(120, null), "");
  assert.equal(note(99, 109), "Check");
  assert.equal(vitalNote({ oxygen_saturation: 94.9 }, ["oxygen_saturation"]), "Below");
  assert.equal(vitalNote({ blood_glucose: 300 }, ["blood_glucose"]), "");
});

test("the latest result of each test, outside results first", () => {
  const result = (test_name, test_date, numeric_result_value) => ({
    test_name, test_date, numeric_result_value,
    reference_min_value: 1, reference_max_value: 5 });
  const found = latestTests([result("A", "2026-01-01", 9),
    result("A", "2026-02-01", 3), result("B", "2026-01-01", 9),
    result("C", "2026-01-01", null)]);
  assert.deepEqual(found.map((r) => [r.test_name, r.numeric_result_value]),
    [["B", 9], ["A", 3]]);
});

test("medicines that are planned for today", () => {
  const prescription = (prescription_status, prescription_date, duration_days) => ({
    prescription_status, prescription_date, prescription_id: prescription_date,
    medications: [{ medication_id: "m", duration_days }] });
  const count = (...values) =>
    currentMedicines([prescription(...values)], "2026-03-10").length;
  // Ten days from 1 March: the last one is 10 March.
  assert.equal(count("Active", "2026-03-01T09:00:00", 10), 1);
  assert.equal(count("Active", "2026-03-01T09:00:00", 9), 0);
  assert.equal(count("Discontinued", "2026-03-01T09:00:00", 10), 0);
  assert.equal(plusDays("2026-02-27", 2), "2026-03-01");
  assert.equal(today(new Date(2026, 0, 5, 0, 1)), "2026-01-05");
});

test("a file for spreadsheets", () => {
  assert.equal(toCsv([]), "");
  assert.equal(toCsv([
    { patient_id: "x", disease_name: 'a "b", c', risk: -1.5, note: null },
    { patient_id: "y", disease_name: "=1+1", risk: 2,
      note: [{ medication_id: "m", name: "M", days: 3 }] }]),
  'Disease name,Risk,Note\r\n"a ""b"", c",-1.5,\r\n\'=1+1,2,M 3');
});

test("an estimate as 100 people", () => {
  const similar = (from_percent, to_percent, people, had_it) =>
    ({ from_percent, to_percent, people, had_it });
  const some = asHundred("copd", "COPD", similar(20, 30, 200, 49));
  assert.equal(some.count, 25);
  assert.equal(some.range, "20% to 30%");
  assert.equal(some.text, "25 of 100 people with a similar estimate had COPD.");
  const few = asHundred("readmission", "x", similar(0, 1, 1000, 2));
  assert.equal(few.range, "below 1%");
  assert.equal(few.text, "Fewer than 1 of 100 people with a similar estimate "
    + "were back in hospital within 30 days.");
  assert.equal(asHundred("copd", "COPD", similar(70, null, 263, 210)).range,
    "70% or more");
});

test("a summary only repeats the record", () => {
  const record = {
    now: "2026-03-10",
    patient: { date_of_birth: "1956-03-11", gender: "Female", bmi: 31.2,
      smoking_status: "Never" },
    allergies: [{ name: "Penicillin", severity: "Severe" }],
    diagnoses: [
      { disease_name: "Asthma", diagnosis_status: "Confirmed" },
      { disease_name: "Asthma", diagnosis_status: "Confirmed" },
      { disease_name: "Stroke", diagnosis_status: "Confirmed" },
      { disease_name: "Migraine", diagnosis_status: "Under Evaluation" }],
    prescriptions: [{ prescription_id: "p", prescription_status: "Active",
      prescription_date: "2026-03-09T09:00:00",
      medications: [{ medication_id: "m", medication_name: "Metformin", duration_days: 5 }] }],
    vitals: [], results: [], followUps: [
      { status: "Scheduled", planned_date: "2026-05-01", purpose: "Later" },
      { status: "Scheduled", planned_date: "2026-04-01", purpose: "Blood test" },
      { status: "Completed", planned_date: "2026-01-01", purpose: "Past" }],
    estimates: [
      { name: "COPD", level: "High", risk_percent: 31.2, reasons: { explanation,
        contributions: { Asthma: -0.3, Smoking: 1.1, BMI: 0.2, Sex: 0.01 } } },
      { name: "stroke", level: "Medium", risk_percent: 7 }],
  };
  const found = Object.fromEntries(summarise(record));
  // Still 69 on the day before the birthday.
  assert.equal(found.Patient, "69 years old, female, BMI 31.2, smoking: never.");
  assert.equal(found.Diagnoses,
    "Confirmed: Asthma and Stroke. Being checked: Migraine.");
  assert.equal(found.Allergies, "Penicillin (severe).");
  assert.equal(found.Medicines, "Now taking Metformin.");
  assert.equal(found["High estimates"],
    "COPD 31.2%, raised most by: Current smoker and BMI 45.7.");
  assert.match(found["Next step"], /^Blood test, planned for 1 Apr/);
  assert.ok(!("Medium estimates" in found) && !("Lab" in found));

  const empty = Object.fromEntries(summarise({ ...record, allergies: [],
    diagnoses: [], prescriptions: [], followUps: [], estimates: [] }));
  assert.equal(empty.Diagnoses, "None are recorded.");
  assert.ok(!Object.keys(empty).some((key) => key.includes("estimates")));
  assert.equal(listing(["a", "b", "c"]), "a, b and c");
});
