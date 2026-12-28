import assert from "node:assert/strict";
import test from "node:test";

import {
  ADMIN, ADMIN_PASSWORD, checkPage, dashboard, DOCTOR, follow, heading, logIn,
  menu, newUser, PASSWORD, URL_BASE, useBrowser, visitor,
} from "./helpers.js";

useBrowser();

test("a wrong password is refused with a message", async (t) => {
  const page = await visitor(t);
  await logIn(page, ADMIN, "not-the-password");
  await page.getByRole("alert").waitFor();
  await page.getByRole("button", { name: "Log in" }).waitFor();
});

test("the admin's pages", async (t) => {
  const page = await visitor(t);
  await logIn(page, ADMIN, ADMIN_PASSWORD);
  await dashboard(page);
  assert.deepEqual(await menu(page),
    ["Dashboard", "Appointments", "Lab", "Pharmacy", "Users", "Patient directory",
      "Departments", "Doctors", "Permissions",
      "Audit log", "Analytics", "System", "My account"]);
  await checkPage(page);
  for (const name of ["Appointments", "Lab", "Pharmacy", "Users", "Patient directory", "Departments",
    "Doctors", "Permissions", "Audit log", "Analytics", "System", "My account"]) {
    await follow(page, name);
    await heading(page, name);
    await checkPage(page);
  }
  // Patient pages are not for admins.
  await page.goto(`${URL_BASE}/patients`);
  await dashboard(page);
});

test("alerts, the smaller menu and finding a medicine", async (t) => {
  const page = await visitor(t, { viewport: { width: 1536, height: 864 } });
  await logIn(page, ADMIN, ADMIN_PASSWORD);
  await dashboard(page);
  await page.getByText("Patient admissions, 30 days").waitFor();
  await page.locator(".area").hover();
  await page.locator(".tip").waitFor();

  // Other tests create users who have not logged in, so there is an alert.
  await newUser("Nurse");
  await page.reload();
  await page.getByRole("button", { name: /^Alerts, / }).click();
  await checkPage(page);
  await page.getByRole("link", { name: /not logged in yet/ }).click();
  await heading(page, "Users");
  assert.equal(await page.locator("#alerts").isVisible(), false);

  await page.getByRole("button", { name: "Smaller menu" }).click();
  await page.reload();
  await page.getByRole("button", { name: "Larger menu" }).waitFor();
  await checkPage(page);
  await follow(page, "Pharmacy");
  await page.locator("tbody tr").first().waitFor();
  const name = await page.locator("tbody td").first().innerText();
  await page.getByLabel("Name or generic name").fill(name);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.waitForFunction((wanted) => [...document.querySelectorAll(
    "tbody tr td:first-child")].every((e) => e.innerText.startsWith(wanted)), name);
  await checkPage(page);
});

test("the login cookie, a second tab, and sorting", async (t) => {
  const page = await visitor(t);
  await logIn(page, ADMIN, ADMIN_PASSWORD);
  await dashboard(page);
  const [cookie] = await page.context().cookies(`${URL_BASE}/api/`);
  assert.equal(cookie.httpOnly, true);
  assert.equal(cookie.sameSite, "Strict");
  assert.equal(await page.evaluate(() =>
    document.cookie + JSON.stringify(sessionStorage)), "{}");

  // A second tab is logged in as well.
  const tab = await page.context().newPage();
  await tab.goto(`${URL_BASE}/doctors`);
  await heading(tab, "Doctors");
  await tab.getByRole("button", { name: /^Department/ }).click();
  const sorted = () => tab.locator("th[aria-sort=descending]").waitFor();
  await tab.locator("th[aria-sort=ascending]", { hasText: "Department" }).waitFor();
  await tab.getByRole("button", { name: /^Department/ }).click();
  await sorted();
  await checkPage(tab);
  await tab.reload();
  await sorted();
});

test("the patient directory, departments and model results", async (t) => {
  const page = await visitor(t);
  await logIn(page, ADMIN, ADMIN_PASSWORD);
  await follow(page, "Patient directory");
  await page.getByRole("button", { name: /^Age/ }).click();
  await page.locator("th[aria-sort=ascending]", { hasText: "Age" }).waitFor();
  assert.equal(await page.locator("tbody a").count(), 0, "no link to a record");

  await follow(page, "Departments");
  const row = page.locator("tbody tr", { hasText: "Surgery" });
  // Filled in when the overview has arrived.
  await page.waitForFunction(() => /^\d+$/.test(
    document.querySelector("tbody tr td:nth-child(7)")?.innerText));
  const doctors = Number(await row.locator("a").innerText());
  await row.getByRole("link").click();
  await heading(page, "Doctors");
  await page.waitForFunction((n) =>
    document.querySelectorAll("tbody tr").length === n, doctors);

  await follow(page, "Analytics");
  await page.getByLabel("Look closer at one model").selectOption("Stroke");
  await page.getByText("Where is it right and wrong?").waitFor();
  await page.getByText("% missed").waitFor();
  await page.getByRole("button", { name: "Hospital" }).click();
  await page.getByText("Admissions and discharges by month").waitFor();
  await page.getByLabel("Test of the second chart").selectOption("Blood glucose");
  await checkPage(page);
});

