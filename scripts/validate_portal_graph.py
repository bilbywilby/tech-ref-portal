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

def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    registry_file = repo_root / "packages/portal-registry/src/index.ts"
    if not registry_file.exists():
        print("Missing packages/portal-registry/src/index.ts", file=sys.stderr)
        return 1

    nodes = parse_registry_nodes(registry_file.read_text(encoding="utf-8"))
    if not nodes:
        print("No PORTAL_NODES descriptors parsed from registry", file=sys.stderr)
        return 1

    errs = validate_graph(nodes, repo_root=repo_root)
    if errs:
        print(json.dumps({"ok": False, "errors": errs}, indent=2))
        return 1
    print(json.dumps({"ok": True, "nodeCount": len(nodes), "errors": [], "buildOrder": topological_build_order(nodes)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
