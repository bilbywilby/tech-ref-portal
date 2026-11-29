import { PORTAL_NODES, type PortalNodeDescriptor } from "../../../packages/portal-registry/src/index";
import { isValidSlug, VALID_EPISODE_OUTCOMES } from "../../../packages/compliance-core/src/index";
import { compareClocks, mergeClocks } from "../../../packages/resilience-sync/src/index";

export interface PortalCatalogView {
  nodes: readonly PortalNodeDescriptor[];
  outcomeCount: number;
  sampleClockRelation: string;
}

export function buildPortalCatalogView(): PortalCatalogView {
  const sampleClockRelation = isValidSlug("example-svc")
    ? compareClocks(mergeClocks({ n1: 1 }, { n2: 1 }), { n1: 1 })
    : "equal";

  return {
    nodes: PORTAL_NODES,
    outcomeCount: VALID_EPISODE_OUTCOMES.length,
    sampleClockRelation,
  };
}
export { PortalWorkbench } from "./workbench";
