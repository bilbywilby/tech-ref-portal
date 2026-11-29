export type PortalLayer = "app" | "package";

export interface PortalNodeDescriptor {
  id: string;
  layer: PortalLayer;
  path: string;
  summary: string;
  dependsOn: string[];
}

export const PORTAL_NODES: readonly PortalNodeDescriptor[] = [
  {
    id: "@portal/compliance-core",
    layer: "package",
    path: "packages/compliance-core",
    summary: "Shared schemas, slug/status contracts, and audit rules",
    dependsOn: [],
  },
  {
    id: "@portal/resilience-sync",
    layer: "package",
    path: "packages/resilience-sync",
    summary: "Vector clock reconciliation, partition simulator, and CI gate",
    dependsOn: ["@portal/compliance-core"],
  },
  {
    id: "@portal/portal-registry",
    layer: "package",
    path: "packages/portal-registry",
    summary: "Canonical registry of public monorepo nodes and docs",
    dependsOn: ["@portal/compliance-core"],
  },
  {
    id: "@portal/portal-web",
    layer: "app",
    path: "apps/portal-web",
    summary: "Public technical reference portal web application",
    dependsOn: [
      "@portal/compliance-core",
      "@portal/resilience-sync",
      "@portal/portal-registry",
    ],
  },
];
