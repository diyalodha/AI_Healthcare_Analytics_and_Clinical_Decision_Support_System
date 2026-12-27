import assert from "node:assert/strict";
import test from "node:test";

import {
  addUp, age, averageIn, axisTop, changeIn, comparedWithAverage, day, fullMonths,
  greeting, monthName, reasonList, series, outsideRange, sortRows, sumBy,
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
