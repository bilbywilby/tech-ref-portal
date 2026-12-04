#!/usr/bin/env python3
"""Validate the portal registry DAG exported to nodes.json or defined in TypeScript."""
from __future__ import annotations

import argparse
import heapq
import json
import posixpath
import re
import sys
from collections import deque
from pathlib import Path

ALLOWED_LAYERS = {"app", "package"}
REQUIRED = ("id", "layer", "dependsOn")


def parse_registry_nodes(ts_text: str) -> list[dict]:
    """Extract node descriptors from a TypeScript PORTAL_NODES array."""
    match = re.search(r"PORTAL_NODES(?:\s*:[^=]+)?\s*=\s*\[", ts_text)
    if not match:
        return []
    start = match.end() - 1
    depth = 0
    in_string: str | None = None
    escape = False
    end = -1
    for idx in range(start, len(ts_text)):
        ch = ts_text[idx]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == in_string:
                in_string = None
            continue
        if ch in ('"', "'", "`"):
            in_string = ch
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                end = idx + 1
                break
    if end == -1:
        return []

    array_text = ts_text[start:end]
    obj_blocks: list[str] = []
    obj_start: int | None = None
    brace_depth = 0
    in_string = None
    escape = False
    for idx, ch in enumerate(array_text):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == in_string:
                in_string = None
            continue
        if ch in ('"', "'", "`"):
            in_string = ch
        elif ch == "{":
            if brace_depth == 0:
                obj_start = idx
            brace_depth += 1
        elif ch == "}":
            brace_depth -= 1
            if brace_depth == 0 and obj_start is not None:
                obj_blocks.append(array_text[obj_start : idx + 1])
                obj_start = None

    parsed: list[dict] = []
    for block in obj_blocks:
        id_m = re.search(r'\bid\s*:\s*"([^"]+)"', block)
        layer_m = re.search(r'\blayer\s*:\s*"([^"]+)"', block)
        if not id_m or not layer_m:
            continue
        path_m = re.search(r'\bpath\s*:\s*"([^"]*)"', block)
        summary_m = re.search(r'\bsummary\s*:\s*"([^"]*)"', block)
        deps_m = re.search(r"\bdependsOn\s*:\s*\[([^\]]*)\]", block, flags=re.DOTALL)
        deps: list[str] = []
        if deps_m:
            deps = re.findall(r'"([^"]+)"|\'([^\']+)\'', deps_m.group(1))
            deps = [a or b for a, b in deps if (a or b).strip()]
        parsed.append(
            {
                "id": id_m.group(1),
                "layer": layer_m.group(1),
                "path": path_m.group(1) if path_m else "",
                "summary": summary_m.group(1) if summary_m else "",
                "dependsOn": deps,
            }
        )
    return parsed


def compute_reverse_deps(nodes: list[dict]) -> dict[str, list[str]]:
    """Map each node id to a sorted list of node ids that depend on it."""
    ids = [
        n["id"]
        for n in nodes
        if isinstance(n, dict) and isinstance(n.get("id"), str) and n.get("id")
    ]
    id_set = set(ids)
    rev: dict[str, set[str]] = {nid: set() for nid in ids}
    for node in nodes:
        if not isinstance(node, dict):
            continue
        nid = node.get("id")
        if not isinstance(nid, str) or nid not in id_set:
            continue
        deps = node.get("dependsOn")
        if not isinstance(deps, list):
            continue
        for dep in deps:
            if isinstance(dep, str) and dep in id_set and dep != nid:
                rev[dep].add(nid)
    return {k: sorted(v) for k, v in sorted(rev.items())}


def detect_cycle_path(nodes: list[dict]) -> list[str]:
    """Return a cycle path (e.g. ['a', 'b', 'a']) if a dependency cycle exists, else []."""
    adj: dict[str, list[str]] = {}
    for node in nodes:
        if not isinstance(node, dict):
            continue
        nid = node.get("id")
        if not isinstance(nid, str) or not nid:
            continue
        deps = node.get("dependsOn")
        adj[nid] = [d for d in deps if isinstance(d, str)] if isinstance(deps, list) else []

    visited: set[str] = set()
    visiting: set[str] = set()
    stack: list[str] = []

    def dfs(curr: str) -> list[str]:
        visiting.add(curr)
        stack.append(curr)
        for nxt in sorted(adj.get(curr, [])):
            if nxt not in adj:
                continue
            if nxt in visiting:
                idx = stack.index(nxt)
                return stack[idx:] + [nxt]
            if nxt not in visited:
                found = dfs(nxt)
                if found:
                    return found
        stack.pop()
        visiting.remove(curr)
        visited.add(curr)
        return []

    for nid in sorted(adj.keys()):
        if nid not in visited:
            cycle = dfs(nid)
            if cycle:
                return cycle
    return []


