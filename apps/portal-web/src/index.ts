import { PORTAL_NODES, type PortalNodeDescriptor } from "../../../packages/portal-registry/src/index";
import { VALID_EPISODE_OUTCOMES, isValidSlug } from "../../../packages/compliance-core/src/index";
import { compareClocks, mergeClocks, type VectorClock } from "../../../packages/resilience-sync/src/index";

export interface PortalCatalogView {
  nodes: PortalNodeDescriptor[];
  outcomes: readonly string[];
  mergedClock: VectorClock;
  slugValid: boolean;
}

export function buildPortalCatalogView(
  slug = "tech-ref-portal",
  clockA: VectorClock = { nodeA: 1 },
  clockB: VectorClock = { nodeB: 1 },
): PortalCatalogView {
  void compareClocks(clockA, clockB);
  return {
    nodes: PORTAL_NODES,
    outcomes: VALID_EPISODE_OUTCOMES,
    mergedClock: mergeClocks(clockA, clockB),
    slugValid: isValidSlug(slug),
  };
}

export { PortalWorkbench } from "./workbench";
