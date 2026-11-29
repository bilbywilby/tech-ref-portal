import ast
import json
import re
import sys
from pathlib import Path


def validate_graph(nodes: list[dict], repo_root: Path | None = None) -> list[str]:
    errors: list[str] = []
    by_id: dict[str, dict] = {}
    for node in nodes:
        nid = node["id"]
        if nid in by_id:
            errors.append(f"duplicate node id '{nid}'")
            continue
        by_id[nid] = node

    for node in nodes:
        nid = node["id"]
        layer = node["layer"]
        rel_path = node.get("path")
        if repo_root is not None:
            if not rel_path:
                errors.append(f"{nid}: missing required field 'path'")
            else:
                root_resolved = repo_root.resolve()
                target = (repo_root / rel_path).resolve()
                if target != root_resolved and root_resolved not in target.parents:
                    errors.append(f"{nid}: workspace path '{rel_path}' escapes repository root")
                elif not target.is_dir():
                    errors.append(f"{nid}: missing workspace directory '{rel_path}'")

        raw_deps = node.get("dependsOn", [])
        if raw_deps is not None and not isinstance(raw_deps, list):
            errors.append(f"{nid}: 'dependsOn' must be a list")
            raw_deps = []
        seen_deps: set[str] = set()
        for dep in (raw_deps or []):
            if dep in seen_deps:
                errors.append(f"{nid}: duplicate dependency '{dep}'")
                continue
            seen_deps.add(dep)
            if dep not in by_id:
                errors.append(f"{nid}: missing dependency node '{dep}'")
                continue
            dep_node = by_id[dep]
            if layer == "package" and dep_node["layer"] == "app":
                errors.append(f"{nid}: package node cannot depend on app node '{dep}'")
            if layer == "app" and dep_node["layer"] == "app":
                errors.append(f"{nid}: app node cannot depend on app node '{dep}'")

    visiting: set[str] = set()
    visited: set[str] = set()

    def dfs(curr: str) -> None:
        if curr in visiting:
            errors.append(f"cycle detected involving '{curr}'")
            return
        if curr in visited:
            return
        visiting.add(curr)
        for dep in by_id.get(curr, {}).get("dependsOn", []):
            if dep in by_id:
                dfs(dep)
        visiting.remove(curr)
        visited.add(curr)

    for nid in by_id:
        if nid not in visited:
            dfs(nid)

    return errors


def parse_registry_nodes(ts_text: str) -> list[dict]:
    blocks = re.findall(r"\{([^{}]*)\}", ts_text, flags=re.DOTALL)
    parsed: list[dict] = []
    for block in blocks:
        id_m = re.search(r'\bid:\s*"([^"]+)"', block)
        layer_m = re.search(r'\blayer:\s*"(app|package)"', block)
        if not id_m or not layer_m:
            continue
        path_m = re.search(r'\bpath:\s*"([^"]+)"', block)
        deps_m = re.search(r'\bdependsOn\s*:\s*(\[[^\]]*\]|[^,\n}]+)', block, flags=re.DOTALL)
        if deps_m:
            raw_expr = deps_m.group(1).strip()
            if raw_expr.startswith('[') and raw_expr.endswith(']'):
                deps = re.findall(r'"([^"]+)"|\'([^\']+)\'', raw_expr)
                deps = [a or b for a, b in deps if (a or b).strip()]
            else:
                try:
                    deps = ast.literal_eval(raw_expr)
                except Exception:
                    deps = raw_expr
        else:
            deps = []
        parsed.append({
            "id": id_m.group(1),
            "layer": layer_m.group(1),
            "path": path_m.group(1) if path_m else "",
            "dependsOn": deps,
        })
    return parsed


import heapq

