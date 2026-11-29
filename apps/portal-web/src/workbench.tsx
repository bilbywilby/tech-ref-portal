import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Compass,
  Copy,
  GitBranch,
  Info,
  KeyRound,
  Layers,
  Lock,
  Plus,
  RotateCcw,
  Search,
  Send,
  Server,
  Shield,
  Sparkles,
  Terminal,
  Zap,
} from "lucide-react";

const MAX_BODY_BYTES = 1048576;
const EXPECTED_OBLIVION_TOKEN = "secret-token-value";
const SLUG_PATTERN = /^[a-z0-9][a-z0-9_-]{1,63}$/;
const VALID_OUTCOMES = [
  "awaiting_response",
  "confirmed_deleted",
  "declined",
  "emailed",
  "escalated",
  "opened",
  "stalled",
];

const INITIAL_WORKSPACE_NODES = [
  {
    id: "@portal/compliance-core",
    layer: "package",
    path: "packages/compliance-core",
    summary: "Shared schemas, slug/status contracts, and audit rules",
    dependsOn: [],
    existsOnDisk: true,
  },
  {
    id: "@portal/resilience-sync",
    layer: "package",
    path: "packages/resilience-sync",
    summary: "Vector clock reconciliation, partition simulator, and CI gate",
    dependsOn: ["@portal/compliance-core"],
    existsOnDisk: true,
  },
  {
    id: "@portal/portal-registry",
    layer: "package",
    path: "packages/portal-registry",
    summary: "Canonical registry of public monorepo nodes and docs",
    dependsOn: ["@portal/compliance-core"],
    existsOnDisk: true,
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
    existsOnDisk: true,
  },
];

const WORKFLOW_STAGES = [
  {
    id: "stage-graph",
    stepNumber: 1,
    shortLabel: "Graph & Layers",
    title: "1. Monorepo Dependency Graph & Layer Enforcement",
    tabKey: "graph",
    glossaryKey: "dag-layers",
    whyThisMatters:
      "Without a deterministic graph check, shared packages can accidentally import from apps or form dependency cycles, breaking incremental builds and creating circular module initialization.",
    howItWorks:
      "scripts/validate_portal_graph.py parses node descriptors from packages/portal-registry/src/index.ts, checks workspace path existence, blocks package -> app and app -> app edges, and runs DFS cycle detection.",
    checklist: [
      "Verify @portal/* packages have zero dependencies on @portal/portal-web (app layer).",
      "Confirm no dependency cycle exists across any path in the graph.",
      "Ensure registered workspace paths resolve to real directories on disk.",
    ],
  },
  {
    id: "stage-resilience",
    stepNumber: 2,
    shortLabel: "Resilience Primitives",
    title: "2. Circuit Breaker, Lease Fencing, FileLock & Checkpointer",
    tabKey: "resilience",
    glossaryKey: "fencing-tokens",
    whyThisMatters:
      "Distributed workers and long-running pipelines encounter clock drift, expired leases, stale lock metadata, and mutated inputs. Each primitive prevents split-brain writes or silent corruption.",
    howItWorks:
      "CircuitBreaker dynamically evaluates cooldown timestamps on state/call; LeaseManager uses SQLite BEGIN IMMEDIATE with monotonic fencing tokens; file_lock pairs flock with .meta sidecar cleanup; Checkpointer binds canonical fingerprints to SHA-256 digests.",
    checklist: [
      "Verify CircuitBreaker transitions CLOSED -> OPEN -> HALF_OPEN -> CLOSED cleanly.",
      "Confirm expired lease takeovers increment fencing tokens monotonically with one winner.",
      "Ensure corrupted .meta sidecars are removed on lock release and input changes invalidate checkpoints.",
    ],
  },
  {
    id: "stage-http",
    stepNumber: 3,
    shortLabel: "Oblivion HTTP API",
    title: "3. Oblivion HTTP Handler, CAS Versions & Idempotency",
    tabKey: "http",
    glossaryKey: "cas-idempotency",
    whyThisMatters:
      "External HTTP callers can send invalid tokens, malformed JSON, oversized bodies, stale version numbers, or duplicate retries. Predictable status codes protect audit integrity and service stability.",
    howItWorks:
      "make_handler authenticates X-Oblivion-Token via hmac.compare_digest, rejects oversized bodies (> MAX_BODY_BYTES) with 413, catches JSON/validation faults as 400, handles unknown routes as 404, and enforces optimistic CAS (409) plus req_key replay.",
    checklist: [
      "Send X-Oblivion-Token (not Authorization: Bearer) when authenticating requests.",
      "Test stale expect_version writes to confirm 409 VersionConflict handling.",
      "Replay identical req_key payloads to confirm idempotent responses without side-effect duplication.",
    ],
  },
  {
    id: "stage-termux",
    stepNumber: 4,
    shortLabel: "Termux & CI Pipeline",
    title: "4. Termux Heredoc Workflow, Unittest & Git Push",
    tabKey: "termux",
    glossaryKey: "termux-heredoc",
    whyThisMatters:
      "Mobile/Termux workflows and CI runners benefit from reproducible, non-interactive heredoc scripts with strict shell flags, safe file permissions, and isolated PYTHONPATH discovery.",
    howItWorks:
      "Scripts run with set -euo pipefail and umask 077, execute validate_portal_graph.py and python3 -X faulthandler -m unittest across tests/, and stage/commit/push clean changes to origin/main.",
    checklist: [
      "Run validate_portal_graph.py before committing registry or workspace changes.",
      "Execute unittest discovery with PYTHONPATH=\".:core/lib/ultra:scripts\".",
      "Inspect git status -s -b and commit cleanly before pushing.",
    ],
  },
];

