"""Export the routes the voice agents call into backend/app/national/voice_tools.json.

The backend serves this file at GET /api/v2/voice/routes. Re-run after changing gen_flows.py or
re-creating the agents:

    python3 -I docs/plan/voice-agents/export_manifest.py
"""

import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[2] / "backend" / "app" / "national" / "voice_tools.json"
FLOWS = ("citizen-line", "officer-connect", "officer-followup", "citizen-update")
PLACEHOLDER = "{{SHIKAYAT_API_BASE}}"


def source(param: dict) -> str:
    kind = param["type"]
    if kind == "dynamic":
        return "llm"
    if kind == "static":
        return "static" if param["key"] != "X-Shikayat-Key" else "static (voice key)"
    return param.get("value") or kind  # e.g. call_data.from_number, custom_args.action_token


def main():
    agents = json.loads((HERE / "created-agents.json").read_text())
    routes: dict[tuple[str, str], dict] = {}
    for flow in FLOWS:
        spec = json.loads((HERE / f"{flow}.flow.json").read_text())["create_flow_agent"]
        for node in spec["nodes"]:
            tools = [(t["tool_name"], t) for t in node.get("tools") or []]
            if node.get("type") == "action_node" and "action" in node:
                tools.append((f"{node['name']} (action node)", node["action"]))
            for tool_name, tool in tools:
                url = tool["url"]
                if not url.startswith(PLACEHOLDER):
                    raise SystemExit(f"{flow}/{node['name']}/{tool_name}: url {url!r} does not start with {PLACEHOLDER}")
                path, method = url[len(PLACEHOLDER):], tool.get("method", "POST")
                entry = routes.setdefault((method, path), {"method": method, "path": path, "used_by": [], "params": {}})
                entry["used_by"].append({"agent": spec["agent_name"], "agent_id": agents[flow]["agent_id"],
                                         "node": node["name"], "tool": tool_name})
                for p in tool.get("body") or []:
                    entry["params"].setdefault(p["key"], source(p))
    out = {
        "_generated_by": "docs/plan/voice-agents/export_manifest.py from docs/plan/voice-agents/*.flow.json + created-agents.json",
        "workspace_id": next(iter(agents.values()))["workspace"],
        "agents": {flow: {"agent_id": a["agent_id"]} for flow, a in agents.items()},
        "routes": [{**r, "params": [{"key": k, "source": s} for k, s in r["params"].items()]}
                   for r in sorted(routes.values(), key=lambda r: r["path"])],
    }
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({len(out['routes'])} routes, {sum(len(r['used_by']) for r in out['routes'])} tool uses)")


if __name__ == "__main__":
    main()
