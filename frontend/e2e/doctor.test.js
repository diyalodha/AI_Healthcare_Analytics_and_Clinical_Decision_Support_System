import assert from "node:assert/strict";
import test from "node:test";

import {
  api, checkPage, getToken, heading, logIn, menu, newUser, PASSWORD,
  replacePassword, TEMPORARY, URL_BASE, useBrowser, visitor,
} from "./helpers.js";

useBrowser();

test("a doctor reviews a result and plans a follow-up", async (t) => {
  const page = await visitor(t);
  const username = await newUser("Doctor");
  await logIn(page, username, TEMPORARY);
  await page.getByText("Choose your own password").waitFor();
  await replacePassword(page, "something-different");
  await page.getByText("do not match").waitFor();
  await replacePassword(page);

  await heading(page, "Dashboard");
  assert.deepEqual(await menu(page),
    ["Dashboard", "Reviews", "Patients", "Analytics", "My account"]);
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
  await page.goto(`${URL_BASE}/patients/${first.patient_id}`);
  const card = page.getByRole("article", { name: new RegExp(`^${first.name}$`, "i") });
  await card.waitFor();
  await checkPage(page);
  assert.equal(await card.locator(".figure strong").innerText(),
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
  await card.getByText("The follow-up was planned.").waitFor();
  await page.getByRole("link", { name: "Dashboard" }).click();
  await page.getByRole("cell", { name: "Measure again" }).first().waitFor();
});

test("a doctor's patient records", async (t) => {
  const page = await visitor(t);
  const username = await newUser("Doctor");
  await logIn(page, username, TEMPORARY);
  await replacePassword(page);
  await heading(page, "Dashboard");
  const token = await getToken(username, PASSWORD);
  const { items } = await api("/risk-reviews", { token });
  await page.goto(`${URL_BASE}/patients/${items.at(-1).patient_id}`);
  for (const tab of ["Diagnoses", "Admissions", "Prescriptions",
    "Lab results", "Vital signs", "Follow-ups"]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await checkPage(page);
  }
  await page.goto(`${URL_BASE}/patients/11111111-1111-4111-8111-111111111111`);
  await page.getByText("Patient not found.").waitFor();

  // The reasons of a Low estimate are worked out on request.
  for (const { patient_id: id } of items) {
    const { diseases } = await api(`/patients/${id}/risks`, { token });
    if (!diseases?.estimates.some((e) => e.level === "Low")) continue;
    await page.goto(`${URL_BASE}/patients/${id}`);
    await page.getByRole("button", { name: "Show the reasons" }).first().click();
    const low = page.locator(".risk", { has: page.locator(".level.low") }).first();
    await low.locator(".reasons, .muted").first().waitFor();
    assert.equal(await low.getByRole("button", { name: "Review" }).count(), 0);
    await checkPage(page);
    return;
  }
  assert.fail("no Low estimate in the test data");
});

test("logging out elsewhere ends this login too", async (t) => {
  const page = await visitor(t);
  const username = await newUser("Doctor");
  await logIn(page, username, TEMPORARY);
  await replacePassword(page);
  await heading(page, "Dashboard");
  await checkPage(page);
  const token = await getToken(username, PASSWORD);
  await api("/auth/logout", { token, method: "POST" });
  await page.getByRole("link", { name: "Patients", exact: true }).click();
  await page.getByText("Your login has ended").waitFor();
});
