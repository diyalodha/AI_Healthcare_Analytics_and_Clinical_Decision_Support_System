import assert from "node:assert/strict";
import test from "node:test";

import {
  api, checkPage, dashboard, follow, getToken, heading, logIn, menu, newUser,
  PASSWORD, URL_BASE, useBrowser, visitor,
} from "./helpers.js";

useBrowser();

test("a doctor reviews a result and plans a follow-up", async (t) => {
  const page = await visitor(t);
  const username = await newUser("Doctor");
  await logIn(page, username, PASSWORD);
  await dashboard(page);
  assert.deepEqual(await menu(page),
    ["Dashboard", "AI decision support", "Reviews", "Patients", "Appointments",
      "Notifications", "Lab", "Pharmacy", "Analytics", "My account"]);
  await checkPage(page);
  const token = await getToken(username, PASSWORD);
  const { items, total } = await api("/risk-reviews", { token });
  assert.equal(await page.locator(".tile strong").first().innerText(),
    String(total));

  await page.getByRole("link", { name: /Of these, High/ }).click();
  await heading(page, "Results waiting for your review");
  await checkPage(page);
  const levels = await page.locator("tbody .level").allInnerTexts();
  assert.ok(levels.length && levels.every((level) => level.includes("High")));

  // The card shows what the API says.
  const [first] = items;
  await page.goto(`${URL_BASE}/patients/${first.patient_id}?tab=risks`);
  const card = page.getByRole("article", { name: new RegExp(`^${first.name}$`, "i") });
  await card.waitFor();
  await checkPage(page);
  assert.equal(await card.locator(".ring strong").innerText(),
    `${first.risk_percent.toFixed(1)}%`);

  await card.getByRole("button", { name: "Review" }).click();
  await card.getByRole("button", { name: "Reject" }).click();
  await card.getByText("Please write why").waitFor();
  await card.getByLabel("Comment").fill("<b>Not convincing</b>");
  await card.getByRole("button", { name: "Reject" }).click();
  await card.getByText("Rejected").waitFor();
  // Text from a doctor is shown as text, never run as code.
  await card.getByText("<b>Not convincing</b>").waitFor();
  const after = await api("/risk-reviews", { token });
  assert.equal(after.total, total - 1);

  await card.getByRole("button", { name: "Plan a follow-up" }).click();
  await card.getByLabel("Date").fill("2099-01-15");
  await card.getByLabel("Purpose").fill("Measure again");
  await card.getByRole("button", { name: "Save follow-up" }).click();
  await page.getByText("The follow-up was planned.").waitFor();
  await follow(page, "Dashboard");
  await page.getByRole("cell", { name: "Measure again" }).first().waitFor();
});

test("a doctor's patient records", async (t) => {
  const page = await visitor(t);
  const username = await newUser("Doctor");
  await logIn(page, username, PASSWORD);
  await dashboard(page);
  const token = await getToken(username, PASSWORD);
  const { items } = await api("/risk-reviews", { token });
  await page.goto(`${URL_BASE}/patients/${items.at(-1).patient_id}`);
  for (const tab of ["Overview", "Timeline", "Diagnoses", "Admissions",
    "Prescriptions", "Lab results", "Vital signs", "Discharge summaries",
    "Vaccinations", "Follow-ups", "Notes"]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await checkPage(page);
  }
  await page.getByRole("button", { name: "Lab results" }).click();
  await page.getByLabel("To", { exact: true }).fill("1990-01-01");
  await page.getByText("No records on these days.").waitFor();
  await page.getByRole("button", { name: "All dates" }).click();
  await page.locator("tbody tr").first().waitFor();
  await page.getByRole("navigation", { name: "Breadcrumb" })
    .getByRole("link", { name: "Patients" }).click();
  await heading(page, "Patients");
  await page.goto(`${URL_BASE}/patients/11111111-1111-4111-8111-111111111111`);
  await page.getByText("Patient not found.").waitFor();

  // The reasons of a Low estimate are worked out on request.
  for (const { patient_id: id } of items) {
    const { diseases } = await api(`/patients/${id}/risks`, { token });
    if (!diseases?.estimates.some((e) => e.level === "Low")) continue;
    await page.goto(`${URL_BASE}/patients/${id}?tab=risks`);
    await page.getByRole("button", { name: "Show the reasons" }).first().click();
    const low = page.locator(".risk", { has: page.locator(".level.low") }).first();
    await low.locator(".reasons, .muted").first().waitFor();
    assert.equal(await low.getByRole("button", { name: "Review" }).count(), 0);
    await checkPage(page);
    return;
  }
  assert.fail("no Low estimate in the test data");
});

