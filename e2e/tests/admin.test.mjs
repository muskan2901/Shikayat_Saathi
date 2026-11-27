import assert from "node:assert/strict";
import { after, before, describe, it } from "node:test";
import {
  DESKTOP,
  DRAFT_BANNER,
  MOBILE,
  PIN,
  adminSignIn,
  api,
  apiConversation,
  bodyText,
  hasHorizontalOverflow,
  launch,
  openPage,
  stats,
  waitText,
} from "../lib.mjs";

let browser;
let ticket; // created through the citizen API for these tests
let complaintId;

before(async () => {
  browser = await launch();
  const t = await apiConversation(["Meri gali ki light ek mahine se band hai.", "Vijay Nagar, Indore", "haan"], "hinglish");
  ticket = t.ticket.ticket_id;
  const list = await api(`/api/complaints?q=${ticket}`, { pin: true });
  complaintId = list.json.items[0].id;
});
after(async () => browser?.close());

const adminCalls = (requests) => requests.filter((r) => /^\/api\/(admin|complaints)/.test(r.path));

describe("admin console (real backend, production build)", () => {
  it("rejects an incorrect PIN, then signs in and shows real statistics", async () => {
    const { page, requests, errors, close } = await openPage(browser, { viewport: DESKTOP, path: "/admin" });
    try {
      assert.equal(adminCalls(requests).length, 0, "no admin data requested before sign-in");
      assert.doesNotMatch(await bodyText(page), /SIM-SS/);
      await adminSignIn(page, "000000");
      await waitText(page, "Incorrect PIN");
      assert.equal(await page.evaluate(() => sessionStorage.getItem("shikayat-saathi.admin")), null);

      await adminSignIn(page);
      await waitText(page, "By category");
      const s = await stats();
      const shown = await page.$$eval("[data-testid^=stat-]", (els) => Object.fromEntries(els.map((e) => [e.dataset.testid, e.textContent])));
      assert.equal(shown["stat-Total"], String(s.total));
      assert.equal(shown["stat-New"], String(s.by_status.new));
      assert.equal(shown["stat-Critical"], String(s.by_priority.critical));
      assert.equal(shown["stat-open-critical"], `${s.open_critical} still open`);
      assert.equal(shown["stat-In progress"], String(s.by_status.in_progress));
      assert.equal(shown["stat-Resolved"], String(s.by_status.resolved));
      const calls = adminCalls(requests);
      assert.ok(calls.every((r) => r.pin), "every admin request carries a PIN header");
      assert.deepEqual(calls.filter((r) => r.pin !== PIN).map((r) => r.path), ["/api/admin/session"], "only the wrong-PIN attempt differs");
      assert.ok(calls.filter((r) => r.path !== "/api/admin/session").every((r) => r.pin === PIN), "data requests use the right PIN");
      assert.ok(requests.every((r) => !r.path.includes(PIN)), "PIN never appears in a URL");
      assert.deepEqual(errors, []);
    } finally {
      await close();
    }
  });

  it("searches and filters complaints, then opens one with its history", async () => {
    const { page, requests, close } = await openPage(browser, { viewport: DESKTOP, path: "/admin" });
    try {
      await adminSignIn(page);
      await waitText(page, "By category");
      await page.goto(`${new URL(page.url()).origin}/admin/complaints`, { waitUntil: "networkidle0" });
      await waitText(page, "Showing 1–");

      await page.select("#f-category", "cyber_fraud");
      const expected = (await api("/api/complaints?category=cyber_fraud&limit=100", { pin: true })).json.total;
      await waitText(page, `of ${expected}`);
      const cats = await page.$$eval("tbody tr td:nth-child(2)", (tds) => [...new Set(tds.map((t) => t.textContent))]);
      assert.deepEqual(cats, ["Cyber fraud"]);

      await page.select("#f-category", "");
      await page.type("#f-q", ticket);
      await page.waitForFunction((t) => [...document.querySelectorAll("tbody th a")].map((a) => a.textContent).join() === t, {}, ticket);
      assert.match(page.url(), new RegExp(`q=${ticket}`));

      await (await page.$("tbody th a")).click();
      await waitText(page, "Status history");
      const text = await bodyText(page);
      assert.match(text, /Meri gali ki light ek mahine se band hai/);
      assert.match(text, /Created as\s+New/);
      assert.match(text, /by conversation/);
      assert.match(text, /SIMULATED – NOT SUBMITTED TO ANY GOVERNMENT DEPARTMENT/);
      assert.match(text, /Set by rules/);
      assert.ok(adminCalls(requests).every((r) => r.pin === PIN));
    } finally {
      await close();
    }
  });

  it("updates status with a required note, overrides priority with a reason, and shows both histories", async () => {
    const { page, close } = await openPage(browser, { viewport: DESKTOP, path: `/admin/complaints/${complaintId}` });
    try {
      await adminSignIn(page);
      await waitText(page, "Status history");
      const options = await page.$$eval("select[id$='-status'] option", (os) => os.map((o) => o.value).filter(Boolean));
      const detail = (await api(`/api/complaints/${complaintId}`, { pin: true })).json;
      assert.deepEqual(options, detail.allowed_transitions, "only backend-allowed transitions offered");

      await page.select("select[id$='-status']", "acknowledged");
      await (await page.$("xpath/.//button[normalize-space(.)='Update status']")).click();
      await waitText(page, "Add a note");
      await page.type("textarea[id$='-note']", "Forwarded to ward office (demo)");
      await (await page.$("xpath/.//button[normalize-space(.)='Update status']")).click();
      await waitText(page, "Status changed to Acknowledged.");
      const history = (await api(`/api/complaints/${complaintId}/history`, { pin: true })).json;
      assert.deepEqual(
        { from: history.at(-1).old_status, to: history.at(-1).new_status, note: history.at(-1).note, by: history.at(-1).changed_by },
        { from: "new", to: "acknowledged", note: "Forwarded to ward office (demo)", by: "admin" },
      );
      assert.match(await bodyText(page), /Forwarded to ward office \(demo\)/);

      await page.select("select[id$='-priority']", "critical");
      await page.type("textarea[id$='-reason']", "Unlit lane next to a school");
      await (await page.$("xpath/.//button[normalize-space(.)='Override priority']")).click();
      await waitText(page, "Priority changed to Critical.");
      const ph = (await api(`/api/complaints/${complaintId}/priority-history`, { pin: true })).json;
      assert.deepEqual(
        { from: ph.at(-1).old_priority, to: ph.at(-1).new_priority, source: ph.at(-1).old_source, reason: ph.at(-1).reason },
        { from: "medium", to: "critical", source: "rules", reason: "Unlit lane next to a school" },
      );
      const text = await bodyText(page);
      assert.match(text, /Admin override/);
      assert.match(text, /Reason: Unlit lane next to a school/);
    } finally {
      await close();
    }
  });

  it("generates an escalation draft that is never sent or stored", async () => {
    const { page, requests, close } = await openPage(browser, { viewport: DESKTOP, path: `/admin/complaints/${complaintId}` });
    try {
      await adminSignIn(page);
      await waitText(page, "Escalation draft");
      const beforeC = (await api(`/api/complaints/${complaintId}`, { pin: true })).json;
      const beforeH = (await api(`/api/complaints/${complaintId}/history`, { pin: true })).json.length;
      const beforeP = (await api(`/api/complaints/${complaintId}/priority-history`, { pin: true })).json.length;

      await (await page.$("xpath/.//button[normalize-space(.)='Generate escalation draft']")).click();
      await page.waitForSelector("[data-testid=draft-banner]");
      assert.equal(await page.$eval("[data-testid=draft-banner]", (e) => e.textContent), DRAFT_BANNER);
      const body = await page.$eval("[data-testid=draft-body]", (e) => e.textContent);
      assert.ok(body.startsWith(DRAFT_BANNER) && body.trim().endsWith(DRAFT_BANNER));
      assert.match(body, new RegExp(ticket));
      assert.match(body, /The Municipal Commissioner/);
      assert.match(body, /Location: Vijay Nagar, Indore/);
      assert.match(body, /Requested action:/);
      assert.match(body, /Date: \d{1,2} \w+ \d{4}/);
      assert.equal(await page.$("xpath/.//button[contains(., 'Send') or contains(., 'Email') or contains(., 'Submit')]"), null);

      const afterC = (await api(`/api/complaints/${complaintId}`, { pin: true })).json;
      assert.equal(afterC.updated_at, beforeC.updated_at, "draft does not modify the complaint");
      assert.equal(afterC.status, beforeC.status);
      assert.equal((await api(`/api/complaints/${complaintId}/history`, { pin: true })).json.length, beforeH);
      assert.equal((await api(`/api/complaints/${complaintId}/priority-history`, { pin: true })).json.length, beforeP);
      const draftCalls = requests.filter((r) => r.path.includes("escalation-draft"));
      assert.equal(draftCalls.length, 1);
      assert.ok(requests.every((r) => r.path.startsWith("/api/")), "no request leaves the app's own API");
      assert.equal((await api(`/api/complaints/${complaintId}/escalation-draft`, { pin: true })).status, 405, "no way to list stored drafts");
    } finally {
      await close();
    }
  });

  it("log out: protected data is no longer accessible", async () => {
    const { page, requests, close } = await openPage(browser, { viewport: MOBILE, path: "/admin" });
    try {
      await adminSignIn(page);
      await waitText(page, "By category");
      assert.equal(await hasHorizontalOverflow(page), false, "admin dashboard fits a phone");
      await (await page.$("xpath/.//button[normalize-space(.)='Log out']")).click();
      await waitText(page, "Admin sign in");
      assert.equal(await page.evaluate(() => sessionStorage.getItem("shikayat-saathi.admin")), null);
      const n = adminCalls(requests).length;
      await page.goto(`${new URL(page.url()).origin}/admin/complaints/${complaintId}`, { waitUntil: "networkidle0" });
      await waitText(page, "Admin sign in");
      assert.equal(adminCalls(requests).length, n, "no data requests after logout");
      assert.doesNotMatch(await bodyText(page), new RegExp(ticket));
    } finally {
      await close();
    }
  });
});

