from __future__ import annotations

import re
from typing import Any


def _node_id(node: dict[str, Any]) -> str:
    return str(node.get("id", ""))


def _safe_alias(node_id: str, index: int) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", node_id).strip("_")
    return f"n_{index}_{cleaned}" if cleaned else f"n_{index}"


def _escape_mermaid_label(text: str) -> str:
    return (
        text.replace('"', "#quot;")
        .replace("[", "&#91;")
        .replace("]", "&#93;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )


def _escape_dot_string(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _sorted_nodes_and_edges(nodes: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    ordered_nodes = sorted(nodes, key=_node_id)
    valid_ids = {_node_id(n) for n in ordered_nodes if _node_id(n)}
    edges: set[tuple[str, str]] = set()
    for node in ordered_nodes:
        nid = _node_id(node)
        deps = node.get("dependsOn") or []
        if not isinstance(deps, list):
            continue
        for dep in deps:
            dep_str = str(dep)
            if dep_str in valid_ids and nid:
                edges.add((dep_str, nid))
    return ordered_nodes, sorted(edges)


def render_mermaid(nodes: list[dict[str, Any]]) -> str:
    """Render PORTAL_NODES and dependency edges as a deterministic Mermaid flowchart."""
    ordered_nodes, ordered_edges = _sorted_nodes_and_edges(nodes)
    alias_map: dict[str, str] = {}
    lines: list[str] = ["flowchart TD"]

    packages: list[dict[str, Any]] = []
    apps: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []

    for node in ordered_nodes:
        layer = str(node.get("layer", ""))
        if layer == "package":
            packages.append(node)
        elif layer == "app":
            apps.append(node)
        else:
            other.append(node)

    def _emit_group(group_title: str, group_nodes: list[dict[str, Any]]) -> None:
        if not group_nodes:
            return
        lines.append(f'    subgraph {group_title}["{_escape_mermaid_label(group_title)}"]')
        for node in group_nodes:
            nid = _node_id(node)
            alias = _safe_alias(nid, len(alias_map))
            alias_map[nid] = alias
            layer = str(node.get("layer", "unknown"))
            path = str(node.get("path", ""))
            label = _escape_mermaid_label(f"{nid}\n[{layer}] {path}")
            lines.append(f'        {alias}["{label}"]')
        lines.append("    end")

    _emit_group("packages", packages)
    _emit_group("apps", apps)
    _emit_group("other", other)

    for src_id, dst_id in ordered_edges:
        src_alias = alias_map.get(src_id)
        dst_alias = alias_map.get(dst_id)
        if src_alias and dst_alias:
            lines.append(f"    {src_alias} --> {dst_alias}")

    return "\n".join(lines) + "\n"


def render_dot(nodes: list[dict[str, Any]]) -> str:
    """Render PORTAL_NODES and dependency edges as a deterministic Graphviz DOT digraph."""
    ordered_nodes, ordered_edges = _sorted_nodes_and_edges(nodes)
    lines: list[str] = [
        "digraph portal_graph {",
        "  rankdir=TB;",
        '  node [shape=box, fontname="monospace"];',
    ]

    packages: list[dict[str, Any]] = []
    apps: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []

    for node in ordered_nodes:
        layer = str(node.get("layer", ""))
        if layer == "package":
            packages.append(node)
        elif layer == "app":
            apps.append(node)
        else:
            other.append(node)

    def _emit_cluster(cluster_name: str, group_nodes: list[dict[str, Any]]) -> None:
        if not group_nodes:
            return
        lines.append(f"  subgraph cluster_{cluster_name} {{")
        lines.append(f'    label="{_escape_dot_string(cluster_name)}";')
        for node in group_nodes:
            nid = _node_id(node)
            layer = str(node.get("layer", "unknown"))
            path = str(node.get("path", ""))
            label = _escape_dot_string(f"{nid}\\n[{layer}] {path}")
            lines.append(f'    "{_escape_dot_string(nid)}" [label="{label}"];')
        lines.append("  }")

    _emit_cluster("packages", packages)
    _emit_cluster("apps", apps)
    _emit_cluster("other", other)

    for src_id, dst_id in ordered_edges:
        lines.append(f'  "{_escape_dot_string(src_id)}" -> "{_escape_dot_string(dst_id)}";')

    lines.append("}")
    return "\n".join(lines) + "\n"
