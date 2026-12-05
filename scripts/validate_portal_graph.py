"""Zero-dependency DAG validator and build-order planner for portal node graphs."""

from __future__ import annotations

import argparse
import heapq
import json
import re
import sys
from collections import deque
from pathlib import Path
from typing import Any


def parse_registry_nodes(ts_text: str) -> list[dict[str, Any]]:
    """Extract PORTAL_NODES descriptors from TypeScript source text."""
    match = re.search(r"PORTAL_NODES(?:\s*:[^=]+)?\s*=\s*\[", ts_text)
    if not match:
        return []

    start = match.end() - 1
    depth = 0
    in_str: str | None = None
    escaped = False
    end = -1

    for idx in range(start, len(ts_text)):
        ch = ts_text[idx]
        if in_str is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ('"', "'", "`"):
            in_str = ch
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                end = idx + 1
                break

    if end == -1:
        return []

    arr_text = ts_text[start:end]
    obj_blocks: list[str] = []
    obj_start: int | None = None
    brace_depth = 0
    in_str = None
    escaped = False

    for idx, ch in enumerate(arr_text):
        if in_str is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ('"', "'", "`"):
            in_str = ch
        elif ch == "{":
            if brace_depth == 0:
                obj_start = idx
            brace_depth += 1
        elif ch == "}":
            brace_depth -= 1
            if brace_depth == 0 and obj_start is not None:
                obj_blocks.append(arr_text[obj_start : idx + 1])
                obj_start = None

    parsed: list[dict[str, Any]] = []
    for block in obj_blocks:
        id_match = re.search(r'\bid\s*:\s*"([^"]+)"', block)
        layer_match = re.search(r'\blayer\s*:\s*"([^"]+)"', block)
        if not id_match or not layer_match:
            continue

        path_match = re.search(r'\bpath\s*:\s*"([^"]*)"', block)
        summary_match = re.search(r'\bsummary\s*:\s*"([^"]*)"', block)
        deps_match = re.search(r"\bdependsOn\s*:\s*\[([^\]]*)\]", block, flags=re.DOTALL)

        deps: list[str] = []
        if deps_match:
            for dq, sq in re.findall(r'"([^"]+)"|\'([^\']+)\'', deps_match.group(1)):
                dep_val = (dq or sq).strip()
                if dep_val:
                    deps.append(dep_val)

        deps_value: Any = deps
        if deps_match is None and re.search(r"\bdependsOn\s*:", block):
            bad = re.search(r"\bdependsOn\s*:\s*([^,\n}]*)", block)
            deps_value = bad.group(1).strip() if bad else ""
        parsed.append(
            {
                "id": id_match.group(1),
                "layer": layer_match.group(1),
                "path": path_match.group(1) if path_match else "",
                "summary": summary_match.group(1) if summary_match else "",
                "dependsOn": deps_value,
            }
        )

    return parsed


def _normalize_adjacency(source: dict[str, list[str]] | list[dict[str, Any]]) -> dict[str, list[str]]:
    if isinstance(source, dict):
        return {
            str(k): [str(d) for d in v if isinstance(d, str)]
            for k, v in source.items()
            if isinstance(k, str)
        }
    adj: dict[str, list[str]] = {}
    for node in source:
        if not isinstance(node, dict):
            continue
        nid = node.get("id")
        if not isinstance(nid, str) or not nid:
            continue
        raw_deps = node.get("dependsOn", [])
        adj[nid] = [d for d in raw_deps if isinstance(d, str)] if isinstance(raw_deps, list) else []
    return adj


def compute_reverse_deps(
    source: dict[str, list[str]] | list[dict[str, Any]],
) -> dict[str, list[str]] | dict[str, set[str]]:
    if isinstance(source, list):
        adj = _normalize_adjacency(source)
        known_ids = set(adj.keys())
        rev_lists: dict[str, set[str]] = {nid: set() for nid in adj}
        for nid, deps in adj.items():
            for dep in deps:
                if dep in known_ids and dep != nid:
                    rev_lists[dep].add(nid)
        return {k: sorted(v) for k, v in sorted(rev_lists.items())}

    forward = _normalize_adjacency(source)
    reverse: dict[str, set[str]] = {node_id: set() for node_id in forward}
    for node_id, deps in forward.items():
        for dep in deps:
            if dep not in reverse:
                reverse[dep] = set()
            reverse[dep].add(node_id)
    return reverse


