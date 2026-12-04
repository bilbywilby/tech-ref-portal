import {
  VALID_EPISODE_OUTCOMES,
  isValidSlug,
  type EpisodeOutcome,
} from "../../../packages/compliance-core/src/index";
import {
  compareClocks,
  mergeClocks,
  type ClockRelation,
  type VectorClock,
} from "../../../packages/resilience-sync/src/index";
import {
  PORTAL_NODES,
  type PortalNodeDescriptor,
} from "../../../packages/portal-registry/src/index";

export interface PortalCatalogView {
  nodes: PortalNodeDescriptor[];
  outcomes: readonly EpisodeOutcome[];
  slugValid: boolean;
  clockRelation: ClockRelation;
  mergedClock: VectorClock;
}

export function buildPortalCatalogView(
  sampleSlug = "trp-core-01",
  clockA: VectorClock = { nodeA: 2, nodeB: 1 },
  clockB: VectorClock = { nodeA: 1, nodeB: 2 },
): PortalCatalogView {
  return {
    nodes: PORTAL_NODES,
    outcomes: VALID_EPISODE_OUTCOMES,
    slugValid: isValidSlug(sampleSlug),
    clockRelation: compareClocks(clockA, clockB),
    mergedClock: mergeClocks(clockA, clockB),
  };
}