def validate_graph(nodes: list[dict], repo_root: Path | None = None) -> list[str]:
    """Validate registry nodes and return human-readable error strings."""
    errors: list[str] = []
    valid: list[dict] = []

    for i, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(f"node[{i}] must be an object")
            continue
        missing = [k for k in REQUIRED if k not in node]
        if missing:
            errors.append(f"node[{i}] missing fields: {', '.join(missing)}")
            continue
        valid.append(node)

    ids: set[str] = set()
    by_id: dict[str, dict] = {}
    for node in valid:
        nid = node["id"]
        if not isinstance(nid, str) or not nid:
            errors.append("node id must be a non-empty string")
            continue
        if nid in ids:
            errors.append(f"duplicate node id '{nid}'")
            continue
        ids.add(nid)
        by_id[nid] = node

        layer = node["layer"]
        if layer not in ALLOWED_LAYERS:
            errors.append(f"{nid}: invalid layer '{layer}'")

        if "path" in node:
            rel_path = node["path"]
            if not isinstance(rel_path, str) or not rel_path:
                errors.append(f"{nid}: invalid 'path'")
            else:
                norm = posixpath.normpath(rel_path)
                if posixpath.isabs(rel_path) or norm == ".." or norm.startswith("../"):
                    errors.append(f"{nid}: workspace path '{rel_path}' escapes repository root")
                elif repo_root is not None:
                    root_resolved = repo_root.resolve()
                    target = (repo_root / rel_path).resolve()
                    if target != root_resolved and root_resolved not in target.parents:
                        errors.append(f"{nid}: workspace path '{rel_path}' escapes repository root")
                    elif not target.is_dir():
                        errors.append(f"{nid}: missing workspace directory '{rel_path}'")

        raw_deps = node["dependsOn"]
        if not isinstance(raw_deps, list):
            errors.append(f"{nid}: 'dependsOn' must be a list")

    indegree: dict[str, int] = {nid: 0 for nid in ids}
    dependents: dict[str, list[str]] = {nid: [] for nid in ids}

    for nid, node in by_id.items():
        raw_deps = node["dependsOn"]
        if not isinstance(raw_deps, list):
            continue
        seen_deps: set[str] = set()
        for dep in raw_deps:
            if not isinstance(dep, str) or not dep:
                errors.append(f"{nid}: invalid dependency '{dep}'")
                continue
            if dep in seen_deps:
                errors.append(f"{nid}: duplicate dependency '{dep}'")
                continue
            seen_deps.add(dep)
            if dep == nid:
                errors.append(f"{nid}: self-dependency is forbidden")
                continue
            if dep not in by_id:
                errors.append(f"{nid}: missing dependency node '{dep}'")
                continue
            dep_layer = by_id[dep].get("layer")
            if node.get("layer") == "package" and dep_layer == "app":
                errors.append(f"{nid}: package node cannot depend on app node '{dep}'")
            if node.get("layer") == "app" and dep_layer == "app":
                errors.append(f"{nid}: app node cannot depend on app node '{dep}'")
            indegree[nid] += 1
            dependents[dep].append(nid)

    queue = deque(sorted(nid for nid, d in indegree.items() if d == 0))
    seen = 0
    while queue:
        nid = queue.popleft()
        seen += 1
        for child in sorted(dependents[nid]):
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)

    if seen != len(ids):
        cyclic = sorted(nid for nid, d in indegree.items() if d > 0)
        errors.append(f"cycle detected involving '{', '.join(cyclic)}'")

    return errors


validate = validate_graph


def topological_build_order(nodes: list[dict]) -> list[str]:
    if not nodes or validate_graph(nodes):
        return []
    ids = [n["id"] for n in nodes if isinstance(n, dict) and isinstance(n.get("id"), str)]
    if len(set(ids)) != len(ids):
        return []
    indegree = {nid: 0 for nid in ids}
    dependents: dict[str, list[str]] = {nid: [] for nid in ids}
    for node in nodes:
        nid = node["id"]
        seen_deps: set[str] = set()
        for dep in node.get("dependsOn", []):
            if dep in indegree and dep != nid and dep not in seen_deps:
                seen_deps.add(dep)
                indegree[nid] += 1
                dependents[dep].append(nid)
    ready = [nid for nid, deg in indegree.items() if deg == 0]
    heapq.heapify(ready)
    order: list[str] = []
    while ready:
        curr = heapq.heappop(ready)
        order.append(curr)
        for child in sorted(dependents[curr]):
            indegree[child] -= 1
            if indegree[child] == 0:
                heapq.heappush(ready, child)
    return order if len(order) == len(ids) else []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate portal registry DAG")
    parser.add_argument("nodes_file", nargs="?", default="nodes.json")
    parser.add_argument("--repo-root", default=".")
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    nodes_path = Path(args.nodes_file)
    if not nodes_path.is_absolute():
        nodes_path = (root / nodes_path).resolve()

    nodes = json.loads(nodes_path.read_text(encoding="utf-8"))
    errors = validate_graph(nodes, repo_root=root)
    order = topological_build_order(nodes) if not errors else []
    rev_deps = compute_reverse_deps(nodes)
    cycle = detect_cycle_path(nodes)
    payload = {
        "ok": not errors,
        "node_count": len(nodes),
        "build_order": order,
        "buildOrder": order,
        "dependents": rev_deps,
        "cycle": cycle,
        "errors": errors,
    }
    print(json.dumps(payload, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
