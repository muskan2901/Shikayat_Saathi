"""Subscribe the four Shikayat voice agents to the voice platform's post-call events (push path).

The voice platform then POSTs every finished call — transcript, recording_url, platform/client analysis, custom args,
tool call logs — to the Shikayat webhook. Needs the backend at a public https URL:

    python3 -I docs/plan/voice-agents/subscribe_events.py https://<hosted-backend> [--dry-run]

Uses the voice platform's agent API (VOICE_API_BASE) (PATCH /agent/v1, operation edit_event_subscriptions) with the workspace API key from
backend/.env; the agent builder has no tool for event subscriptions. The shared secret header comes from
backend/data/.voice_webhook_secret (or VOICE_WEBHOOK_SECRET in backend/.env). Nothing secret is printed.

Until this runs, the backend's pull sync (POST /api/admin/calls/sync, and every CALL_SYNC_INTERVAL_SECONDS)
fetches the same data from the voice platform's API; both paths dedupe on (call_id, event).
"""

import argparse
import json
import pathlib
import sys
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
WEBHOOK_PATH = "/api/v2/webhooks/voice/call-events"
EVENTS = ["all_processing_completed"]  # carries transcript + recording + analysis; one record per call


def env_value(key: str) -> str | None:
    env = REPO / "backend" / ".env"
    for line in env.read_text().splitlines() if env.exists() else []:
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base", help="Public https base URL of the hosted Shikayat backend")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    if not base.startswith("https://") or "example.com" in base:
        raise SystemExit("Give the real public https URL of the hosted backend. The voice platform sends citizen transcripts "
                         "and recordings there, so never a placeholder.")
    api_key = env_value("VOICE_API_KEY")
    api_base = (env_value("VOICE_API_BASE") or "").rstrip("/")
    if not api_base:
        raise SystemExit("VOICE_API_BASE is not set in backend/.env. Add the voice platform's REST API base URL "
                         "(see .env.example) and run again.")
    secret_file = REPO / "backend" / "data" / ".voice_webhook_secret"
    secret = env_value("VOICE_WEBHOOK_SECRET") or (secret_file.read_text().strip() if secret_file.exists() else None)
    if not api_key or not secret:
        raise SystemExit("VOICE_API_KEY (backend/.env) and the webhook secret (backend/data/.voice_webhook_secret) "
                         "are both needed. Start the backend once to generate the secret.")
    agents = json.loads((HERE / "created-agents.json").read_text())
    subscription = {"event_type": EVENTS, "callback_url": base + WEBHOOK_PATH, "method_type": "POST",
                    "headers": {"X-Shikayat-Webhook-Secret": secret, "Content-Type": "application/json"}}
    failures = []
    for flow, info in agents.items():
        body = {"operation": "edit_event_subscriptions", "agent_id": info["agent_id"],
                "event_subscriptions": [subscription]}
        print(f"{flow}: {EVENTS} -> {subscription['callback_url']}")
        if a.dry_run:
            continue
        req = urllib.request.Request(f"{api_base}/agent/v1", data=json.dumps(body).encode(), method="PATCH",
                                     headers={"X-API-KEY": api_key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                print(f"  {r.status} ok")
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:300]
            failures.append(f"{flow}: the voice platform refused the subscription ({e.code}): {msg}")
        except urllib.error.URLError as e:
            failures.append(f"{flow}: couldn't reach the voice platform at {api_base}: {e.reason}. Check the network and retry.")
    if failures:
        print("\nFAILED:\n  " + "\n  ".join(failures))
        sys.exit(1)
    print("\nDry run only: nothing was changed." if a.dry_run else
          "\nDone. Place a test call, then check the complaint's timeline/transcript in the console.")


if __name__ == "__main__":
    main()
