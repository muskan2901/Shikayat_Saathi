import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminApp from "./AdminApp";
import { IDLE_MS, SESSION_KEY } from "./session";
import {
  LIST_ROUTE,
  type PriorityEvent,
  SESSION_ROUTE,
  STATS_ROUTE,
  TEST_PIN,
  complaint,
  draft,
  history,
  page,
  server,
  stats,
} from "./testServer";
import type { Complaint, StatusEvent } from "./types";

function at(path: string) {
  window.history.replaceState(null, "", path);
}
function signedIn(pin = TEST_PIN, expiresAt = Date.now() + IDLE_MS) {
  sessionStorage.setItem(SESSION_KEY, JSON.stringify({ pin, expiresAt }));
}
const dataCalls = <T extends { path: string }>(calls: T[]) => calls.filter((c) => c.path !== "/admin/session");

beforeEach(() => {
  sessionStorage.clear();
  at("/admin");
});
afterEach(() => vi.useRealTimers());

// ======================================================================= authentication

describe("admin login", () => {
  it("shows only the sign-in form and makes no data requests before login", () => {
    const calls = server([SESSION_ROUTE, STATS_ROUTE()]);
    render(<AdminApp />);
    expect(screen.getByRole("heading", { name: "Admin sign in" })).toBeInTheDocument();
    expect(screen.getByLabelText("Admin PIN")).toHaveAttribute("type", "password");
    expect(calls).toHaveLength(0);
    expect(screen.queryByText(/Sunita|SIM-SS/)).not.toBeInTheDocument();
  });

  it("deep links are protected too", () => {
    at("/admin/complaints/1");
    const calls = server([SESSION_ROUTE]);
    render(<AdminApp />);
    expect(screen.getByRole("heading", { name: "Admin sign in" })).toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it("signs in with the server's PIN via X-Admin-Pin and loads the dashboard", async () => {
    const calls = server([SESSION_ROUTE, STATS_ROUTE(), LIST_ROUTE(() => page([complaint()]))]);
    render(<AdminApp />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Admin PIN"), TEST_PIN);
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(calls[0]).toMatchObject({ method: "GET", path: "/admin/session", pin: TEST_PIN });
    expect(dataCalls(calls).every((c) => c.pin === TEST_PIN)).toBe(true);
    expect(JSON.parse(sessionStorage.getItem(SESSION_KEY)!).pin).toBe(TEST_PIN);
    // Sent only as a header: never in a URL (which ends up in logs and history).
    for (const c of calls) expect(`${c.path}?${c.params}`).not.toContain(TEST_PIN);
    expect(window.location.href).not.toContain(TEST_PIN);
  });

  it("rejects an incorrect PIN without loading any data", async () => {
    const calls = server([SESSION_ROUTE, STATS_ROUTE()]);
    render(<AdminApp />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Admin PIN"), "0000");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect PIN");
    expect(screen.getByLabelText("Admin PIN")).toHaveValue("");
    expect(screen.getByLabelText("Admin PIN")).toHaveAttribute("aria-invalid", "true");
    expect(dataCalls(calls)).toHaveLength(0);
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it("explains a lockout after too many attempts", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Too many" }), { status: 429 })));
    render(<AdminApp />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Admin PIN"), "1111{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many incorrect attempts");
  });

  it("restores a valid session without asking again", async () => {
    signedIn();
    server([STATS_ROUTE(), LIST_ROUTE(() => page([]))]);
    render(<AdminApp />);
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
  });

  it("an expired session goes back to sign-in with an explanation and no data requests", () => {
    signedIn(TEST_PIN, Date.now() - 1);
    const calls = server([STATS_ROUTE()]);
    render(<AdminApp />);
    expect(screen.getByRole("status")).toHaveTextContent("expired after 30 minutes");
    expect(calls).toHaveLength(0);
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it("locks itself after the idle timeout while open", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    signedIn();
    server([STATS_ROUTE(), LIST_ROUTE(() => page([]))]);
    render(<AdminApp />);
    await screen.findByRole("heading", { name: "Dashboard" });
    act(() => vi.advanceTimersByTime(IDLE_MS + 31_000));
    expect(await screen.findByRole("heading", { name: "Admin sign in" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("expired");
  });

  it("a 401 during use (PIN changed on the server) signs out", async () => {
    signedIn("9999"); // stale PIN
    server([STATS_ROUTE(), LIST_ROUTE(() => page([]))]);
    render(<AdminApp />);
    expect(await screen.findByRole("heading", { name: "Admin sign in" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("no longer accepts this PIN");
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it("logout clears the session and hides data", async () => {
    signedIn();
    server([STATS_ROUTE(), LIST_ROUTE(() => page([complaint()]))]);
    render(<AdminApp />);
    await screen.findByText("SIM-SS-20251127-0001");
    await userEvent.setup().click(screen.getAllByRole("button", { name: "Log out" })[0]);
    expect(screen.getByRole("heading", { name: "Admin sign in" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("signed out");
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
    expect(screen.queryByText("SIM-SS-20251127-0001")).not.toBeInTheDocument();
  });

  it("the PIN is never hardcoded in admin source code", () => {
    const sources = import.meta.glob<string>(["./*.{ts,tsx}", "../*.{ts,tsx}", "!./*.test.tsx", "!./testServer.ts", "!../*.test.tsx"], {
      query: "?raw",
      import: "default",
      eager: true,
    });
    expect(Object.keys(sources).length).toBeGreaterThan(10);
    for (const [file, src] of Object.entries(sources)) expect(src, file).not.toMatch(/["'`]1234["'`]/);
  });
});

// ======================================================================= dashboard

describe("dashboard", () => {
  it("shows counts from the stats API, not fixed numbers", async () => {
    signedIn();
    server([STATS_ROUTE(stats({ total: 37, open_critical: 4, by_status: { ...stats().by_status, new: 11, in_progress: 6, resolved: 9 },
      by_priority: { critical: 5, high: 1, medium: 2, low: 29 } })), LIST_ROUTE(() => page([]))]);
    render(<AdminApp />);
    expect(await screen.findByTestId("stat-Total")).toHaveTextContent("37");
    expect(screen.getByTestId("stat-New")).toHaveTextContent("11");
    expect(screen.getByTestId("stat-Critical")).toHaveTextContent("5");
    expect(screen.getByText("Critical (all statuses)")).toBeInTheDocument();
    expect(screen.getByTestId("stat-open-critical")).toHaveTextContent("4 still open");
    expect(screen.getByTestId("stat-In progress")).toHaveTextContent("6");
    expect(screen.getByTestId("stat-Resolved")).toHaveTextContent("9");
    expect(screen.getByText(/4 open critical complaints \(not yet resolved, rejected or closed\)/)).toBeInTheDocument();
    const byCat = screen.getByRole("table", { name: "By category" });
    expect(within(byCat).getByRole("row", { name: /Municipal 5/ })).toBeInTheDocument();
    const byPrio = screen.getByRole("table", { name: "By priority" });
    expect(within(byPrio).getByRole("row", { name: /Low 29/ })).toBeInTheDocument();
  });

  it("shows an error with retry when stats fail", async () => {
    signedIn();
    let fail = true;
    server([["GET", /^\/admin\/stats$/, () => (fail ? { status: 500, body: { detail: "Database unavailable" } } : { body: stats() })],
      LIST_ROUTE(() => page([]))]);
    render(<AdminApp />);
    expect(await screen.findByText("Database unavailable")).toBeInTheDocument();
    fail = false;
    await userEvent.setup().click(screen.getAllByRole("button", { name: "Try again" })[0]);
    expect(await screen.findByTestId("stat-Total")).toHaveTextContent("14");
  });

  it("is clearly marked as simulated data", async () => {
    signedIn();
    server([STATS_ROUTE(), LIST_ROUTE(() => page([]))]);
    render(<AdminApp />);
    await screen.findByRole("heading", { name: "Dashboard" });
    expect(screen.getByRole("note")).toHaveTextContent("SIMULATED DATA");
    expect(screen.getByRole("note")).toHaveTextContent("not been submitted to any government department");
  });
});

// ======================================================================= list

const many = (n: number, offset = 0) =>
  Array.from({ length: n }, (_, i) => complaint({ id: offset + i + 1, ticket_id: `SIM-SS-20251127-${String(offset + i + 1).padStart(4, "0")}` }));

describe("complaints list", () => {
  beforeEach(() => {
    signedIn();
    at("/admin/complaints");
  });

  it("shows the required columns from the listing API", async () => {
    const calls = server([LIST_ROUTE(() => page([complaint(), complaint({ id: 2, ticket_id: "SIM-SS-20251127-0002",
      category: "cyber_fraud", subcategory: "upi_fraud", priority: "critical", status: "in_progress", citizen_name: "Priya", location: "Kothrud, Pune" })]))]);
    render(<AdminApp />);
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(
      ["Ticket ID", "Category", "Subcategory", "Citizen", "Location", "Priority", "Status", "Created"]);
    const row = within(table).getByRole("row", { name: /SIM-SS-20251127-0002/ });
    for (const t of ["Cyber fraud", "Upi fraud", "Priya", "Kothrud, Pune", "Critical", "In progress", "27 Nov 2025"]) {
      expect(within(row).getByText(t)).toBeInTheDocument();
    }
    expect(within(row).getByRole("link", { name: "SIM-SS-20251127-0002" })).toHaveAttribute("href", "/admin/complaints/2");
    expect(calls[0].params.get("limit")).toBe("20");
    expect(calls[0].params.get("offset")).toBe("0");
    expect(screen.getByText("Showing 1–2 of 2")).toBeInTheDocument();
  });

  it("sends category, status and priority filters and resets to page 1", async () => {
    const calls = server([LIST_ROUTE(() => page([complaint()]))]);
    at("/admin/complaints?page=3");
    render(<AdminApp />);
    const user = userEvent.setup();
    await screen.findByRole("table");
    await user.selectOptions(screen.getByLabelText("Category"), "electricity");
    await user.selectOptions(screen.getByLabelText("Status"), "new");
    await user.selectOptions(screen.getByLabelText("Priority"), "critical");
    await waitFor(() => expect(calls.at(-1)!.params.get("priority")).toBe("critical"));
    const last = calls.at(-1)!.params;
    expect(last.get("category")).toBe("electricity");
    expect(last.get("status")).toBe("new");
    expect(last.get("offset")).toBe("0");
    expect(window.location.search).toContain("category=electricity");
  });

  it("searches by ticket ID or location (debounced)", async () => {
    const calls = server([LIST_ROUTE((req) => page(req.params.get("q") ? [complaint({ location: "Kothrud, Pune" })] : many(2)))]);
    render(<AdminApp />);
    const user = userEvent.setup();
    await screen.findByRole("table");
    await user.type(screen.getByLabelText("Search ticket ID or location"), "Pune");
    await waitFor(() => expect(calls.at(-1)!.params.get("q")).toBe("Pune"));
    expect(calls.filter((c) => c.params.get("q")).length).toBe(1); // one request, not one per keystroke
    expect(await screen.findByText("Kothrud, Pune")).toBeInTheDocument();
  });

  it("paginates with offset", async () => {
    const calls = server([LIST_ROUTE((req) => {
      const offset = Number(req.params.get("offset"));
      return page(many(offset === 0 ? 20 : 5, offset), 25, offset);
    })]);
    render(<AdminApp />);
    const user = userEvent.setup();
    expect(await screen.findByText("Showing 1–20 of 25")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "← Previous" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Next →" }));
    expect(await screen.findByText("Showing 21–25 of 25")).toBeInTheDocument();
    expect(calls.at(-1)!.params.get("offset")).toBe("20");
    expect(screen.getByText("Page 2 of 2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next →" })).toBeDisabled();
  });

  it("shows loading, empty and error states", async () => {
    let mode: "empty" | "error" = "empty";
    server([["GET", /^\/complaints$/, () => (mode === "error" ? { status: 500, body: { detail: "Server error" } } : { body: page([]) })]]);
    render(<AdminApp />);
    expect(screen.getByText("Loading complaints…")).toBeInTheDocument();
    expect(await screen.findByText("No complaints match.")).toBeInTheDocument();
    mode = "error";
    await userEvent.setup().selectOptions(screen.getByLabelText("Status"), "closed");
    expect(await screen.findByText("Server error")).toBeInTheDocument();
  });
});

// ======================================================================= details

function detailServer(initial: Complaint, opts: { history?: StatusEvent[]; priorityHistory?: PriorityEvent[] } = {}) {
  let current = initial;
  let hist = opts.history ?? history();
  let phist = opts.priorityHistory ?? [];
  const calls = server([
    ["GET", /^\/complaints\/(\d+)$/, (_r, m) => (Number(m[1]) === current.id ? { body: current } : { status: 404, body: { detail: "nf" } })],
    ["GET", /^\/complaints\/\d+\/history$/, () => ({ body: hist })],
    ["GET", /^\/complaints\/\d+\/priority-history$/, () => ({ body: phist })],
    ["PATCH", /^\/complaints\/\d+\/status$/, (req) => {
      const { status, note } = req.body as { status: Complaint["status"]; note: string };
      if (!current.allowed_transitions.includes(status)) {
        return { status: 409, body: { detail: `Cannot change status from '${current.status}' to '${status}'` } };
      }
      hist = [...hist, { id: hist.length + 1, complaint_id: current.id, old_status: current.status, new_status: status, note,
        changed_at: "2025-11-28T06:00:00Z", changed_by: "admin" }];
      current = { ...current, status, allowed_transitions: status === "acknowledged" ? ["in_progress", "escalated", "rejected"] : [] };
      return { body: current };
    }],
    ["PATCH", /^\/complaints\/\d+\/priority$/, (req) => {
      const { priority, reason } = req.body as { priority: Complaint["priority"]; reason: string };
      phist = [...phist, { id: 1, complaint_id: current.id, old_priority: current.priority, new_priority: priority,
        old_source: current.priority_source, reason, changed_at: "2025-11-28T06:00:00Z", changed_by: "admin" }];
      current = { ...current, priority, priority_source: "admin" };
      return { body: current };
    }],
    ["POST", /^\/complaints\/\d+\/escalation-draft$/, () => ({ body: draft(current) })],
  ]);
  return { calls, get current() { return current; } };
}

describe("complaint details", () => {
  beforeEach(() => {
    signedIn();
    at("/admin/complaints/1");
  });

  it("shows the full record, history and the simulated disclaimer", async () => {
    detailServer(complaint());
    render(<AdminApp />);
    expect(await screen.findByRole("heading", { level: 1, name: "SIM-SS-20251127-0001" })).toBeInTheDocument();
    expect(screen.getByTestId("description")).toHaveTextContent("Meri gali ki street light ek mahine se band hai.");
    expect(screen.getByTestId("description")).toHaveTextContent("Details collected by Shikayat Saathi");
    for (const t of ["Sunita Verma", "+919000000001", "Vijay Nagar, Indore, Madhya Pradesh", "Ward 37", "Hinglish"]) {
      expect(screen.getByText(t)).toBeInTheDocument();
    }
    expect(screen.getAllByText("Set by rules").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/27 Nov 2025, 10:30 am IST/i).length).toBe(3); // created, updated, history; in IST
    expect(within(screen.getByTestId("status-history")).getByText("Simulated complaint created")).toBeInTheDocument();
    expect(screen.getByTestId("complaint-disclaimer")).toHaveTextContent("SIMULATED – NOT SUBMITTED TO ANY GOVERNMENT DEPARTMENT");
    expect(screen.getByText(/has not been overridden/)).toBeInTheDocument();
  });

  it("shows a not-found message for an unknown id", async () => {
    at("/admin/complaints/999");
    detailServer(complaint());
    render(<AdminApp />);
    expect(await screen.findByText("Complaint 999 was not found.")).toBeInTheDocument();
  });

  it("offers only the transitions the backend allows, requires a note, then refreshes", async () => {
    const fake = detailServer(complaint());
    render(<AdminApp />);
    const user = userEvent.setup();
    const select = await screen.findByLabelText("New status");
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual(
      ["Choose…", "Acknowledged", "In progress", "Rejected"]);

    await user.selectOptions(select, "acknowledged");
    await user.click(screen.getByRole("button", { name: "Update status" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Add a note");
    expect(fake.calls.some((c) => c.method === "PATCH")).toBe(false);

    await user.type(screen.getByLabelText("Note (required)"), "Forwarded to ward office");
    await user.click(screen.getByRole("button", { name: "Update status" }));
    expect(await screen.findByText("Status changed to Acknowledged.")).toBeInTheDocument();
    expect(fake.calls.find((c) => c.method === "PATCH")).toMatchObject({
      path: "/complaints/1/status", body: { status: "acknowledged", note: "Forwarded to ward office" }, pin: TEST_PIN });
    // refreshed from the server
    expect(within(screen.getByTestId("status-history")).getByText("Forwarded to ward office")).toBeInTheDocument();
    expect(within(screen.getByLabelText("New status")).getAllByRole("option").map((o) => o.textContent)).toEqual(
      ["Choose…", "In progress", "Escalated", "Rejected"]);
    expect(fake.calls.filter((c) => c.method === "GET" && c.path === "/complaints/1")).toHaveLength(2);
  });

  it("shows the backend's error for an invalid transition (e.g. changed elsewhere)", async () => {
    // The page offers "resolved", but the server has moved on and rejects it.
    detailServer(complaint({ status: "new", allowed_transitions: ["acknowledged"] }));
    const stale = complaint({ allowed_transitions: ["resolved"] });
    vi.mocked(fetch).mockImplementationOnce(async () => new Response(JSON.stringify(stale), { status: 200 }));
    render(<AdminApp />);
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("New status"), "resolved");
    await user.type(screen.getByLabelText("Note (required)"), "Done");
    await user.click(screen.getByRole("button", { name: "Update status" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot change status from 'new' to 'resolved'");
  });

  it("a closed complaint offers no status changes", async () => {
    detailServer(complaint({ status: "closed", allowed_transitions: [] }));
    render(<AdminApp />);
    expect(await screen.findByText(/Closed is final/)).toBeInTheDocument();
    expect(screen.queryByLabelText("New status")).not.toBeInTheDocument();
  });

  it("priority override requires a reason and shows it in the history", async () => {
    const fake = detailServer(complaint());
    render(<AdminApp />);
    const user = userEvent.setup();
    const select = await screen.findByLabelText("Override priority");
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).not.toContain("Medium"); // current
    await user.selectOptions(select, "critical");
    await user.click(screen.getByRole("button", { name: "Override priority" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Give a reason");
    await user.type(screen.getByLabelText("Reason (required)"), "Outside a hospital gate");
    await user.click(screen.getByRole("button", { name: "Override priority" }));
    expect(await screen.findByText("Priority changed to Critical.")).toBeInTheDocument();
    expect(fake.calls.find((c) => c.path === "/complaints/1/priority")?.body).toEqual({ priority: "critical", reason: "Outside a hospital gate" });
    expect(screen.getAllByText("Admin override").length).toBeGreaterThan(0);
    expect(within(screen.getByTestId("priority-history")).getByText("Reason: Outside a hospital gate")).toBeInTheDocument();
  });

  it("generates an escalation draft with the DRAFT banner", async () => {
    const fake = detailServer(complaint());
    render(<AdminApp />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Generate escalation draft" }));
    const doc = await screen.findByRole("article", { name: "Escalation draft" });
    expect(within(doc).getByTestId("draft-banner")).toHaveTextContent("DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT");
    expect(within(doc).getByTestId("draft-body")).toHaveTextContent("Vijay Nagar, Indore");
    expect(within(doc).getByText(/Request for action on complaint SIM-SS-20251127-0001/)).toBeInTheDocument();
    expect(fake.calls.find((c) => c.method === "POST")).toMatchObject({ path: "/complaints/1/escalation-draft", body: {} });
    expect(screen.queryByRole("button", { name: /send|email|submit/i })).not.toBeInTheDocument();
  });

  it("passes custom recipient and action to the draft API", async () => {
    const fake = detailServer(complaint());
    render(<AdminApp />);
    const user = userEvent.setup();
    await user.click(await screen.findByText("Customise (optional)"));
    await user.type(screen.getByLabelText("Recipient"), "Zonal Officer, Zone 4");
    await user.type(screen.getByLabelText("Requested action"), "Fix within 48 hours");
    await user.click(screen.getByRole("button", { name: "Generate escalation draft" }));
    await screen.findByRole("article", { name: "Escalation draft" });
    expect(fake.calls.find((c) => c.method === "POST")?.body).toEqual({ recipient: "Zonal Officer, Zone 4", requested_action: "Fix within 48 hours" });
  });
});

// ======================================================================= navigation & a11y

describe("navigation", () => {
  it("sidebar links navigate between pages and mark the current one", async () => {
    signedIn();
    server([STATS_ROUTE(), LIST_ROUTE(() => page([complaint()]))]);
    render(<AdminApp />);
    const user = userEvent.setup();
    await screen.findByRole("heading", { name: "Dashboard" });
    const nav = screen.getByRole("navigation", { name: "Admin" });
    expect(within(nav).getByRole("link", { name: /Dashboard/ })).toHaveAttribute("aria-current", "page");
    await user.click(within(nav).getByRole("link", { name: /Complaints/ }));
    expect(await screen.findByRole("heading", { name: "Complaints" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/admin/complaints");
    expect(within(nav).getByRole("link", { name: /Complaints/ })).toHaveAttribute("aria-current", "page");
  });
});