test("the body map and the what-if lab", async (t) => {
  const page = await visitor(t);
  const username = await newUser("Doctor");
  await logIn(page, username, PASSWORD);
  await dashboard(page);
  const token = await getToken(username, PASSWORD);
  const [first] = (await api("/risk-reviews?risk=stroke", { token })).items;
  const path = `/patients/${first.patient_id}`;
  await page.goto(`${URL_BASE}${path}?tab=risks`);
  await page.locator(".organ-list button", { hasText: "Stroke" }).click();
  await page.waitForFunction(() => document.activeElement.id === "risk-stroke");

  // On paper there is only the summary, in light colours.
  await page.emulateMedia({ media: "print", colorScheme: "dark" });
  assert.equal(await page.locator(".side").isVisible(), false);
  assert.ok(await page.getByRole("article", { name: "Stroke" }).isVisible());
  await checkPage(page);
  await page.emulateMedia({ media: null, colorScheme: null });

  await page.getByRole("button", { name: "What-if lab" }).click();
  const stroke = page.locator("[data-risk=stroke]");
  const today = `${first.risk_percent.toFixed(1)}%`;
  await stroke.getByText(today, { exact: true }).waitFor();
  await stroke.getByText("No change").waitFor();
  await checkPage(page);

  // The page must show what the model answers for the same inputs.
  await page.getByRole("slider", { name: "Age" }).fill("30");
  await page.getByRole("radio", { name: "Current" }).check();
  await stroke.getByText(`today ${today}`).waitFor();
  await checkPage(page);
  const answer = await api(`${path}/what-if?age=30&smoking=Current`, { token });
  const wanted = answer.estimates.find((e) => e.risk === "stroke");
  assert.ok(wanted.then_percent < wanted.now_percent);
  await stroke.getByText(`${wanted.then_percent.toFixed(1)}%`, { exact: true }).waitFor();

  await page.getByRole("button", { name: "Back to the record" }).click();
  await stroke.getByText("No change").waitFor();
});

test("logging out elsewhere ends this login too", async (t) => {
  const page = await visitor(t);
  const username = await newUser("Doctor");
  await logIn(page, username, PASSWORD);
  await dashboard(page);
  await checkPage(page);
  const token = await getToken(username, PASSWORD);
  await api("/auth/logout", { token, method: "POST" });
  await follow(page, "Patients");
  await page.getByText("Your login has ended").waitFor();
});

test("changing the own password is possible, but never required", async (t) => {
  const page = await visitor(t);
  const username = await newUser("Doctor");
  await logIn(page, username, PASSWORD);
  await dashboard(page);
  await follow(page, "My account");
  const change = async (repeat) => {
    await page.getByLabel("Current password").fill(PASSWORD);
    await page.getByLabel("New password", { exact: true }).fill("eight888");
    await page.getByLabel("Repeat the new password").fill(repeat);
    await page.getByRole("button", { name: "Change password" }).click();
  };
  await change("eight889");
  await page.getByText("do not match").waitFor();
  await change("eight888");
  await page.getByText("Your password was changed").waitFor();
  assert.ok(await getToken(username, "eight888"));
});

test("the real data, the compared methods and a summary", async (t) => {
  const page = await visitor(t);
  await logIn(page, await newUser("Doctor"), PASSWORD);
  await dashboard(page);
  await page.goto(`${URL_BASE}/analytics?view=data`);
  await page.getByText("3,70,273").first().waitFor();
  const top = page.locator("p", { hasText: "is most common at ages" });
  assert.match(await top.innerText(), /^Diabetes is most common at ages 75-79: 22\.6%/);
  await page.getByRole("combobox", { name: "Disease" }).selectOption("asthma");
  assert.match(await top.innerText(), /^Asthma is most common at ages 18-24/);
  // All 13 age groups can be seen without scrolling.
  assert.ok(await page.locator(".heat").evaluate((table) =>
    table.offsetWidth <= table.parentElement.clientWidth));
  await checkPage(page);

  await page.goto(`${URL_BASE}/analytics`);
  const row = page.locator("tr", { hasText: "Stroke" }).last();
  await page.getByText(/better by at most 0\.004/).waitFor();
  assert.match(await row.innerText(), /0\.795\s+0\.800\s+0\.799/);
  await page.getByText("Patients with a High estimate for at least one disease, by age").waitFor();
  await page.getByRole("combobox", { name: "Measure" }).selectOption("recall_percent");
  await checkPage(page);

  await page.goto(`${URL_BASE}/patients`);
  await page.locator("tbody a").first().click();
  const summary = page.locator(".summary");
  await summary.getByText(/years old/).waitFor();
  await summary.getByText("Put together by fixed rules").waitFor();
  await checkPage(page);
});
