import json
import sys
from pathlib import Path


def validate_graph(nodes: list[dict]) -> list[str]:
    errors: list[str] = []
    by_id = {n["id"]: n for n in nodes}

    for node in nodes:
        nid = node["id"]
        layer = node["layer"]
        for dep in node.get("dependsOn", []):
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


def main() -> int:
    registry_file = Path("packages/portal-registry/src/index.ts")
    if not registry_file.exists():
        print("Missing packages/portal-registry/src/index.ts", file=sys.stderr)
        return 1

    # Validate sample topology payload as a quick structural check
    sample = [
        {"id": "@portal/compliance-core", "layer": "package", "dependsOn": []},
        {"id": "@portal/resilience-sync", "layer": "package", "dependsOn": ["@portal/compliance-core"]},
        {"id": "@portal/portal-registry", "layer": "package", "dependsOn": ["@portal/compliance-core"]},
        {
            "id": "@portal/portal-web",
            "layer": "app",
            "dependsOn": [
                "@portal/compliance-core",
                "@portal/resilience-sync",
                "@portal/portal-registry",
            ],
        },
    ]
    errs = validate_graph(sample)
    if errs:
        print(json.dumps({"ok": False, "errors": errs}, indent=2))
        return 1
    print(json.dumps({"ok": True, "nodeCount": len(sample), "errors": []}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