const GLOSSARY_ENTRIES = [
  {
    key: "dag-layers",
    term: "DAG & Layer Rules",
    category: "Monorepo",
    summary:
      "Packages (layer: 'package') may only depend on other packages; apps (layer: 'app') may depend on packages, never on other apps, and cycles are always forbidden.",
    pitfall:
      "Adding a dependency from @portal/compliance-core to @portal/portal-web violates layer direction and fails validate_portal_graph.py.",
  },
  {
    key: "fencing-tokens",
    term: "Monotonic Fencing Tokens",
    category: "Leases",
    summary:
      "Each successful lease acquisition or expired takeover increments token by +1 so downstream storage can reject delayed writes from an older lease holder.",
    pitfall:
      "Sharing one sqlite3 connection across multiple threads raises ProgrammingError; instantiate per-thread managers or use thread-safe connections.",
  },
  {
    key: "sidecar-cleanup",
    term: "FileLock & .meta Sidecar",
    category: "Locking",
    summary:
      "file_lock acquires a kernel flock on the lock file and writes diagnostic metadata to <lock>.meta, cleaning up the sidecar on context exit even if corrupted.",
    pitfall:
      "file_lock yields the lock Path object—read owner info from <lock>.meta or track the owner string passed into file_lock.",
  },
  {
    key: "checkpoint-tuple",
    term: "Checkpoint Fingerprint & Load Tuple",
    category: "Checkpoints",
    summary:
      "fingerprint() canonicalizes dictionaries so key ordering does not change the hash, while load(name, fp) verifies SHA-256 and returns (meta, payload).",
    pitfall:
      "Treating mgr.load(...) directly as the payload dict hits a tuple; unpack or read loaded[-1] for the saved payload.",
  },
  {
    key: "cas-idempotency",
    term: "CAS (expect_version) & req_key",
    category: "Oblivion HTTP",
    summary:
      "record_outcome requires expect_version to match current episode version (returning 409 on mismatch), while req_key deduplicates retried operations.",
    pitfall:
      "Endpoints are /episodes/start and /episodes/outcome (not /episodes/<id>), and auth uses the X-Oblivion-Token header.",
  },
  {
    key: "termux-heredoc",
    term: "Termux Heredoc & PYTHONPATH",
    category: "Tooling",
    summary:
      "Using cat << 'EOF' | bash with set -euo pipefail and umask 077 avoids manual editor friction and keeps temporary files private (0600/0700).",
    pitfall:
      "Running unittest without PYTHONPATH=\".:core/lib/ultra:scripts\" can fail to resolve wildcards or scripts modules.",
  },
];