def topological_build_order(nodes: list[dict]) -> list[str]:
    if validate_graph(nodes):
        return []
    node_ids = sorted(
        str(n["id"]) for n in nodes if isinstance(n, dict) and n.get("id")
    )
    in_degree: dict[str, int] = {nid: 0 for nid in node_ids}
    dependents: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for node in nodes:
        nid = str(node["id"])
        seen_deps: set[str] = set()
        for dep in node.get("dependsOn", []):
            dep_id = str(dep)
            if dep_id in seen_deps:
                continue
            seen_deps.add(dep_id)
            in_degree[nid] += 1
            dependents[dep_id].append(nid)
    for kids in dependents.values():
        kids.sort()
    ready: list[str] = [nid for nid, deg in in_degree.items() if deg == 0]
    heapq.heapify(ready)
    order: list[str] = []
    while ready:
        current = heapq.heappop(ready)
        order.append(current)
        for child in dependents[current]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                heapq.heappush(ready, child)
    return order if len(order) == len(node_ids) else []

def compute_reverse_deps(forward: dict[str, set[str]]) -> dict[str, set[str]]:
    rev: dict[str, set[str]] = {nid: set() for nid in forward}
    for node_src, deps in forward.items():
        for dst in deps:
            if dst in rev:
                rev[dst].add(node_src)
    return rev

def detect_cycle_path(forward: dict[str, set[str]]) -> list[str] | None:
    visited: set[str] = set()
    stack: list[str] = []
    path_index: dict[str, int] = {}

    def dfs(node: str) -> list[str] | None:
        visited.add(node)
        stack.append(node)
        path_index[node] = len(stack) - 1
        for nxt in sorted(forward.get(node, ())):
            if nxt not in visited:
                found = dfs(nxt)
                if found:
                    return found
            elif nxt in path_index:
                return stack[path_index[nxt]:] + [nxt]
        stack.pop()
        path_index.pop(node, None)
        return None

    for nid in sorted(forward):
        if nid not in visited:
            cycle = dfs(nid)
            if cycle:
                return cycle
    return None

def main(argv: list[str] | None = None) -> int:
    _ = argv
    repo_root = Path.cwd()
    candidates = [
        repo_root / "packages" / "portal-registry" / "src" / "index.ts",
        repo_root / "packages" / "portal-registry" / "src" / "registry.ts",
    ]
    reg_path = next((p for p in candidates if p.is_file()), None)
    if reg_path is None:
        payload = {
            "ok": False,
            "nodeCount": 0,
            "errors": ["missing portal registry file"],
            "buildOrder": [],
            "dependents": {},
        }
        print(json.dumps(payload), file=sys.stderr)
        return 1

    ts_text = reg_path.read_text(encoding="utf-8")
    if "PORTAL_NODES" not in ts_text:
        payload = {
            "ok": False,
            "nodeCount": 0,
            "errors": ["missing PORTAL_NODES in portal registry"],
            "buildOrder": [],
            "dependents": {},
        }
        print(json.dumps(payload), file=sys.stderr)
        return 1

    nodes = parse_registry_nodes(ts_text)
    if not nodes:
        payload = {
            "ok": False,
            "nodeCount": 0,
            "errors": ["no valid PORTAL_NODES parsed from portal registry"],
            "buildOrder": [],
            "dependents": {},
        }
        print(json.dumps(payload), file=sys.stderr)
        return 1

    errs = validate_graph(nodes, repo_root=repo_root)

    fwd: dict[str, set[str]] = {}
    for n in nodes:
        if isinstance(n, dict) and isinstance(n.get("id"), str):
            nid = n["id"]
            deps = n.get("dependsOn", [])
            fwd[nid] = set(deps) if isinstance(deps, list) else set()

    rev_sets = compute_reverse_deps(fwd)
    dependents = {
        str(k): sorted(str(x) for x in v)
        for k, v in sorted(rev_sets.items())
    }
    cycle = detect_cycle_path(fwd)

    all_errors = list(errs)
    if cycle:
        chain = " -> ".join(cycle)
        err_msg = f"cycle detected: {chain}"
        if err_msg not in all_errors:
            all_errors.append(err_msg)

    ok = len(all_errors) == 0 and cycle is None
    build_order = topological_build_order(nodes) if ok else []

    payload: dict[str, object] = {
        "ok": ok,
        "nodeCount": len(nodes),
        "errors": all_errors,
        "buildOrder": build_order,
        "dependents": dependents,
    }
    if cycle:
        payload["cycle"] = " -> ".join(cycle)

    out_stream = sys.stdout if ok else sys.stderr
    print(json.dumps(payload), file=out_stream)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
