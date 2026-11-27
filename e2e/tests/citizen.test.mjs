import assert from "node:assert/strict";
import { after, before, describe, it } from "node:test";
import {
  TICKET_DISCLAIMER,
  api,
  bodyText,
  chooseLanguage,
  findTicket,
  hasHorizontalOverflow,
  launch,
  openPage,
  say,
  smallTargets,
  stats,
  tap,
  tapStarter,
  ticketCard,
  waitText,
} from "../lib.mjs";

let browser;
const seen = []; // all rendered text, checked for forbidden content at the end
before(async () => (browser = await launch()));
after(async () => browser?.close());

async function snapshot(page) {
  seen.push(await bodyText(page));
}

async function assertMobileFriendly(page, where) {
  assert.equal(await hasHorizontalOverflow(page), false, `horizontal scroll at ${where}`);
  assert.deepEqual(await smallTargets(page), [], `touch targets under 44px at ${where}`);
}

// The latest summary card (each confirmation round renders a new one).
const summaryText = (page) => page.$$eval("[data-testid=summary-card]", (els) => els.at(-1).innerText);

describe("citizen journeys (real backend, production build, mobile viewport)", () => {
  it("1. Hindi streetlight: location → summary → correction → confirmation → simulated ticket", async () => {
    const { page, errors, close } = await openPage(browser);
    try {
      assert.match(await page.$eval("[data-testid=voice-privacy]", (e) => e.textContent), /Google/);
      await chooseLanguage(page, "हिन्दी");
      const total0 = (await stats()).total;

      await say(page, "मेरी गली की स्ट्रीट लाइट एक महीने से खराब है");
      await waitText(page, "यह समस्या कहाँ है? इलाका या वार्ड, और शहर बताइए।");
      await assertMobileFriendly(page, "Hindi first reply");

      await say(page, "विजय नगर, इंदौर");
      assert.match(await summaryText(page), /जगह\s+विजय नगर, इंदौर/);
      assert.match(await summaryText(page), /कब से\s+1 महीना/);
      assert.equal((await stats()).total, total0, "no complaint before confirmation");

      await say(page, "जगह इंदौर नहीं, भोपाल है");
      await waitText(page, "बदल दिया: जगह अब विजय नगर, भोपाल है।");
      assert.match(await summaryText(page), /जगह\s+विजय नगर, भोपाल/);
      assert.equal((await stats()).total, total0, "still nothing created after correction");
      await assertMobileFriendly(page, "Hindi summary");

      await tap(page, "हाँ, पुष्टि करें");
      const t = await ticketCard(page);
      assert.match(t.id, /^SIM-SS-\d{8}-\d{4,}$/);
      assert.equal(t.disclaimer, TICKET_DISCLAIMER);
      assert.match(t.text, /किसी भी सरकारी विभाग को नहीं भेजी गई है/);
      assert.equal((await stats()).total, total0 + 1);
      await assertMobileFriendly(page, "ticket");
      await snapshot(page);

      const [c] = await findTicket(t.id);
      assert.equal(c.language, "hi");
      assert.equal(c.location, "विजय नगर, भोपाल");
      assert.equal(c.subcategory, "streetlight");
      assert.equal(c.status, "new");
      assert.equal(c.simulated, true);
      assert.deepEqual(errors, []);
    } finally {
      await close();
    }
  });

  it("2. electricity bill: relevant details only → summary → confirmation → ticket", async () => {
    const { page, close } = await openPage(browser);
    try {
      await tapStarter(page, "Bijli ka galat bill");
      await waitText(page, "Aapka bijli consumer number kya hai?");
      await waitText(page, "Optional");
      await tap(page, "Skip karo");
      await waitText(page, "Yeh problem kis area ya ward mein hai?");
      await say(page, "Malviya Nagar, Jaipur");
      const summary = await summaryText(page);
      assert.match(summary, /Galat bijli bill/);
      assert.match(summary, /Consumer number\s+Nahi diya/);
      assert.match(summary, /Bill ka mahina\s+This month/);
      assert.doesNotMatch(summary, /Kab se/, "duration is not asked for a billing dispute");
      await tap(page, "Haan, confirm karo");
      const t = await ticketCard(page);
      assert.equal(t.disclaimer, TICKET_DISCLAIMER);
      const [c] = await findTicket(t.id);
      assert.equal(c.category, "electricity");
      assert.equal(c.subcategory, "billing");
      assert.equal(c.priority, "medium");
      await snapshot(page);
    } finally {
      await close();
    }
  });

  it("3. UPI fraud: 1930 and cybercrime.gov.in guidance first, then the complaint flow", async () => {
    const { page, close } = await openPage(browser);
    try {
      await tapStarter(page, "UPI fraud");
      const alert = await page.waitForSelector("[role=alert][data-kind=cyber_fraud]");
      const links = await alert.$$eval("a", (as) => as.map((a) => a.getAttribute("href")));
      assert.ok(links.includes("tel:1930"));
      assert.ok(links.includes("https://cybercrime.gov.in/"));
      // Guidance is rendered before the first question.
      const order = await page.evaluate(() => {
        const a = document.querySelector("[role=alert][data-kind=cyber_fraud]");
        const q = [...document.querySelectorAll("[data-testid=assistant-message] p")].find((p) => p.textContent.includes("Yeh kab hua?"));
        return a.compareDocumentPosition(q) & Node.DOCUMENT_POSITION_FOLLOWING;
      });
      assert.ok(order, "safety alert appears before the question");
      assert.match(await bodyText(page), /freeze nahi kar sakta/);

      await say(page, "2 ghante pehle hua");
      await waitText(page, "transaction reference number");
      assert.doesNotMatch(await bodyText(page), /OTP (batao|bataiye)|PIN (batao|bataiye)|password/i);
      await tap(page, "Skip karo");
      await say(page, "Pune");
      assert.match(await summaryText(page), /Amount\s+₹15,000/);
      await tap(page, "Haan, confirm karo");
      const t = await ticketCard(page);
      assert.match(t.text, /High/);
      assert.match(t.text, /1930/);
      assert.equal(t.disclaimer, TICKET_DISCLAIMER);
      const [c] = await findTicket(t.id);
      assert.equal(c.priority, "high");
      assert.ok(c.incident_at);
      await snapshot(page);
    } finally {
      await close();
    }
  });

  it("4. live electrical hazard: immediate safety and emergency guidance", async () => {
    const { page, close } = await openPage(browser);
    try {
      await chooseLanguage(page, "हिन्दी");
      await say(page, "हमारी गली में बिजली का नंगा तार लटक रहा है");
      const alert = await page.waitForSelector("[role=alert][data-kind=hazard]");
      const text = await alert.evaluate((e) => e.innerText);
      assert.match(text, /दूर रहें/);
      assert.match(text, /112/);
      assert.match(text, /बिजली बिल पर छपा/);
      assert.doesNotMatch(text, /1912/);
      assert.ok(await alert.$("a[href='tel:112']"), "one-tap 112 call button");
      await snapshot(page);
    } finally {
      await close();
    }
    const second = await openPage(browser);
    try {
      await chooseLanguage(second.page, "English");
      await say(second.page, "A child got an electric shock from a fallen wire and is hurt");
      const alert = await second.page.waitForSelector("[role=alert][data-kind=hazard]");
      assert.match(await alert.evaluate((e) => e.innerText), /call 112 now/);
      await snapshot(second.page);
    } finally {
      await second.close();
    }
  });

  it("5. waterlogging: full conversation to a ticket", async () => {
    const { page, close } = await openPage(browser);
    try {
      await tapStarter(page, "Paani bharna");
      await waitText(page, "Yeh problem kis area ya ward mein hai?");
      await say(page, "Sector 14, Gurugram");
      assert.match(await summaryText(page), /Paani bharna/);
      await tap(page, "Haan, confirm karo");
      const t = await ticketCard(page);
      assert.equal(t.disclaimer, TICKET_DISCLAIMER);
      const [c] = await findTicket(t.id);
      assert.equal(c.subcategory, "waterlogging");
      assert.equal(c.location, "Sector 14, Gurugram");
    } finally {
      await close();
    }
  });

  it("6. cancel before confirmation creates no ticket (button and spoken/typed)", async () => {
    const total0 = (await stats()).total;
    const a = await openPage(browser);
    try {
      await tapStarter(a.page, "Street light kharab");
      await say(a.page, "Vijay Nagar, Indore");
      await tap(a.page, "Cancel karo");
      await waitText(a.page, "Koi ticket nahi bana");
      assert.equal(await a.page.$("[data-testid=ticket-id]"), null);
    } finally {
      await a.close();
    }
    const b = await openPage(browser);
    try {
      await tapStarter(b.page, "UPI fraud");
      await say(b.page, "cancel karo");
      await waitText(b.page, "Koi ticket nahi bana");
    } finally {
      await b.close();
    }
    assert.equal((await stats()).total, total0);
  });

  it("7. reload during an unfinished complaint recovers the session", async () => {
    const { page, close } = await openPage(browser);
    try {
      await tapStarter(page, "UPI fraud");
      await say(page, "2 ghante pehle hua");
      const stored = await page.evaluate(() => JSON.parse(localStorage.getItem("shikayat-saathi.session")).id);
      await page.reload({ waitUntil: "networkidle0" });
      await waitText(page, "transaction reference number");
      const text = await bodyText(page);
      assert.match(text, /15,000 rupaye kat gaye/, "earlier citizen message restored");
      assert.match(text, /National Cyber Crime Helpline 1930/, "safety notice restored");
      assert.equal(await page.$("[role=alert]"), null, "restored notices are not re-announced");
      assert.equal(await page.evaluate(() => JSON.parse(localStorage.getItem("shikayat-saathi.session")).id), stored);
      // Continue after recovery.
      await tap(page, "Skip karo");
      await say(page, "Pune");
      await tap(page, "Haan, confirm karo");
      const t = await ticketCard(page);
      await page.reload({ waitUntil: "networkidle0" });
      const again = await ticketCard(page);
      assert.equal(again.id, t.id);
      assert.equal(again.disclaimer, TICKET_DISCLAIMER, "disclaimer shown on the restored ticket too");
    } finally {
      await close();
    }
  });

  it("8. double confirmation never creates duplicate tickets", async () => {
    const { page, close } = await openPage(browser);
    try {
      await tapStarter(page, "Paani bharna");
      await say(page, "Ward 5, Patna");
      const total0 = (await stats()).total;
      const [confirm] = (await page.$$("xpath/.//button[normalize-space(.)='Haan, confirm karo']")).slice(-1);
      await confirm.evaluate((e) => e.scrollIntoView({ block: "center" }));
      // Two very fast taps on the same button.
      await confirm.evaluate((e) => {
        e.click();
        e.click();
      });
      const t = await ticketCard(page);
      const sid = await page.evaluate(() => JSON.parse(localStorage.getItem("shikayat-saathi.session")).id);
      // A retried "yes" (e.g. flaky network) replays the same ticket.
      const replay = await api(`/api/conversations/${sid}/messages`, { method: "POST", body: { text: "haan" } });
      assert.equal(replay.status, 200);
      assert.equal(replay.json.ticket.ticket_id, t.id);
      assert.equal(replay.json.ticket.disclaimer, TICKET_DISCLAIMER);
      assert.equal((await stats()).total, total0 + 1);
      assert.equal((await findTicket(t.id)).length, 1);
    } finally {
      await close();
    }
  });

  it("8b. concurrent confirmations from two clients create one ticket", async () => {
    const start = await api("/api/conversations", { method: "POST", body: { message: "Garbage not collected in Koramangala, Bengaluru for 6 days" } });
    assert.equal(start.json.state, "awaiting_confirmation");
    const total0 = (await stats()).total;
    const sid = start.json.session_id;
    const results = await Promise.all(
      Array.from({ length: 5 }, () => api(`/api/conversations/${sid}/messages`, { method: "POST", body: { text: "yes" } })),
    );
    const ids = new Set(results.filter((r) => r.status === 200).map((r) => r.json.ticket?.ticket_id).filter(Boolean));
    assert.ok(results.every((r) => r.status === 200 || r.status === 409), results.map((r) => r.status).join());
    assert.equal(ids.size, 1);
    assert.equal((await stats()).total, total0 + 1);
  });

  it("9. no complaint exists until the explicit confirmation", async () => {
    const total0 = (await stats()).total;
    const { page, close } = await openPage(browser);
    try {
      await tapStarter(page, "Street light kharab");
      await say(page, "Vijay Nagar, Indore");
      await say(page, "repeat karo");
      await say(page, "hmm, pata nahi");
      await say(page, "samajh nahi aaya");
      assert.equal((await stats()).total, total0, "unclear replies and repeats do not confirm");
      await tap(page, "Haan, confirm karo");
      await ticketCard(page);
      assert.equal((await stats()).total, total0 + 1);
    } finally {
      await close();
    }
  });

  it("text input works with no speech recognition, and the layout fits a 320px phone", async () => {
    const { page, close } = await openPage(browser, { viewport: { width: 320, height: 640, isMobile: true, hasTouch: true } });
    try {
      await page.evaluate(() => {
        delete window.webkitSpeechRecognition;
        delete window.SpeechRecognition;
      });
      await page.reload({ waitUntil: "networkidle0" });
      await page.evaluateOnNewDocument(() => {
        delete window.webkitSpeechRecognition;
        delete window.SpeechRecognition;
      });
      await page.reload({ waitUntil: "networkidle0" });
      const mic = await page.$("button[aria-describedby=mic-status]");
      assert.equal(await mic.evaluate((b) => b.disabled), true);
      await say(page, "Street light kharab hai");
      await waitText(page, "Yeh problem kis area ya ward mein hai?");
      assert.equal(await hasHorizontalOverflow(page), false);
    } finally {
      await close();
    }
  });

  it("no rendered page ever presents 1912 or claims a real submission", () => {
    const all = seen.join("\n");
    assert.ok(all.length > 1000);
    assert.doesNotMatch(all, /1912/);
    assert.doesNotMatch(all, /has been submitted to|forwarded to the department|registered with the (police|department)/i);
  });
});