interface GraphNodeLike {
  id: string;
  path?: string;
  layer?: string;
  existsOnDisk?: boolean;
  dependsOn?: string[];
}

function validateGraphModel(nodes: GraphNodeLike[]) {
  const errors: Array<{ code: string; nodeId: string | null; message: string }> = [];
  const nodeMap = new Map();
  for (const node of nodes) {
    nodeMap.set(node.id, node);
  }
  for (const node of nodes) {
    if (node.existsOnDisk === false) {
      errors.push({
        code: "MISSING_PATH",
        nodeId: node.id,
        message: `${node.id}: missing workspace path '${node.path}'`,
      });
    }
    for (const depId of node.dependsOn || []) {
      if (!nodeMap.has(depId)) {
        errors.push({
          code: "MISSING_DEP",
          nodeId: node.id,
          message: `${node.id}: missing dependency node '${depId}'`,
        });
        continue;
      }
      const depNode = nodeMap.get(depId);
      if (node.layer === "package" && depNode.layer === "app") {
        errors.push({
          code: "PKG_DEP_APP",
          nodeId: node.id,
          message: `${node.id}: package node cannot depend on app node '${depId}'`,
        });
      }
      if (node.layer === "app" && depNode.layer === "app") {
        errors.push({
          code: "APP_DEP_APP",
          nodeId: node.id,
          message: `${node.id}: app node cannot depend on app node '${depId}'`,
        });
      }
    }
  }
  const visitState = new Map<string, number>();
  const pathStack: string[] = [];
  const cycleSet = new Set<string>();
  function dfs(currentId: string) {
    const state = visitState.get(currentId) || 0;
    if (state === 1) {
      const idx = pathStack.indexOf(currentId);
      const cycleNodes = idx >= 0 ? [...pathStack.slice(idx), currentId] : [currentId];
      cycleSet.add(`cycle detected involving ${cycleNodes.join(" -> ")}`);
      return;
    }
    if (state === 2) return;
    visitState.set(currentId, 1);
    pathStack.push(currentId);
    const currentNode = nodeMap.get(currentId);
    for (const depId of (currentNode && currentNode.dependsOn) || []) {
      if (nodeMap.has(depId)) dfs(depId);
    }
    pathStack.pop();
    visitState.set(currentId, 2);
  }
  for (const node of nodes) {
    if ((visitState.get(node.id) || 0) === 0) dfs(node.id);
  }
  for (const msg of cycleSet) {
    errors.push({ code: "CYCLE", nodeId: null, message: msg });
  }
  return { ok: errors.length === 0, errors };
}

function canonicalizeValue(val: unknown): unknown {
  if (Array.isArray(val)) return val.map(canonicalizeValue);
  if (val !== null && typeof val === "object") {
    const sorted: Record<string, unknown> = {};
    const rec = val as Record<string, unknown>;
    for (const key of Object.keys(rec).sort()) {
      sorted[key] = canonicalizeValue(rec[key]);
    }
    return sorted;
  }
  return val;
}

function computeCanonicalFingerprint(obj: unknown): string {
  const canonical = JSON.stringify(canonicalizeValue(obj));
  let h1 = 0x811c9dc5;
  let h2 = 0x811c9dc5;
  for (let i = 0; i < canonical.length; i += 1) {
    const c = canonical.charCodeAt(i);
    h2 ^= c;
    h2 = Math.imul(h2, 0x01000193) >>> 0;
    h1 ^= (c + i) & 0xff;
    h1 = Math.imul(h1, 0x01000193) >>> 0;
  }
  return `${h1.toString(16).padStart(8, "0")}${h2.toString(16).padStart(8, "0")}`;
}

