export type PortalLayer = "app" | "package";

export interface PortalNodeDescriptor {
  id: string;
  layer: PortalLayer;
  path: string;
  summary: string;
  dependsOn: string[];
}

export const PORTAL_NODES: PortalNodeDescriptor[] = [
  {
    id: "@portal/compliance-core",
    layer: "package",
    path: "packages/compliance-core",
    summary: "Slug validation and episode outcome primitives",
    dependsOn: [],
  },
  {
    id: "@portal/resilience-sync",
    layer: "package",
    path: "packages/resilience-sync",
    summary: "Vector clock comparison and deterministic merge",
    dependsOn: [],
  },
  {
    id: "@portal/portal-registry",
    layer: "package",
    path: "packages/portal-registry",
    summary: "Canonical workspace node registry descriptors",
    dependsOn: ["@portal/compliance-core"],
  },
  {
    id: "@portal/portal-web",
    layer: "app",
    path: "apps/portal-web",
    summary: "Reference portal catalog view layer",
    dependsOn: [
      "@portal/compliance-core",
      "@portal/resilience-sync",
      "@portal/portal-registry",
    ],
  },
];
