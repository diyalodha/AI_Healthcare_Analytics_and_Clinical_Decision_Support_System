import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

import {
  ADMIN, ADMIN_PASSWORD, api, checkPage, follow, getToken, heading, logIn,
  menu, newUser, PASSWORD, start, URL_BASE, useBrowser, visitor,
} from "./helpers.js";

useBrowser();

/** A doctor and one of their patients, both logged in. */
async function pair(t, options) {
  const doctorPage = await visitor(t);
  const doctor = await newUser("Doctor");
  await start(doctorPage, doctor);
  const token = await getToken(doctor, PASSWORD);
  // A patient without a login yet, who has something to review.
  const { items } = await api("/risk-reviews?page_size=100", { token });
  for (const row of items.filter((r) => r.risk !== "readmission").reverse()) {
    const patient = await newUser("Patient", row.patient_id).catch(() => null);
    if (!patient) continue;
    const page = await visitor(t, options);
    await start(page, patient);
    return { doctorPage, token, row, page };
  }
  throw new Error("no patient is left for this test");
}

test("the patient portal, and booking and moving a visit", async (t) => {
  const { doctorPage, page, row } = await pair(t);
  assert.deepEqual(await menu(page), ["Dashboard", "My record", "Appointments",
    "Health insights", "Notifications", "My profile", "My account"]);
  await checkPage(page);
  for (const name of ["Health insights", "Notifications", "My profile"]) {
    await follow(page, name);
    await heading(page, name);
    await checkPage(page);
  }

  // Nothing of the staff's side is offered or can be opened.
  await follow(page, "My record");
  for (const tab of ["Overview", "Timeline", "Prescriptions", "Lab results",
    "Discharge summaries", "Follow-ups"]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await checkPage(page);
  }
  for (const name of [/^Risk estimates/, /^What-if/, /^Notes/, /^Add a/, /^Plan a/]) {
    assert.equal(await page.getByRole("button", { name }).count(), 0);
  }
  await page.goto(`${URL_BASE}/patients/${row.patient_id}`);
  await heading(page, "My health dashboard");

  await follow(page, "Appointments");
  await page.getByRole("button", { name: "Book a visit" }).click();
  await page.getByLabel("Doctor", { exact: true }).selectOption({ index: 1 });
  const soon = new Date(Date.now() + 20 * 86_400_000).toISOString().slice(0, 10);
  await page.getByLabel("Day").fill(soon);
  const time = page.getByLabel("Time");
  await page.waitForFunction(() => document.querySelectorAll("option").length > 12);
  await time.selectOption({ index: 1 + Math.floor(Math.random() * 10) });
  await page.getByLabel("Reason").fill("Sore knee");
  await checkPage(page);
  await page.getByRole("button", { name: "Book", exact: true }).click();
  await page.getByText(/^Booked for/).waitFor();
  const mine = page.locator("tbody tr", { hasText: "Sore knee" });
  await mine.waitFor();
  await checkPage(page);

  await mine.getByRole("button", { name: /^Move/ }).click();
  await page.waitForFunction(() => document.querySelectorAll("option").length > 5);
  await time.selectOption({ index: 5 });
  await page.getByRole("button", { name: "Move", exact: true }).click();
  await page.getByText(/^Moved to/).waitFor();

  const [file] = await Promise.all([page.waitForEvent("download"),
    page.getByRole("button", { name: "Download" }).click()]);
  assert.equal(file.suggestedFilename(), "appointments.csv");
  const text = await readFile(await file.path(), "utf8");
  assert.ok(text.includes("Sore knee") && !text.includes(row.patient_id));

  await mine.getByRole("button", { name: /^Cancel/ }).click();
  await page.getByRole("button", { name: "Cancel the visit" }).click();
  await page.getByText("The visit was cancelled.").waitFor();
  await mine.waitFor({ state: "detached" });

  // The doctor hears of it, in the bell and on the page.
  await doctorPage.reload();
  await doctorPage.getByRole("button", { name: /^Alerts, / }).click();
  await doctorPage.locator("#alerts").getByText("Appointment cancelled").first().waitFor();
  await doctorPage.getByRole("link", { name: "All notifications" }).click();
  await heading(doctorPage, "Notifications");
  await checkPage(doctorPage);
  await doctorPage.getByRole("button", { name: "Mark all as read" }).click();
  await doctorPage.waitForFunction(() => !document.querySelector(".messages .tag"));
});

