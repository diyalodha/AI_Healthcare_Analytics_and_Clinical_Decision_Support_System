import assert from "node:assert/strict";
import test from "node:test";

import {
  ADMIN, ADMIN_PASSWORD, checkPage, DOCTOR, heading, logIn, menu, newUser,
  replacePassword, TEMPORARY, URL_BASE, useBrowser, visitor,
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
  await heading(page, "Dashboard");
  assert.deepEqual(await menu(page),
    ["Dashboard", "Users", "Doctors", "Permissions", "Audit log", "Analytics",
      "System", "My account"]);
  await checkPage(page);
  for (const name of ["Users", "Doctors", "Permissions", "Audit log",
    "Analytics", "System", "My account"]) {
    await page.getByRole("link", { name, exact: true }).click();
    await heading(page, name);
    await checkPage(page);
  }
  // Patient pages are not for admins.
  await page.goto(`${URL_BASE}/patients`);
  await heading(page, "Dashboard");
});

test("moving a doctor, and the hospital analytics", async (t) => {
  const page = await visitor(t);
  await logIn(page, ADMIN, ADMIN_PASSWORD);
  await page.getByRole("link", { name: "Doctors", exact: true }).click();
  await page.getByLabel("First or last name").fill(DOCTOR);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const row = page.locator("tbody tr");
  await page.waitForFunction(() => document.querySelectorAll("tbody tr").length === 1);
  await row.getByRole("button", { name: /^Edit/ }).click();
  await page.getByLabel("Availability").selectOption("Emergency Duty");
  await checkPage(page);
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByText("was changed").waitFor();
  await row.getByText("Emergency Duty").waitFor();

  await page.getByRole("link", { name: "Analytics" }).click();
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
  await heading(page, "Dashboard");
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
  await page.getByRole("link", { name: "Users", exact: true }).click();
  await page.getByRole("button", { name: "New user" }).click();
  await page.getByLabel("Find the doctor by name").fill(DOCTOR);
  await page.getByRole("button", { name: "Find" }).click();
  await page.getByLabel("Doctor", { exact: true }).selectOption({ index: 1 });
  await page.getByLabel("Full name").fill("New Doctor");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Temporary password").fill(TEMPORARY);
  await checkPage(page);
  await page.getByRole("button", { name: "Create user" }).click();
  await page.getByText(`${username} was created`).waitFor();

  await page.getByRole("button", { name: `Edit ${username}` }).click();
  await page.getByLabel("Full name").fill("Renamed Doctor");
  await page.getByRole("button", { name: "Save names" }).click();
  await page.locator("td", { hasText: "Renamed Doctor" }).waitFor();

  await page.getByRole("button", { name: `Edit ${username}` }).click();
  await page.getByRole("button", { name: "Deactivate" }).click();
  await page.getByText(`${username} is now inactive`).waitFor();

  const other = await visitor(t);
  await logIn(other, username, TEMPORARY);
  await other.getByRole("alert").waitFor();
});

test("a data analyst only sees totals", async (t) => {
  const page = await visitor(t);
  await logIn(page, await newUser("Data Analyst"), TEMPORARY);
  await replacePassword(page);
  await heading(page, "Dashboard");
  assert.deepEqual(await menu(page), ["Dashboard", "My account"]);
  await page.getByText("How well each model ranks people").waitFor();
  await checkPage(page);
});
