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
                target = repo_root / rel_path
                if not target.is_dir():
                    errors.append(f"{nid}: missing workspace directory '{rel_path}'")

        seen_deps: set[str] = set()
        for dep in node.get("dependsOn", []):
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
        deps_m = re.search(r'\bdependsOn:\s*\[([^\]]*)\]', block, flags=re.DOTALL)
        deps = re.findall(r'"([^"]+)"', deps_m.group(1)) if deps_m else []
        parsed.append({
            "id": id_m.group(1),
            "layer": layer_m.group(1),
            "path": path_m.group(1) if path_m else "",
            "dependsOn": deps,
        })
    return parsed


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
    print(json.dumps({"ok": True, "nodeCount": len(nodes), "errors": []}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
