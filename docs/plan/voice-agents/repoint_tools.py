"""Point the Shikayat voice agents' tools at a real backend URL, publish, and verify.

The agents were created with a placeholder base (https://example.com) and a placeholder
X-Shikayat-Key ("PENDING-TUNNEL") because no public URL existed yet. Run this once a tunnel
(or deployment) is up:

    python3 -I docs/plan/voice-agents/repoint_tools.py https://<name>.trycloudflare.com [--dry-run]

It reads:
  - the tool/node definitions from the *.flow.json files next to this script (source of truth),
  - the agent ids from docs/plan/voice-agents/created-agents.json,
  - the agent-builder MCP URL (VOICE_AGENT_BUILDER_MCP_URL, environment or backend/.env),
  - the voice platform API key from backend/.env (VOICE_API_KEY) and the voice key from backend/data/.voice_api_key.
Each tool's url, headers and body params are sent, so renamed params (e.g. provider_call_id) reach the agents too.
Nothing secret is printed.
"""

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
PLACEHOLDER_BASE = "https://example.com"
FLOWS = ("citizen-line", "officer-connect", "officer-followup", "citizen-update")


def env_value(path: pathlib.Path, key: str) -> str:
    for line in path.read_text().splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    raise SystemExit(f"{key} is not set in {path}. Add it (see 06-api-as-built.md) and run again.")


def mcp_url() -> str:
    url = os.environ.get("VOICE_AGENT_BUILDER_MCP_URL") or env_value(REPO / "backend" / ".env", "VOICE_AGENT_BUILDER_MCP_URL")
    if not url.startswith("https://"):
        raise SystemExit(f"VOICE_AGENT_BUILDER_MCP_URL must be the agent builder's https MCP endpoint, got {url!r}.")
    return url


class Mcp:
    def __init__(self, api_key: str, url: str):
        self.api_key, self.url, self.sid = api_key, url, None
        self._post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "shikayat-repoint", "version": "1"}}})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _post(self, body):
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        if self.sid:
            headers["Mcp-Session-Id"] = self.sid
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                raw, self.sid = r.read().decode(), r.headers.get("Mcp-Session-Id") or self.sid
        except urllib.error.HTTPError as e:
            raise SystemExit(f"The agent builder refused the request ({e.code}): {e.read().decode()[:300]}. "
                             "Check VOICE_API_KEY in backend/.env.") from e
        msgs = [json.loads(l[6:]) for l in raw.splitlines() if l.startswith("data: ")]
        return msgs or ([json.loads(raw)] if raw.strip() else [])

    def call(self, tool: str, args: dict) -> dict:
        for m in self._post({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                             "params": {"name": tool, "arguments": args}}):
            if "error" in m:
                raise RuntimeError(f"{tool}: {m['error']}")
            if "result" in m:
                r = m["result"]
                if r.get("isError"):
                    raise RuntimeError(f"{tool}: {r['content'][0]['text']}")
                return r.get("structuredContent") or r
        raise RuntimeError(f"{tool}: empty response from the agent builder")


def substitute(obj, base: str, voice_key: str):
    text = json.dumps(obj).replace("{{SHIKAYAT_API_BASE}}", base).replace("<set at creation>", voice_key)
    return json.loads(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base", help="Public https base URL of the voice gateway, e.g. https://abc.trycloudflare.com")
    ap.add_argument("--dry-run", action="store_true", help="Print what would change; call nothing")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    if not base.startswith("https://") or base == PLACEHOLDER_BASE:
        raise SystemExit("Give the real public https URL of the tunnel/deployment (not the placeholder).")

    agents = json.loads((HERE / "created-agents.json").read_text())
    voice_key = (REPO / "backend" / "data" / ".voice_api_key").read_text().strip()
    mcp = None if a.dry_run else Mcp(env_value(REPO / "backend" / ".env", "VOICE_API_KEY"), mcp_url())
    failures = []

    for flow in FLOWS:
        agent_id = agents[flow]["agent_id"]
        spec = substitute(json.loads((HERE / f"{flow}.flow.json").read_text())["create_flow_agent"], base, voice_key)
        changed = 0
        for node in spec["nodes"]:
            for tool in node.get("tools") or []:
                args = {"agent_id": agent_id, "node": node["name"], "tool_name": tool["tool_name"],
                        "url": tool["url"], "headers": tool.get("headers") or [], "body": tool.get("body") or []}
                print(f"{flow}: tool {node['name']}.{tool['tool_name']} -> {tool['url']}")
                if mcp:
                    try:
                        mcp.call("upsert_flow_node_tool", args)
                        changed += 1
                    except RuntimeError as e:
                        failures.append(str(e))
            if node.get("type") == "action_node" and "action" in node:
                print(f"{flow}: action node {node['name']} -> {node['action'].get('url') or node['action'].get('config', {}).get('url')}")
                if mcp:
                    try:
                        mcp.call("upsert_flow_node", {"agent_id": agent_id,
                                                      "node": {"name": node["name"], "action": node["action"]}})
                        changed += 1
                    except RuntimeError as e:
                        failures.append(str(e))
        if mcp and changed:
            try:
                mcp.call("publish_flow", {"agent_id": agent_id})
                print(f"{flow}: published ({changed} changes)")
            except RuntimeError as e:
                failures.append(str(e))
        if mcp:
            readback = json.dumps(mcp.call("get_flow", {"agent_id": agent_id}))
            left = readback.count(PLACEHOLDER_BASE) + readback.count("PENDING-TUNNEL")
            print(f"{flow}: placeholder references left after publish = {left}")
            if left:
                failures.append(f"{flow}: {left} placeholder references remain; inspect with get_flow")

    if failures:
        print("\nFAILED:\n  " + "\n  ".join(failures))
        sys.exit(1)
    print("\nDone." if mcp else "\nDry run only: nothing was changed.")


if __name__ == "__main__":
    main()