def detect_cycle_path(
    source: dict[str, list[str]] | list[dict[str, Any]],
) -> list[str] | None:
    forward = _normalize_adjacency(source)
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=visited
    stack: list[str] = []

    def dfs(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for nxt in sorted(forward.get(node, [])):
            if nxt not in forward:
                continue
            nxt_state = state.get(nxt, 0)
            if nxt_state == 1:
                idx = stack.index(nxt)
                return [*stack[idx:], nxt]
            if nxt_state == 0:
                found = dfs(nxt)
                if found is not None:
                    return found
        stack.pop()
        state[node] = 2
        return None

    for nid in sorted(forward):
        if state.get(nid, 0) == 0:
            cycle = dfs(nid)
            if cycle is not None:
                return cycle
    return None


def validate_graph(
    nodes: list[dict[str, Any]], repo_root: Path | None = None
) -> list[str]:
    errors: list[str] = []
    by_id: dict[str, dict[str, Any]] = {}
    root = repo_root.resolve() if repo_root is not None else None

    for idx, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(f"node[{idx}]: entry must be an object")
            continue
        nid = node.get("id")
        if not isinstance(nid, str) or not nid.strip():
            errors.append(f"node[{idx}]: invalid id '{nid}'")
            continue
        if nid in by_id:
            errors.append(f"{nid}: duplicate node id")
            continue
        by_id[nid] = node

        layer = node.get("layer")
        if layer not in ("app", "package"):
            errors.append(
                f"{nid}: invalid layer '{layer}' "
                "(must be 'app' or 'package')"
            )

        if "path" in node:
            rel = node["path"]
            if not isinstance(rel, str) or not rel.strip():
                errors.append(f"{nid}: missing or empty 'path'")
            elif root is not None:
                cand = (root / rel).resolve()
                if cand != root and root not in cand.parents:
                    errors.append(
                        f"{nid}: path '{rel}' escapes repository root"
                    )
                elif not cand.is_dir():
                    errors.append(
                        f"{nid}: missing workspace directory '{rel}'"
                    )

        deps = node.get("dependsOn", [])
        if not isinstance(deps, list):
            errors.append(f"{nid}: 'dependsOn' must be a list")
            continue
        seen: set[str] = set()
        for dep in deps:
            if not isinstance(dep, str):
                errors.append(f"{nid}: non-string dependency '{dep}'")
                continue
            if dep in seen:
                errors.append(f"{nid}: duplicate dependency '{dep}'")
                continue
            seen.add(dep)
            if dep == nid:
                errors.append(f"{nid}: self-dependency is not allowed")

    forward: dict[str, list[str]] = {}
    for nid, node in by_id.items():
        layer = node.get("layer")
        raw = node.get("dependsOn", [])
        ok_deps: list[str] = []
        if isinstance(raw, list):
            for dep in raw:
                if not isinstance(dep, str):
                    continue
                if dep not in by_id:
                    errors.append(f"{nid}: unknown dependency '{dep}'")
                    continue
                dl = by_id[dep].get("layer")
                if layer == "package" and dl == "app":
                    errors.append(
                        f"{nid}: package cannot depend on app node '{dep}'"
                    )
                elif layer == "app" and dl == "app":
                    errors.append(
                        f"{nid}: app cannot depend on app node '{dep}'"
                    )
                ok_deps.append(dep)
        forward[nid] = ok_deps

    cycle = detect_cycle_path(forward)
    if cycle is not None:
        errors.append(f"cycle detected: {' -> '.join(cycle)}")
    return errors


def topological_build_order(nodes: list[dict[str, Any]], repo_root: Path | None = None) -> list[str]:
    if validate_graph(nodes, repo_root=repo_root):
        return []

    forward: dict[str, list[str]] = {
        str(node["id"]): [d for d in node.get("dependsOn", []) if isinstance(d, str)]
        for node in nodes
    }
    rev_map = compute_reverse_deps(forward)
    dependents: dict[str, set[str]] = {
        k: set(v) for k, v in rev_map.items()
    }
    in_degree: dict[str, int] = {nid: len(set(deps)) for nid, deps in forward.items()}

    heap: list[str] = [nid for nid, deg in in_degree.items() if deg == 0]
    heapq.heapify(heap)

    order: list[str] = []
    while heap:
        current = heapq.heappop(heap)
        order.append(current)
        for rev in sorted(dependents.get(current, set())):
            in_degree[rev] -= 1
            if in_degree[rev] == 0:
                heapq.heappush(heap, rev)

    return order if len(order) == len(forward) else []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate portal node dependency graph.")
    parser.add_argument("manifest_path", type=Path, nargs="?", default=None, help="Path to registry JSON or TypeScript file")
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository root for directory checks")
    args = parser.parse_args(argv)

    base_dir = args.repo_root.resolve() if args.repo_root is not None else Path.cwd().resolve()
    target = args.manifest_path
    if target is None:
        ts_default = base_dir / "packages/portal-registry/src/index.ts"
        json_default = base_dir / "packages/portal-registry/nodes.json"
        target = ts_default if ts_default.is_file() else json_default
    elif not target.is_absolute() and not target.exists():
        candidate = base_dir / target
        if candidate.exists():
            target = candidate

    if not target.is_file():
        print(json.dumps({"ok": False, "errors": [f"missing manifest: {target}"]}))
        return 1

    content = target.read_text(encoding="utf-8")
    if target.suffix == ".ts":
        nodes = parse_registry_nodes(content)
    else:
        raw = json.loads(content)
        nodes = raw.get("nodes") if isinstance(raw, dict) else raw
    if not isinstance(nodes, list) or not nodes:
        print(json.dumps({"ok": False, "errors": ["manifest must contain a non-empty list of nodes"]}))
        return 1

    errors = validate_graph(nodes, repo_root=args.repo_root)
    forward = {
        str(node["id"]): [d for d in node.get("dependsOn", []) if isinstance(d, str) and d in {n.get("id") for n in nodes}]
        for node in nodes
        if isinstance(node, dict) and isinstance(node.get("id"), str)
    }
    reverse = compute_reverse_deps(forward)
    build_order = topological_build_order(nodes, repo_root=args.repo_root)

    payload = {
        "ok": len(errors) == 0,
        "nodeCount": len(nodes),
        "buildOrder": build_order,
        "dependents": {k: sorted(v) for k, v in sorted(reverse.items())},
        "errors": errors,
    }
    cycle = detect_cycle_path(forward)
    if cycle:
        payload["cycle"] = cycle
    print(json.dumps(payload, indent=2 if sys.stdout.isatty() else None))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
