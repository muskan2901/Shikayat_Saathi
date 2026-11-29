"""Build + lint each Shikayat flow JSON with the agent builder's own code, offline (no network).

Usage (from the agent-builder MCP app's checkout, so its package is importable):
    VOICE_AGENT_BUILDER_PACKAGE=<its python package> uv run python <this file> <flow.json>...
"""

import importlib
import json
import os
import re
import sys
from pathlib import Path

PKG = os.environ.get("VOICE_AGENT_BUILDER_PACKAGE")
if not PKG:
    raise SystemExit("Set VOICE_AGENT_BUILDER_PACKAGE to the agent builder's Python package name and run again.")
try:
    build_mod = importlib.import_module(f"{PKG}.flows.build")
    graph_mod = importlib.import_module(f"{PKG}.flows.graph")
    analysis_mod = importlib.import_module(f"{PKG}.tools.analysis")
except ImportError as exc:
    raise SystemExit(f"Couldn't import the agent builder package {PKG!r} ({exc}). Run this from its checkout "
                     "with `uv run`.") from exc
EdgeInput, NodeInput, create_payload = build_mod.EdgeInput, build_mod.NodeInput, build_mod.create_payload
lint, summarize = graph_mod.lint, graph_mod.summarize
AnalysisFieldInput = analysis_mod.AnalysisFieldInput

print("imported:", build_mod.__file__)

TOOL_MENTION = re.compile(r"@\|\|([A-Za-z0-9_-]+)\|\|")
STATE_TOKEN = re.compile(r"\[\{([A-Za-z_][A-Za-z0-9_.]*)\}\]")
CUSTOM_VAR = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def check(path: Path) -> int:
    raw = path.read_bytes()
    doc = json.loads(raw)
    args = doc["create_flow_agent"]
    print(f"\n=== {path.name} ({len(raw)} bytes) — {args['agent_name']} ===")
    nodes = [NodeInput(**n) for n in args["nodes"]]  # pydantic: field types, lengths, ParamInput types
    edges = [EdgeInput(**e) for e in args["edges"]]
    payload, graph, ids = create_payload(
        agent_name=args["agent_name"], agent_type=args["agent_type"], language=args["language"],
        voice_id=args.get("voice_id"), nodes=nodes, edges=edges, entry=args["entry"],
        custom_variables=args.get("custom_variables"), knowledge_base_ids=args.get("knowledge_base_ids"),
        description=args.get("description"),
    )
    issues = lint(graph)
    print(f"nodes={len(payload['nodes'])} (incl. start/end) edges={len(payload['edges'])} "
          f"custom_variables={payload['global_settings']['custom_variables']}")
    print("lint issues:", len(issues))
    for i in issues:
        print(f"  [{i.level}] node={i.node} :: {i.message}" + (f" (fix: {i.fix})" if i.fix else ""))
    print("summary:")
    for line in summarize(graph, max_lines=40):
        print("  ", line)

    # extra design checks (not agent-builder rules): tool mentions, captured tokens, secret-ish leaks
    extra = []
    captured = set()
    for n in nodes:
        if n.router and n.router.extract:
            captured |= set(n.router.extract)
        if n.action:
            captured.add(n.action.store_as or n.name)
    for n in nodes:
        texts = [n.introduction, n.response_guidelines, n.task, n.faq, n.intro_message, n.speak_text]
        blob = "\n".join(t for t in texts if t)
        attached = {t.tool_name for t in n.tools or []} | set(n.built_in_tools or []) | {"end_call"}
        for m in set(TOOL_MENTION.findall(blob)):
            if m not in attached:
                extra.append(f"{n.name}: prompt mentions @||{m}|| but the node has no such tool")
        for t in n.tools or []:
            if t.tool_name not in TOOL_MENTION.findall(blob):
                extra.append(f"{n.name}: tool {t.tool_name} is never mentioned in the prompt")
        for tok in set(STATE_TOKEN.findall(blob)):
            if tok.split(".")[0] not in captured:
                extra.append(f"{n.name}: [{{{tok}}}] is never captured by a router extract / action store_as")
        if "citizen_number" in blob:
            extra.append(f"{n.name}: prompt text references citizen_number (must never be spoken)")
        for v in set(CUSTOM_VAR.findall(blob)):
            if v not in payload["global_settings"]["custom_variables"]:
                extra.append(f"{n.name}: {{{{{v}}}}} not declared")
    for f in doc.get("follow_up_calls", []):
        if f["tool"] == "upsert_analysis_fields":
            fields = [AnalysisFieldInput(**x) for x in f["args"]["fields"]]
            print(f"analysis fields OK ({len(fields)}): {[x.name for x in fields]}")
    print("design checks:", "OK" if not extra else "")
    for e in extra:
        print("  !", e)
    errors = [i for i in issues if i.level == "error"]
    return len(errors) + len(extra)


if __name__ == "__main__":
    bad = sum(check(Path(p)) for p in sys.argv[1:])
    print("\nTOTAL errors+design problems:", bad)
    sys.exit(1 if bad else 0)