function constantTimeTokenMatch(provided: unknown, expected: unknown): boolean {
  const a = String(provided || "");
  const b = String(expected || "");
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

export function PortalWorkbench() {
  const [stageIndex, setStageIndex] = useState(0);
  const [activeTab, setActiveTab] = useState("graph");
  const [guidedMode, setGuidedMode] = useState(true);
  const [activeGlossaryKey, setActiveGlossaryKey] = useState("dag-layers");
  const [verifiedStages, setVerifiedStages] = useState(["stage-graph"]);
  const [tokenInput, setTokenInput] = useState(EXPECTED_OBLIVION_TOKEN);
  const [nodes, setNodes] = useState(() =>
    INITIAL_WORKSPACE_NODES.map((n) => ({ ...n, dependsOn: [...n.dependsOn] }))
  );

  const currentStage = WORKFLOW_STAGES[stageIndex] || WORKFLOW_STAGES[0];
  const graphReport = useMemo(() => validateGraphModel(nodes), [nodes]);
  const activeGlossary =
    GLOSSARY_ENTRIES.find((g) => g.key === activeGlossaryKey) || GLOSSARY_ENTRIES[0];

  const selectStage = useCallback((idx: number) => {
    const bounded = Math.max(0, Math.min(WORKFLOW_STAGES.length - 1, idx));
    const st = WORKFLOW_STAGES[bounded];
    setStageIndex(bounded);
    setActiveTab(st.tabKey);
    setActiveGlossaryKey(st.glossaryKey);
  }, []);

  const markVerified = useCallback((id: string) => {
    setVerifiedStages((prev) => (prev.includes(id) ? prev : [...prev, id]));
  }, []);

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto max-w-7xl px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className="rounded-md bg-indigo-600 px-2 py-0.5 font-mono text-[11px] font-bold text-white">
                tech-ref-portal
              </span>
              <h1 className="mt-1 text-xl font-extrabold tracking-tight sm:text-2xl">
                Portal Architecture &amp; Hardening Workbench
              </h1>
            </div>
            <button
              type="button"
              onClick={() => setGuidedMode((g) => !g)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-300 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-800 dark:border-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-200"
            >
              <Compass className="h-3.5 w-3.5" />
              <span>Guided Mode: {guidedMode ? "ON" : "OFF"}</span>
            </button>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {WORKFLOW_STAGES.map((st, idx) => (
              <button
                key={st.id}
                type="button"
                onClick={() => selectStage(idx)}
                className={`flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-left text-xs font-bold transition ${
                  idx === stageIndex
                    ? "border-indigo-600 bg-indigo-50/80 text-indigo-950 dark:border-indigo-400 dark:bg-indigo-950/50 dark:text-white"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300"
                }`}
              >
                <span className="truncate">
                  {st.stepNumber}. {st.shortLabel}
                </span>
                {verifiedStages.includes(st.id) && (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                )}
              </button>
            ))}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-8">
            <div className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 dark:border-slate-800 dark:bg-slate-900">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-lg font-extrabold">{currentStage.title}</h2>
                <button
                  type="button"
                  onClick={() => markVerified(currentStage.id)}
                  className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                >
                  Mark Verified
                </button>
              </div>
              {guidedMode && (
                <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 text-xs dark:border-amber-900/50 dark:bg-amber-950/20">
                    <div className="font-bold uppercase text-amber-900 dark:text-amber-300">
                      Why This Matters
                    </div>
                    <p className="mt-1 leading-relaxed">{currentStage.whyThisMatters}</p>
                  </div>
                  <div className="rounded-xl border border-sky-200 bg-sky-50/60 p-3 text-xs dark:border-sky-900/50 dark:bg-sky-950/20">
                    <div className="font-bold uppercase text-sky-900 dark:text-sky-300">
                      How It Works
                    </div>
                    <p className="mt-1 leading-relaxed">{currentStage.howItWorks}</p>
                  </div>
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 dark:border-slate-800 dark:bg-slate-900">
              <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-3 dark:border-slate-800">
                {[
                  { id: "graph", label: "Graph Inspector", icon: GitBranch },
                  { id: "resilience", label: "Resilience Primitives", icon: Activity },
                  { id: "http", label: "Oblivion HTTP", icon: Server },
                  { id: "termux", label: "Termux Heredoc", icon: Terminal },
                ].map((tab) => {
                  const Icon = tab.icon;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setActiveTab(tab.id)}
                      className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold ${
                        activeTab === tab.id
                          ? "bg-indigo-600 text-white"
                          : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
              </div>

              <div className="mt-4">
                {activeTab === "graph" && (
                  <div className="space-y-3">
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      {nodes.map((node) => (
                        <div
                          key={node.id}
                          className="rounded-xl border border-slate-200 p-3 text-xs dark:border-slate-800"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-bold">{node.id}</span>
                            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[10px] dark:bg-slate-800">
                              {node.layer}
                            </span>
                          </div>
                          <p className="mt-1 text-slate-600 dark:text-slate-300">
                            {node.summary}
                          </p>
                          <div className="mt-2 font-mono text-[11px] text-slate-500">
                            path: {node.path} | deps: {node.dependsOn.join(", ") || "none"}
                          </div>
                        </div>
                      ))}
                    </div>
                    <pre className="overflow-x-auto rounded-xl bg-slate-950 p-3 font-mono text-xs text-emerald-200">
                      {JSON.stringify(
                        {
                          ok: graphReport.ok,
                          nodeCount: nodes.length,
                          errors: graphReport.errors.map((e) => e.message),
                        },
                        null,
                        2
                      )}
                    </pre>
                  </div>
                )}

                {activeTab === "resilience" && (
                  <div className="space-y-3 text-xs">
                    <div className="rounded-xl border border-slate-200 p-3.5 dark:border-slate-800">
                      <div className="font-bold">
                        Sample Canonical Fingerprint: {computeCanonicalFingerprint({ b: 2, a: 1 })}
                      </div>
                      <p className="mt-1 text-slate-600 dark:text-slate-300">
                        Key order changes preserve canonical serialization; lease takeovers increment tokens monotonically; file_lock cleans up .meta sidecars on exit.
                      </p>
                    </div>
                  </div>
                )}

                {activeTab === "http" && (
                  <div className="space-y-3 text-xs">
                    <label className="block font-semibold">
                      X-Oblivion-Token Header Check
                      <input
                        type="text"
                        value={tokenInput}
                        onChange={(e) => setTokenInput(e.target.value)}
                        className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 font-mono dark:border-slate-700 dark:bg-slate-950"
                      />
                    </label>
                    <div className="rounded-lg bg-slate-950 p-3 font-mono text-emerald-200">
                      auth_valid:{" "}
                      {String(constantTimeTokenMatch(tokenInput, EXPECTED_OBLIVION_TOKEN))} |
                      max_body_bytes: {MAX_BODY_BYTES}
                    </div>
                  </div>
                )}

                {activeTab === "termux" && (
                  <pre className="overflow-x-auto rounded-xl bg-slate-950 p-3.5 font-mono text-xs text-emerald-200">
{`cd "$HOME/tech-ref-portal"
cat << 'EOF' | bash
set -euo pipefail
umask 077
python3 scripts/validate_portal_graph.py
PYTHONPATH=".:core/lib/ultra:scripts" python3 -X faulthandler -m unittest discover -s tests -v
EOF`}
                  </pre>
                )}
              </div>
            </div>
          </div>

          <aside className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 lg:col-span-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-indigo-700 dark:text-indigo-300">
              <BookOpen className="h-4 w-4" />
              <span>Field Guide</span>
            </div>
            <div className="rounded-xl border border-indigo-200/80 bg-indigo-50/50 p-3 dark:border-indigo-900/50 dark:bg-indigo-950/20">
              <div className="text-sm font-bold">{activeGlossary.term}</div>
              <p className="mt-1 text-xs leading-relaxed">{activeGlossary.summary}</p>
              <p className="mt-2 rounded bg-amber-100/70 p-2 text-xs text-amber-950 dark:bg-amber-950/50 dark:text-amber-200">
                Pitfall: {activeGlossary.pitfall}
              </p>
            </div>
            <div className="space-y-1.5">
              {GLOSSARY_ENTRIES.map((entry) => (
                <button
                  key={entry.key}
                  type="button"
                  onClick={() => setActiveGlossaryKey(entry.key)}
                  className={`w-full rounded-lg border px-3 py-2 text-left text-xs font-semibold ${
                    entry.key === activeGlossary.key
                      ? "border-indigo-500 bg-indigo-50/60 dark:bg-indigo-950/40"
                      : "border-slate-200 dark:border-slate-800"
                  }`}
                >
                  {entry.term}
                </button>
              ))}
            </div>
          </aside>
        </div>
      </main>
    </div>
  );
}

export default PortalWorkbench;