test("the decision support centre, and what the patient sees of it", async (t) => {
  const { doctorPage: page, page: patientPage, row, token } = await pair(t,
    { colorScheme: "dark", viewport: { width: 390, height: 844 } });
  await checkPage(patientPage);
  await follow(page, "AI decision support");
  await page.getByText("Start with the most notable results").waitFor();
  await checkPage(page);
  await page.goto(`${URL_BASE}/decision-support?patient=${row.patient_id}&risk=${row.risk}`);
  const card = page.locator("article.risk");
  await card.waitFor();
  assert.equal(await card.locator(".ring strong").innerText(),
    `${row.risk_percent.toFixed(1)}%`);
  await page.getByRole("heading", { name: "Prediction history" }).waitFor();
  await checkPage(page);

  await card.getByRole("button", { name: "Review" }).click();
  await card.getByLabel("Level that you find right").selectOption("Low");
  await checkPage(page);
  await card.getByRole("button", { name: "Save with my level" }).click();
  await card.getByText("Please write why you change").waitFor();
  await card.getByLabel("Comment").fill("Private remark");
  await card.getByRole("button", { name: "Save with my level" }).click();
  await card.getByText("Changed to Low by a doctor").waitFor();
  await page.locator("tbody tr", { hasText: "Changed to Low" }).first().waitFor();

  // Accept a guideline step, if one fits this patient.
  const steps = await api(`/patients/${row.patient_id}/suggestions`, { token });
  const step = steps.find((s) => s.status === "Open");
  if (step) {
    await page.getByRole("button", { name: `Accept: ${step.action}` }).click();
    await page.getByText(/^Accepted by/).first().waitFor();
    await checkPage(page);
  }

  await page.getByRole("heading", { name: "Does the model know patients like this?" })
    .waitFor();
  await card.getByText("Show as 100 people").click();
  await card.getByText(/of 100 people with a similar estimate/).waitFor();
  await checkPage(page);

  await follow(patientPage, "Health insights");
  await patientPage.getByText("Your doctor set this level").waitFor();
  if (step) await patientPage.getByText(step.action).waitFor();
  assert.equal(await patientPage.getByText("Private remark").count(), 0);
  await checkPage(patientPage);
  await patientPage.goto(`${URL_BASE}/report`);
  await patientPage.getByText("Level set by the doctor").waitFor();
  await checkPage(patientPage);
});