describe("backend authorization", () => {
  const endpoints = () => [
    ["GET", "/api/admin/session"],
    ["GET", "/api/admin/stats"],
    ["GET", "/api/complaints"],
    ["GET", `/api/complaints/${complaintId}`],
    ["GET", `/api/complaints/${complaintId}/history`],
    ["GET", `/api/complaints/${complaintId}/priority-history`],
    ["PATCH", `/api/complaints/${complaintId}/status`, { status: "in_progress", note: "attack" }],
    ["PATCH", `/api/complaints/${complaintId}/priority`, { priority: "low", reason: "attack" }],
    ["POST", `/api/complaints/${complaintId}/escalation-draft`, {}],
  ];

  it("every protected endpoint rejects missing and wrong PINs, without echoing them", async () => {
    let client = 0;
    for (const [method, path, body] of endpoints()) {
      for (const pin of [false, "999999"]) {
        // A different (trusted-proxy-forwarded) client each time, so the lockout doesn't kick in here.
        const res = await api(path, { method, body, pin, headers: { "X-Forwarded-For": `198.51.100.${100 + client++}` } });
        assert.equal(res.status, 401, `${method} ${path} pin=${pin}`);
        assert.ok(!res.text.includes("999999") && !res.text.includes(PIN));
        assert.equal(res.headers.get("cache-control"), "no-store");
      }
    }
    const c = (await api(`/api/complaints/${complaintId}`, { pin: true })).json;
    assert.notEqual(c.priority, "low", "rejected requests changed nothing");
  });

  it("status changes through the API require a note", async () => {
    const res = await api(`/api/complaints/${complaintId}/status`, { method: "PATCH", pin: true, body: { status: "in_progress" } });
    assert.equal(res.status, 422);
  });

  it("locks out a client after 10 wrong PINs; X-Forwarded-For is trusted only from the proxy", async () => {
    const attacker = { "X-Forwarded-For": "198.51.100.77" };
    const codes = [];
    for (let i = 0; i < 11; i++) codes.push((await api("/api/admin/session", { pin: "000000", headers: attacker })).status);
    assert.deepEqual(codes, [...Array(10).fill(401), 429]);
    assert.equal((await api("/api/admin/session", { pin: true, headers: attacker })).status, 429, "even the right PIN");
    assert.equal((await api("/api/admin/session", { pin: true, headers: { "X-Forwarded-For": "198.51.100.78" } })).status, 200);
  });
});
