// Shared by the browser tests. backend/tests/run_all.py starts them against
// a temporary server; they create users, so never run them on real data.

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { after, before } from "node:test";
import { chromium } from "playwright-core";

export const URL_BASE = process.env.E2E_URL;
export const DOCTOR = process.env.E2E_DOCTOR;
export const ADMIN = process.env.HEALTHCARE_TEST_ADMIN;
export const ADMIN_PASSWORD = process.env.HEALTHCARE_TEST_PASSWORD;
export const TEMPORARY = "temporary-password";
export const PASSWORD = "my-own-long-password";
if (!URL_BASE) throw new Error("Start these with backend.tests.run_all.");

const axe = await readFile(
  new URL("../node_modules/axe-core/axe.min.js", import.meta.url), "utf8");
let browser;

export function useBrowser() {
  before(async () => {
    // Uses the browser that is already installed.
    browser = await chromium.launch({ channel: "chrome" })
      .catch(() => chromium.launch({ channel: "msedge" }));
  });
  after(() => browser?.close());
}

/** A separate visitor. Any crash or blocked script fails the test. */
export async function visitor(test, options = {}) {
  const context = await browser.newContext(
    { viewport: { width: 1280, height: 900 }, ...options });
  // Light is the default; "automatic" follows the colours asked for here.
  if (options.colorScheme === "dark") {
    await context.addInitScript(() =>
      localStorage.setItem("healthcare-theme", "auto"));
  }
  const page = await context.newPage();
  page.setDefaultTimeout(15_000);
  const problems = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    // Refused requests are expected; the tests check those themselves.
    if (message.type() === "error"
      && !message.text().startsWith("Failed to load resource")) {
      problems.push(message.text());
    }
  });
  test.after(async () => {
    await context.close();
    assert.deepEqual(problems, []);
  });
  return page;
}

export async function logIn(page, username, password) {
  await page.goto(URL_BASE);
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
}

export async function replacePassword(page, repeat = PASSWORD) {
  await page.getByLabel("Current password").fill(TEMPORARY);
  await page.getByLabel("New password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Repeat the new password").fill(repeat);
  await page.getByRole("button", { name: "Change password" }).click();
}

export async function api(path, { token, body, method } = {}) {
  const response = await fetch(`${URL_BASE}/api/v1${path}`, {
    method: method ?? (body ? "POST" : "GET"),
    headers: {
      ...(token && { Authorization: `Bearer ${token}` }),
      ...(body && !(body instanceof URLSearchParams)
        && { "Content-Type": "application/json" }),
    },
    body: body instanceof URLSearchParams ? body : body && JSON.stringify(body),
  });
  const answer = await response.json().catch(() => null);
  assert.ok(response.ok, `${path}: ${response.status}`);
  return answer;
}

export const getToken = async (username, password) => (await api(
  "/auth/login", { body: new URLSearchParams({ username, password }) },
)).access_token;

let created = 0;
/** Create an account that still has its temporary password. */
export async function newUser(role, patient) {
  const token = await getToken(ADMIN, ADMIN_PASSWORD);
  const username = `e2e-${process.pid}-${created += 1}`;
  const doctor = role === "Doctor"
    ? (await api(`/doctors?search=${DOCTOR}`, { token })).items[0].doctor_id
    : null;
  await api("/users", { token, body: {
    username, full_name: `Test ${role}`, role, doctor_id: doctor,
    temporary_password: TEMPORARY, patient_id: patient ?? null,
  } });
  return username;
}

const MENU = "nav[aria-label=Main] a";

export const menu = (page) => page.locator(`${MENU} .name`).allInnerTexts();

/** Follow a link of the menu. */
export async function follow(page, name) {
  const button = page.getByRole("button", { name: "Menu", exact: true });
  if (await button.isVisible()) await button.click();     // on a phone
  await page.locator(MENU).filter(
    { has: page.locator(".name", { hasText: new RegExp(`^${name}$`) }) }).click();
}

export const dashboard = (page) => heading(page, /dashboard$/i);

export const heading = (page, name) =>
  page.getByRole("heading", { name, exact: true, level: 1 }).waitFor();

/** Log in for the first time and arrive at the dashboard. */
export async function start(page, username) {
  await logIn(page, username, TEMPORARY);
  await replacePassword(page);
  await dashboard(page);
}

let shots = 0;
/** Wait until nothing is loading, then check the page for barriers.
 * Set E2E_SHOTS to a folder to also save a picture of each page. */
export async function checkPage(page) {
  await page.waitForFunction(() => !document.querySelector(".refreshing")
    && ![...document.querySelectorAll("[role=status]")]
      .some((e) => e.textContent.startsWith("Loading")));
  if (process.env.E2E_SHOTS) {
    const name = (await page.locator("h1").first().innerText()).replace(/\W+/g, " ");
    await page.screenshot({ fullPage: true, path:
      `${process.env.E2E_SHOTS}/${process.pid}-${shots += 1}-${name}.png` });
  }
  assert.equal(await page.locator(".error").count(), 0, "error on the page");
  assert.ok(await page.evaluate(() =>
    document.documentElement.scrollWidth <= window.innerWidth),
  "the page is wider than the screen");
  await page.evaluate(axe);
  const { violations } = await page.evaluate(() => window.axe.run());
  assert.deepEqual(violations.map(
    (v) => `${v.id}: ${v.nodes.map((n) => n.target).join(", ")}`), []);
}
