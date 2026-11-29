/* Shared helpers for the E2E tests. Talks to the real servers started by run.sh. */
import { existsSync } from "node:fs";
import assert from "node:assert/strict";
import puppeteer from "puppeteer-core";

export const BASE = process.env.E2E_BASE_URL ?? "http://127.0.0.1:5180";
export const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8100";
export const PIN = process.env.E2E_ADMIN_PIN;
assert.ok(PIN, "E2E_ADMIN_PIN must be set (use `make e2e`)");

export const TICKET_DISCLAIMER =
  "This is a simulated ticket created for the Shikayat Saathi demo. Your complaint has NOT been submitted to any government department.";
export const DRAFT_BANNER = "DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT";
export const MOBILE = { width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true };
export const DESKTOP = { width: 1280, height: 900 };

const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/Applications/Chromium.app/Contents/MacOS/Chromium",
  "/usr/bin/google-chrome",
  "/usr/bin/google-chrome-stable",
  "/usr/bin/chromium",
  "/usr/bin/chromium-browser",
].filter(Boolean);

export function chromePath() {
  const found = CHROME_CANDIDATES.find((p) => existsSync(p));
  if (!found) throw new Error("Google Chrome not found. Install it or set CHROME_PATH.");
  return found;
}

export async function launch() {
  return puppeteer.launch({ executablePath: chromePath(), headless: true, args: ["--no-first-run", "--lang=en-IN"] });
}

/** A fresh, isolated profile (empty localStorage/sessionStorage) and a page with request/error logging. */
export async function openPage(browser, { viewport = MOBILE, path = "/complaint" } = {}) {
  const context = await browser.createBrowserContext();
  const page = await context.newPage();
  await page.setViewport(viewport);
  const errors = [];
  const requests = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text());
  });
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (url.pathname.startsWith("/api/")) {
      requests.push({ method: r.method(), path: url.pathname + url.search, pin: r.headers()["x-admin-pin"] ?? null });
    }
  });
  await page.goto(BASE + path, { waitUntil: "networkidle0" });
  return { page, context, errors, requests, close: () => context.close() };
}

/** Direct backend call (bypasses the browser). `pin: true` sends the real PIN. */
export async function api(path, { method = "GET", body, pin = false, headers = {} } = {}) {
  const h = { "Content-Type": "application/json", ...headers };
  if (pin === true) h["X-Admin-Pin"] = PIN;
  else if (typeof pin === "string") h["X-Admin-Pin"] = pin;
  const res = await fetch(API + path, { method, headers: h, body: body === undefined ? undefined : JSON.stringify(body) });
  const text = await res.text();
  let json = null;
  try {
    json = JSON.parse(text);
  } catch {
    /* not JSON */
  }
  return { status: res.status, json, text, headers: res.headers };
}

export const stats = async () => (await api("/api/admin/stats", { pin: true })).json;
export const findTicket = async (ticketId) =>
  (await api(`/api/complaints?q=${encodeURIComponent(ticketId)}`, { pin: true })).json.items;

/** Drive a conversation through the API only (for admin and concurrency tests). */
export async function apiConversation(messages, language) {
  const start = await api("/api/conversations", { method: "POST", body: { message: messages[0], ...(language ? { language } : {}) } });
  let turn = start.json;
  for (const text of messages.slice(1)) turn = (await api(`/api/conversations/${turn.session_id}/messages`, { method: "POST", body: { text } })).json;
  return turn;
}

export const bodyText = (page) => page.evaluate(() => document.body.innerText);

export async function waitText(page, text, timeout = 10_000) {
  try {
    await page.waitForFunction((t) => document.body.innerText.includes(t), { timeout }, text);
  } catch (e) {
    const tail = (await bodyText(page)).slice(-700);
    throw new Error(`Timed out waiting for text: ${JSON.stringify(text)}\n--- page ends with ---\n${tail}`, { cause: e });
  }
}

const assistantCount = (page) => page.$$eval("[data-testid=assistant-message]", (els) => els.length);

async function waitForReply(page, before) {
  try {
    await page.waitForFunction(
      (n) => document.querySelectorAll("[data-testid=assistant-message]").length > n && !document.querySelector("[aria-busy=true]"),
      { timeout: 10_000 },
      before,
    );
  } catch (e) {
    const tail = (await bodyText(page)).slice(-700);
    throw new Error(`No assistant reply within 10s\n--- page ends with ---\n${tail}`, { cause: e });
  }
}

/** Type into the composer and press Enter, then wait for the assistant's reply. */
export async function say(page, text) {
  const before = await assistantCount(page);
  await page.click("#composer");
  await page.type("#composer", text);
  await page.keyboard.press("Enter");
  await waitForReply(page, before);
}

/**
 * Click like a person would: scroll the element to the middle of the screen first, so it is not hidden
 * behind the sticky composer, and check that the element really is what receives the click.
 */
export async function clickVisible(page, el) {
  await el.evaluate((e) => e.scrollIntoView({ block: "center" }));
  const covered = await el.evaluate((e) => {
    const r = e.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return hit && !e.contains(hit) ? hit.outerHTML.slice(0, 80) : null;
  });
  assert.equal(covered, null, "element is covered by another element");
  await el.click();
}

export async function button(page, label) {
  const els = await page.$$(`xpath/.//button[normalize-space(.)=${JSON.stringify(label)}]`);
  assert.ok(els.length > 0, `button "${label}" not found`);
  return els.at(-1);
}

/** Click a quick-reply / action button and wait for the reply. */
export async function tap(page, label) {
  const before = await assistantCount(page);
  await clickVisible(page, await button(page, label));
  await waitForReply(page, before);
}

export async function tapStarter(page, title) {
  const before = await assistantCount(page);
  const [el] = await page.$$(`xpath/.//button[contains(., ${JSON.stringify(title)})]`);
  assert.ok(el, `starter "${title}" not found`);
  await clickVisible(page, el);
  await waitForReply(page, before);
}

export async function chooseLanguage(page, label) {
  const [el] = await page.$$(`xpath/.//button[@role='radio' and normalize-space(.)=${JSON.stringify(label)}]`);
  await clickVisible(page, el);
}

export async function ticketCard(page) {
  await page.waitForSelector("[data-testid=ticket-id]", { timeout: 10_000 });
  return page.evaluate(() => ({
    id: document.querySelector("[data-testid=ticket-id]").textContent.trim(),
    disclaimer: document.querySelector("[data-testid=ticket-disclaimer]").textContent.trim(),
    text: document.querySelector("[data-testid=ticket-card]").innerText,
  }));
}

export const hasHorizontalOverflow = (page) =>
  page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);

/** Visible buttons and button-like links shorter than `min` CSS px (inline text links excluded). */
export const smallTargets = (page, min = 44) =>
  page.evaluate((min) => {
    const els = [...document.querySelectorAll("button, a.inline-flex, a.block, a[class*='min-h'], textarea, select, input")];
    return els
      .filter((e) => e.offsetParent !== null)
      .map((e) => ({ label: (e.getAttribute("aria-label") || e.textContent || e.tagName).trim().slice(0, 30), h: e.getBoundingClientRect().height }))
      .filter((x) => x.h < min);
  }, min);

export async function adminSignIn(page, pin = PIN) {
  await page.waitForSelector("#pin");
  await page.type("#pin", pin);
  await page.keyboard.press("Enter");
}
