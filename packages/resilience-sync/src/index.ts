export type VectorClock = Record<string, number>;

export type ClockRelation = "equal" | "dominates" | "dominated" | "concurrent";

export function compareClocks(a: VectorClock, b: VectorClock): ClockRelation {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  let aGreater = false;
  let bGreater = false;

  for (const key of keys) {
    const va = a[key] ?? 0;
    const vb = b[key] ?? 0;
    if (va > vb) aGreater = true;
    else if (vb > va) bGreater = true;
  }

  if (aGreater && bGreater) return "concurrent";
  if (aGreater) return "dominates";
  if (bGreater) return "dominated";
  return "equal";
}

export function mergeClocks(a: VectorClock, b: VectorClock): VectorClock {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  const result: VectorClock = {};
  for (const key of keys) {
    result[key] = Math.max(a[key] ?? 0, b[key] ?? 0);
  }
  return result;
}
