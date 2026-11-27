import assert from "node:assert/strict";
import { after, before, describe, it } from "node:test";
import { api, findTicket, launch, openPage, say, stats, tap, ticketCard, waitText } from "../lib.mjs";

let browser;
before(async () => (browser = await launch()));
after(async () => browser?.close());

describe("privacy and safety (real backend)", () => {
  it("OTPs, PINs and card numbers typed by a citizen are never stored", async () => {
    const { page, close } = await openPage(browser);
    try {
      await say(page, "Kisi ne bank se bolke call kiya, maine OTP 482913 bata diya aur 9,999 rupaye kat gaye");
      const sensitive = await page.waitForSelector("[role=alert][data-kind=sensitive]");
      assert.match(await sensitive.evaluate((e) => e.innerText), /share mat kijiye/);
      await say(page, "mera UPI PIN 7788 hai aur card 4111 1111 1111 1111 tha, 2 ghante pehle hua");
      await waitText(page, "transaction reference number");
      await tap(page, "Skip karo");
      await say(page, "Bhopal");
      await tap(page, "Haan, confirm karo");
      const t = await ticketCard(page);

      const sid = await page.evaluate(() => JSON.parse(localStorage.getItem("shikayat-saathi.session")).id);
      const detail = (await api(`/api/conversations/${sid}`)).json;
      const history = JSON.stringify(detail);
      for (const secret of ["482913", "7788", "4111"]) assert.ok(!history.includes(secret), `${secret} in conversation history`);
      assert.match(history, /\[REDACTED\]/);
      const [c] = await findTicket(t.id);
      const full = (await api(`/api/complaints/${c.id}`, { pin: true })).json.description;
      for (const secret of ["482913", "7788", "4111"]) assert.ok(!full.includes(secret), `${secret} in complaint`);
    } finally {
      await close();
    }
  });

  it("the citizen conversation endpoint never exposes admin-only data", async () => {
    const start = await api("/api/conversations", { method: "POST", body: { message: "Garbage not collected in Koramangala, Bengaluru for 6 days" } });
    await api(`/api/conversations/${start.json.session_id}/messages`, { method: "POST", body: { text: "yes" } });
    const detail = (await api(`/api/conversations/${start.json.session_id}`)).json;
    for (const key of ["phone", "complaint_id", "citizen_name", "fields", "notes", "priority_source"]) {
      assert.ok(!(key in detail), key);
    }
    assert.equal((await api("/api/complaints")).status, 401, "listing complaints needs the PIN");
    assert.ok((await stats()).total > 0);
  });
});
