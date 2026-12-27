import assert from "node:assert/strict";
import test from "node:test";

import {
  api, checkPage, dashboard, follow, getToken, heading, logIn, menu, newUser,
  PASSWORD, replacePassword, TEMPORARY, URL_BASE, useBrowser, visitor,
} from "./helpers.js";

useBrowser();

test("a nurse on a phone, in dark mode, can only look", async (t) => {
  const page = await visitor(t,
    { colorScheme: "dark", viewport: { width: 390, height: 844 } });
  const username = await newUser("Nurse");
  await logIn(page, username, TEMPORARY);
  await replacePassword(page);
  await dashboard(page);
  assert.deepEqual(await menu(page),
    ["Dashboard", "AI decision support", "Patients", "Appointments", "Lab",
      "Pharmacy", "Analytics", "My account"]);
  await checkPage(page);

  await page.getByLabel("Find a patient").fill("an");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await heading(page, "Patients");
  await page.locator("tbody a").first().waitFor();
  await checkPage(page);

  const token = await getToken(username, PASSWORD);
  const { items } = await api("/patients?page_size=100", { token });
  for (const { patient_id: id } of items) {
    const { diseases } = await api(`/patients/${id}/risks`, { token });
    if (!diseases?.estimates.some((e) => e.result_id)) continue;
    await page.goto(`${URL_BASE}/patients/${id}?tab=risks`);
    await page.locator(".risk .reasons").first().waitFor();
    assert.equal(await page.getByRole("button",
      { name: /^(Review|Approve|Reject|Plan a follow-up)$/ }).count(), 0);
    await checkPage(page);
    await page.goto(`${URL_BASE}/decision-support?patient=${id}`);
    await page.getByRole("heading", { name: "Prediction history" }).waitFor();
    assert.equal(await page.getByRole("button",
      { name: /^(Review|Accept|Change|Reject)/ }).count(), 0);
    await checkPage(page);
    break;
  }
  const { first_name: name } = items[0];
  await page.getByRole("button", { name: /^Search patients/ }).click();
  await page.getByRole("combobox").fill(name);
  await page.getByRole("option", { name: new RegExp(name) }).first().click();
  await page.getByRole("heading", { name: new RegExp(name), level: 1 }).waitFor();
  await page.getByRole("button", { name: "Vital signs" }).click();
  await page.locator(".trend").first().waitFor();
  await checkPage(page);

  for (const tab of ["Overview", "Notes"]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await checkPage(page);
  }
  await follow(page, "Appointments");
  await heading(page, "Appointments");
  await checkPage(page);

  await follow(page, "Analytics");
  await heading(page, "Analytics");
  await checkPage(page);

  await page.getByRole("button", { name: /^Account:/ }).click();
  await page.getByRole("button", { name: "Log out" }).click();
  await page.getByText("You are logged out.").waitFor();
  assert.deepEqual(await page.context().cookies(), []);
});

test("searching while the first list is still loading", async (t) => {
  const page = await visitor(t);
  await logIn(page, await newUser("Nurse"), TEMPORARY);
  await replacePassword(page);
  await dashboard(page);
  for (let wait = 0; wait < 120; wait += 12) {
    await page.goto(`${URL_BASE}/patients`, { waitUntil: "commit" });
    await page.getByLabel("First or last name").fill("an");
    await page.waitForTimeout(wait);
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.locator("tbody a").first().waitFor();
  }
});
