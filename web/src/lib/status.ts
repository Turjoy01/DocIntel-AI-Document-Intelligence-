import type { Status } from "./types";

export type Tone = "neutral" | "primary" | "success" | "warning" | "danger" | "info";

export const STATUS_META: Record<Status, { label: string; tone: Tone }> = {
  queued: { label: "Queued", tone: "info" },
  processing: { label: "Reading", tone: "info" },
  ready: { label: "Ready", tone: "primary" },
  needs_review: { label: "Needs review", tone: "warning" },
  blocked: { label: "Blocked", tone: "danger" },
  duplicate: { label: "Duplicate", tone: "danger" },
  held: { label: "On hold", tone: "warning" },
  rejected: { label: "Rejected", tone: "neutral" },
  registered: { label: "Approved", tone: "success" },
  error: { label: "Error", tone: "danger" },
};

export const IN_FLIGHT: ReadonlySet<Status> = new Set(["queued", "processing"]);
export const ATTENTION: ReadonlySet<Status> = new Set(["needs_review", "blocked", "duplicate", "held", "error"]);
export const CLOSED: ReadonlySet<Status> = new Set(["registered", "rejected"]);
export const BLOCKING: ReadonlySet<Status> = new Set(["blocked", "duplicate", "error"]);

export const STATUS_TABS: Array<{ key: string; label: string; statuses: Status[] | null }> = [
  { key: "all", label: "All", statuses: null },
  { key: "processing", label: "Processing", statuses: ["queued", "processing"] },
  { key: "needs_review", label: "Needs review", statuses: ["needs_review"] },
  { key: "ready", label: "Ready", statuses: ["ready"] },
  { key: "blocked", label: "Blocked", statuses: ["blocked", "duplicate", "error"] },
  { key: "held", label: "On hold", statuses: ["held"] },
  { key: "registered", label: "Approved", statuses: ["registered"] },
  { key: "rejected", label: "Rejected", statuses: ["rejected"] },
];