test("moving a doctor, and the hospital analytics", async (t) => {
  const page = await visitor(t);
  await logIn(page, ADMIN, ADMIN_PASSWORD);
  await follow(page, "Doctors");
  await page.getByLabel("Name", { exact: true }).fill(DOCTOR);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const row = page.locator("tbody tr");
  await page.waitForFunction(() => document.querySelectorAll("tbody tr").length === 1);
  await row.getByRole("button", { name: /^Edit/ }).click();
  await page.getByLabel("Availability").selectOption("Emergency Duty");
  await checkPage(page);
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByText("was changed").waitFor();
  await row.getByText("Emergency Duty").waitFor();

  await follow(page, "Analytics");
  await page.getByRole("button", { name: "Hospital" }).click();
  await page.getByText("Admissions by department").waitFor();
  await checkPage(page);
  await page.getByLabel("Department").selectOption("Medicine");
  await page.getByText("Admissions by department").waitFor({ state: "hidden" });
  await checkPage(page);
});

test("the theme is kept, and quick search opens pages", async (t) => {
  const page = await visitor(t, { colorScheme: "light" });
  const theme = () => page.evaluate(() => document.documentElement.dataset.theme);
  await page.goto(URL_BASE);
  assert.equal(await theme(), "light");
  await checkPage(page);
  await page.getByRole("button", { name: "Dark theme" }).click();
  await page.waitForFunction(() => document.documentElement.dataset.theme === "dark");
  await logIn(page, ADMIN, ADMIN_PASSWORD);
  await dashboard(page);
  assert.equal(await theme(), "dark");
  await checkPage(page);

  await page.keyboard.press("Control+k");
  await page.getByRole("combobox", { name: "Search pages" }).fill("audit");
  await page.getByRole("option", { name: /Audit log/ }).waitFor();
  await checkPage(page);
  await page.keyboard.press("Enter");
  await heading(page, "Audit log");
  await page.keyboard.press("Control+k");
  await page.keyboard.type("automatic");
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.documentElement.dataset.theme === "light");
});

test("creating, renaming and deactivating a doctor", async (t) => {
  const page = await visitor(t);
  const username = `doctor-${process.pid}`;
  await logIn(page, ADMIN, ADMIN_PASSWORD);
  await follow(page, "Users");
  await page.getByRole("button", { name: "New user" }).click();
  await page.getByLabel("Find the doctor by name").fill(DOCTOR);
  await page.getByRole("button", { name: "Find" }).click();
  await page.getByLabel("Doctor", { exact: true }).selectOption({ index: 1 });
  await page.getByLabel("Full name").fill("New Doctor");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await checkPage(page);
  await page.getByRole("button", { name: "Create user" }).click();
  await page.getByText(`${username} was created`).waitFor();

  await page.getByRole("button", { name: `Edit ${username}` }).click();
  await page.getByLabel("Full name").fill("Renamed Doctor");
  await page.getByRole("button", { name: "Save names" }).click();
  await page.locator("td", { hasText: "Renamed Doctor" }).waitFor();

  await page.getByRole("button", { name: `Edit ${username}` }).click();
  await page.getByLabel("New password").fill("FirstLast");
  await page.getByRole("button", { name: "Reset password" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Reset password" }).click();
  await page.getByText(`${username} has a new password`).waitFor();
  const doctor = await visitor(t);
  await logIn(doctor, username, "FirstLast");
  await dashboard(doctor);

  await page.getByRole("button", { name: `Edit ${username}` }).click();
  await page.getByRole("button", { name: "Deactivate" }).click();
  const question = page.getByRole("dialog", { name: "Deactivate this account?" });
  await question.waitFor();
  await checkPage(page);
  await page.keyboard.press("Escape");
  await question.waitFor({ state: "hidden" });
  assert.equal(await page.getByText("is now inactive").count(), 0);
  await page.getByRole("button", { name: "Deactivate" }).click();
  await question.getByRole("button", { name: "Deactivate" }).click();
  await page.getByText(`${username} is now inactive`).waitFor();

  const other = await visitor(t);
  await logIn(other, username, "FirstLast");
  await other.getByRole("alert").waitFor();
});

test("a data analyst only sees totals", async (t) => {
  const page = await visitor(t);
  await logIn(page, await newUser("Data Analyst"), PASSWORD);
  await dashboard(page);
  assert.deepEqual(await menu(page), ["Dashboard", "Lab", "Pharmacy", "My account"]);
  await page.getByText("How well each model ranks people").waitFor();
  await checkPage(page);
});