test("a doctor adds to a record, and a patient asks for more", async (t) => {
  const { doctorPage: page, page: patientPage, row } = await pair(t);
  await page.goto(`${URL_BASE}/patients/${row.patient_id}?tab=diagnoses`);
  await page.getByRole("button", { name: "Add a diagnosis" }).click();
  await page.getByLabel("Disease", { exact: true }).selectOption({ label: "Epilepsy (G40)" });
  await page.getByLabel("Status", { exact: true }).selectOption("Suspected");
  await checkPage(page);
  await page.getByRole("button", { name: "Save diagnosis" }).click();
  await page.getByText("The diagnosis was added.").waitFor();
  const first = page.locator("tbody tr").first();
  await first.getByText("Suspected", { exact: true }).waitFor();
  await first.getByRole("combobox").selectOption("Confirmed");
  await page.getByRole("button", { name: "Change status" }).click();
  await first.getByRole("cell", { name: "Confirmed", exact: true }).waitFor();

  await page.getByRole("button", { name: "Prescriptions" }).click();
  await page.getByRole("button", { name: "Add a prescription" }).click();
  await page.getByLabel("For the diagnosis").selectOption({ index: 1 });
  await page.getByLabel("Find a medicine").fill("Test");
  await page.getByRole("button", { name: "Find", exact: true }).click();
  await page.getByLabel("Medicine", { exact: true }).selectOption({ index: 1 });
  await page.getByLabel("Dose").fill("5 mg");
  await page.getByLabel("Number of days").fill("30");
  await checkPage(page);
  await page.getByRole("button", { name: "Save prescription" }).click();
  await page.getByText("The prescription was added.").waitFor();

  await page.getByRole("button", { name: "Notes" }).click();
  await page.getByRole("button", { name: "Write a note" }).click();
  await page.getByLabel("Note", { exact: true }).fill("Feels well");
  await page.getByRole("button", { name: "Save note" }).click();
  await page.locator(".written", { hasText: "Feels well" }).waitFor();
  await checkPage(page);

  await page.getByRole("button", { name: "Follow-ups" }).click();
  await page.getByRole("button", { name: "Plan a follow-up" }).click();
  await page.getByLabel("Date").fill("2099-01-15");
  await page.getByLabel("Purpose").fill("Measure again");
  await page.getByRole("button", { name: "Save follow-up" }).click();
  await page.getByRole("button", { name: /^Record the outcome/ }).click();
  await page.getByLabel("Outcome", { exact: true }).fill("All fine");
  await checkPage(page);
  await page.getByRole("button", { name: "Save outcome" }).click();
  await page.getByRole("cell", { name: "All fine" }).waitFor();

  await page.getByRole("link", { name: "Health report" }).click();
  await page.getByRole("heading", { name: /^Health report/ }).waitFor();
  await checkPage(page);

  await patientPage.reload();
  await patientPage.locator(".card", { hasText: "Current medicines" })
    .getByText("Testmedicine").waitFor();
  await patientPage.goto(`${URL_BASE}/record?tab=prescriptions`);
  await patientPage.getByRole("button", { name: /^Ask for more/ }).first().click();
  await patientPage.getByText(/was asked for more/).waitFor();
  await page.goto(`${URL_BASE}/notifications`);
  await page.getByRole("link", { name: /Refill request/ }).first().click();
  await page.getByRole("button", { name: "Add a prescription" }).waitFor();
});

test("a patient sees an approved estimate as 100 people", async (t) => {
  const { page, row, token } = await pair(t);
  await api(`/risk-reviews/${row.result_id}`, { method: "POST", token,
    body: { decision: "Approved" } });
  await follow(page, "Health insights");
  await page.getByText(/of 100 people with a similar estimate/).waitFor();
  assert.equal(await page.locator(".hundred path").count(), 100);
  await checkPage(page);
});

test("typing mistakes in the login, and finding one patient by age", async (t) => {
  const page = await visitor(t);
  await page.goto(URL_BASE);
  const password = page.getByLabel("Password", { exact: true });
  await password.fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Show" }).click();
  assert.equal(await password.getAttribute("type"), "text");
  await checkPage(page);
  await logIn(page, ` ${ADMIN.slice(0, 4)} ${ADMIN.slice(4)}`, ADMIN_PASSWORD);
  await follow(page, "Patient directory");
  await heading(page, "Patient directory");     // the dashboard has a table too
  const cells = page.locator("tbody tr").first().locator("td");
  const [name, years] = [await cells.nth(0).innerText(), await cells.nth(1).innerText()];
  await page.getByLabel("Name", { exact: true }).fill(name.split(", ").reverse().join(" "));
  await page.getByLabel("Age", { exact: true }).fill(years);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.waitForFunction(([who, age]) => {
    const rows = [...document.querySelectorAll("tbody tr")];
    return location.search.includes("age=") && rows.length
      && rows.every((r) => r.cells[0].textContent === who && r.cells[1].textContent === age);
  }, [name, years]);
  await checkPage(page);
});

test("an admin creates a login for a patient", async (t) => {
  const page = await visitor(t);
  await logIn(page, ADMIN, ADMIN_PASSWORD);
  await follow(page, "Patient directory");
  await page.getByRole("button", { name: /^Create login/ }).last().click();
  await page.getByRole("heading", { name: /^Login for the patient/ }).waitFor();
  const username = `patient-${process.pid}`;
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await checkPage(page);
  await page.getByRole("button", { name: "Create user" }).click();
  await page.getByText(`${username} was created`).waitFor();
  const other = await visitor(t);
  await start(other, username);
  await checkPage(other);
});
