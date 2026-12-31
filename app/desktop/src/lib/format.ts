import type { HistoryItem, Reason, ReviewItem, Vehicle } from "./types";

export function formatTime(value?: string) {
  if (!value) return "–";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  try {
    return date.toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" });
  } catch {
    return date.toLocaleString();
  }
}

export function timeAgo(value?: string) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const seconds = Math.round((Date.now() - date.getTime()) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} hr ago`;
  if (seconds < 604800) return `${Math.floor(seconds / 86400)} d ago`;
  return formatTime(value);
}

export function scanTime(value?: string) {
  if (!value) return "–";
  const match = /^(\d{2})\/(\d{2})\/(\d{4})\s+(\d{2}):(\d{2})/.exec(String(value));
  if (!match) return value;
  const [, day, month, year, hour, minute] = match;
  const now = new Date();
  if (
    Number(day) === now.getDate() &&
    Number(month) === now.getMonth() + 1 &&
    Number(year) === now.getFullYear()
  ) {
    return `${hour}:${minute}`;
  }
  return `${day}/${month} ${hour}:${minute}`;
}

export function sourceLabel(source?: string) {
  return source === "email" ? "Email" : "Manual";
}

export function displayNameFromEmail(email?: string) {
  const local = String(email || "").split("@")[0];
  if (!local) return "";
  const parts = local.split(/[._-]+/).filter(Boolean);
  if (!parts.length) return "";
  return parts
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function initialsFromEmail(email?: string) {
  const local = String(email || "").split("@")[0];
  if (!local) return "EC";
  const parts = local.split(/[._-]+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts[1][0] : local.slice(0, 2);
  return letters.toUpperCase();
}

export function statusLabel(item: HistoryItem) {
  if (item.manual_complete) return "Marked as completed";
  if (item.dismissed) return "Dismissed";
  if (item.needs_review) return "Needs review";
  if (item.status === "success") return "Completed";
  if (!item.status) return "Unknown";
  return item.status.charAt(0).toUpperCase() + item.status.slice(1);
}

export type Tone = "ok" | "warn" | "bad" | "neutral";

export function statusTone(item: HistoryItem): Tone {
  if (item.manual_complete) return "ok";
  if (item.dismissed) return "neutral";
  if (item.needs_review) return "warn";
  if (item.status === "success") return "ok";
  return "bad";
}

export function reasonKind(reason: Reason) {
  const kind = String(reason.kind || "").toLowerCase();
  const text = String(reason.text || "").toLowerCase();
  if (kind === "error" || text.includes("invalid") || text.includes("failed")) {
    return "error";
  }
  if (text.includes("accident")) return "accidents";
  if (text.includes("claim") || kind === "claims") return "claims";
  if (text.includes("ncd") || kind === "ncd") return "ncd";
  if (kind === "error") return "error";
  return "missing";
}

export function severityOf(item: ReviewItem) {
  const kinds = (item.reasons || []).map(reasonKind);
  if (kinds.includes("error")) return "error";
  if (kinds.includes("ncd")) return "ncd";
  if (kinds.includes("claims")) return "claims";
  return "missing";
}

export function attentionVehicles(vehicles?: Vehicle[]) {
  return (vehicles || []).filter((vehicle) => vehicle.attention);
}

export function emailState(
  status?: { status?: string; processing?: boolean } | null,
): {
  text: string;
  tone: Tone;
} {
  if (!status) return { text: "Loading", tone: "neutral" };
  if (status.processing && status.status !== "awaiting_login") {
    return { text: "Checking", tone: "ok" };
  }
  const map: Record<string, { text: string; tone: Tone }> = {
    running: { text: "Running", tone: "ok" },
    starting: { text: "Starting", tone: "warn" },
    awaiting_login: { text: "Sign-in needed", tone: "warn" },
    awaiting_catchup: { text: "Catch-up", tone: "warn" },
    scanning_catchup: { text: "Checking mail", tone: "warn" },
    stopping: { text: "Stopping", tone: "warn" },
    stopped: { text: "Paused", tone: "neutral" },
    error: { text: "Failed", tone: "bad" },
  };
  return map[status.status || ""] || { text: status.status || "Unknown", tone: "neutral" };
}

export function connectionState(
  status: StatusLike,
  email: EmailStatusLike,
): { text: string; tone: Tone | "idle" } {
  const token = status?.token || {};
  if (email?.login_required || (token.exists && !token.valid)) {
    return { text: "Sign-in needed", tone: "warn" };
  }
  if (email?.status === "error") return { text: "Failed", tone: "bad" };
  if (email?.running) return { text: "Watching", tone: "ok" };
  if (status) return { text: token.valid ? "Signed in" : "Not signed in", tone: token.valid ? "ok" : "idle" };
  return { text: "Checking...", tone: "idle" };
}

type StatusLike = { token?: { valid?: boolean; exists?: boolean } } | null;
type EmailStatusLike = {
  login_required?: boolean;
  status?: string;
  running?: boolean;
} | null;
