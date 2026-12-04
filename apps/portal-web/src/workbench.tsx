import { useCallback } from "react";

export interface GraphNodeLike {
  id: string;
  dependsOn?: string[];
}

export function validateGraphModel(nodes: GraphNodeLike[]): string[] {
  const byId = new Map<string, GraphNodeLike>();
  const errors: string[] = [];

  for (const node of nodes) {
    if (byId.has(node.id)) {
      errors.push(`Duplicate node id: ${node.id}`);
      continue;
    }
    byId.set(node.id, node);
  }

  for (const node of nodes) {
    for (const dep of node.dependsOn ?? []) {
      if (dep === node.id) {
        errors.push(`Self-dependency on ${node.id}`);
      } else if (!byId.has(dep)) {
        errors.push(`Unknown dependency ${dep} on ${node.id}`);
      }
    }
  }

  const state = new Map<string, "visiting" | "visited">();
  function dfs(currentId: string): void {
    const currentState = state.get(currentId);
    if (currentState === "visiting") {
      errors.push(`Cycle detected involving ${currentId}`);
      return;
    }
    if (currentState === "visited") {
      return;
    }
    state.set(currentId, "visiting");
    const current = byId.get(currentId);
    for (const dep of current?.dependsOn ?? []) {
      if (byId.has(dep)) {
        dfs(dep);
      }
    }
    state.set(currentId, "visited");
  }

  for (const node of nodes) {
    dfs(node.id);
  }

  return errors;
}

export function canonicalizeValue(val: unknown): unknown {
  if (Array.isArray(val)) {
    return val.map((item) => canonicalizeValue(item));
  }
  if (val !== null && typeof val === "object") {
    const rec = val as Record<string, unknown>;
    const sorted: Record<string, unknown> = {};
    for (const key of Object.keys(rec).sort()) {
      sorted[key] = canonicalizeValue(rec[key]);
    }
    return sorted;
  }
  return val;
}

export function computeCanonicalFingerprint(obj: unknown): string {
  const serialized = JSON.stringify(canonicalizeValue(obj)) ?? "null";
  let hash = 2166136261 >>> 0;
  for (let i = 0; i < serialized.length; i += 1) {
    hash ^= serialized.charCodeAt(i);
    hash = Math.imul(hash, 16777619) >>> 0;
  }
  return hash.toString(16).padStart(8, "0");
}

export function constantTimeTokenMatch(provided: unknown, expected: unknown): boolean {
  if (typeof provided !== "string" || typeof expected !== "string") {
    return false;
  }
  const maxLen = Math.max(provided.length, expected.length);
  let diff = provided.length ^ expected.length;
  for (let i = 0; i < maxLen; i += 1) {
    const a = i < provided.length ? provided.charCodeAt(i) : 0;
    const b = i < expected.length ? expected.charCodeAt(i) : 0;
    diff |= a ^ b;
  }
  return diff === 0;
}

export function useNodeSelection(
  onSelect: (idx: number, id: string) => void,
): (idx: number, id: string) => void {
  return useCallback(
    (idx: number, id: string) => {
      onSelect(idx, id);
    },
    [onSelect],
  );
}

export function PortalWorkbench({ nodes = [] }: { nodes?: GraphNodeLike[] }) {
  const validationErrors = validateGraphModel(nodes);
  return { nodes, validationErrors };
}
