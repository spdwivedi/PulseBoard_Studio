"""Topological DAG validation, cycle detection, critical-path latency, and execution engine."""
from __future__ import annotations

from collections import deque
from typing import Any


def validate_dag(graph: dict[str, Any]) -> dict[str, Any]:
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    node_map = {str(n["id"]): n for n in nodes if "id" in n}
    indeg: dict[str, int] = {nid: 0 for nid in node_map}
    adj: dict[str, list[str]] = {nid: [] for nid in node_map}
    outdeg: dict[str, int] = {nid: 0 for nid in node_map}

    for e in edges:
        src = str(e.get("source", ""))
        dst = str(e.get("target", ""))
        if src in node_map and dst in node_map:
            adj[src].append(dst)
            indeg[dst] += 1
            outdeg[src] += 1

    queue = deque(nid for nid, deg in indeg.items() if deg == 0)
    order: list[str] = []
    dp_latency: dict[str, int] = {nid: int(node_map[nid].get("latency_ms", 20)) for nid in node_map}

    while queue:
        u = queue.popleft()
        order.append(u)
        for v in adj[u]:
            cand = dp_latency[u] + int(node_map[v].get("latency_ms", 20))
            if cand > dp_latency[v]:
                dp_latency[v] = cand
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)

    cycles = [nid for nid in node_map if nid not in set(order)]
    warnings: list[str] = []
    if len(node_map) > 1:
        for nid in node_map:
            if outdeg[nid] == 0 and all(str(e.get("target")) != nid for e in edges):
                warnings.append(f"Disconnected node: {node_map[nid].get('label', nid)}")

    estimated_ms = max(dp_latency.values(), default=0) if not cycles else 0
    return {
        "valid": len(cycles) == 0,
        "order": order,
        "cycles": cycles,
        "warnings": warnings,
        "estimated_ms": int(estimated_ms),
    }


def execute_dag(graph: dict[str, Any]) -> dict[str, Any]:
    validation = validate_dag(graph)
    if not validation["valid"]:
        return {
            "status": "failed",
            "duration_ms": 0,
            "steps": [],
            "error": f"Cycle detected involving nodes: {', '.join(validation['cycles'])}",
            "validation": validation,
        }
    node_map = {str(n["id"]): n for n in (graph.get("nodes") or []) if "id" in n}
    steps: list[dict[str, Any]] = []
    total_ms = 0
    for idx, nid in enumerate(validation["order"], start=1):
        n = node_map[nid]
        lat = max(1, int(n.get("latency_ms", 20)))
        total_ms += lat
        steps.append(
            {
                "seq": idx,
                "node_id": nid,
                "label": n.get("label", nid),
                "type": n.get("type", "step"),
                "duration_ms": lat,
                "status": "completed",
            }
        )
    return {
        "status": "completed",
        "duration_ms": total_ms,
        "steps": steps,
        "validation": validation,
    }
