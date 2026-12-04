export type NodeLayer = "app" | "package";

export interface PortalNodeDescriptor {
  id: string;
  layer: NodeLayer;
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
    summary: "Vector clock comparison and merge primitives",
    dependsOn: [],
  },
  {
    id: "@portal/portal-registry",
    layer: "package",
    path: "packages/portal-registry",
    summary: "Canonical workspace node registry",
    dependsOn: ["@portal/compliance-core"],
  },
  {
    id: "@portal/portal-web",
    layer: "app",
    path: "apps/portal-web",
    summary: "Portal catalog view composition",
    dependsOn: [
      "@portal/portal-registry",
      "@portal/compliance-core",
      "@portal/resilience-sync",
    ],
  },
];
