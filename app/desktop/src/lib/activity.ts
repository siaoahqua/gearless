import {
  Activity,
  AlertCircle,
  CheckCircle2,
  KeyRound,
  Mail,
  Pause,
  RefreshCw,
  Search,
  type LucideIcon,
} from "lucide-react";
import { scanTime, type Tone } from "./format";
import type { EmailStatus, LogEntry } from "./types";

export type ActivitySummary = {
  title: string;
  icon: LucideIcon;
  tone: Tone;
  time: string;
};

export type ActivityState = {
  id?: string;
  kind?: string;
  status?: string;
  identifier?: string;
};

function isProgressLog(message?: string) {
  const text = String(message || "").toLowerCase();
  return (
    text.startsWith("fetching ") ||
    text.startsWith("detected ") ||
    text.startsWith("searching ") ||
    text.startsWith("billableactionid") ||
    text.startsWith("checking the authorization") ||
    text.startsWith("looking for the okta") ||
    text.startsWith("using otp") ||
    text.startsWith("browserless gears login") ||
    text === "search complete."
  );
}

function activityId(message?: string) {
  const match = /(?:NRIC|FIN|UEN|Workpass|VRN|Commercial VRN)\s+([A-Z0-9]+)/i.exec(
    String(message || ""),
  );
  return match ? match[1].toUpperCase() : "";
}

function logKind(message?: string): Tone {
  const text = String(message || "").toLowerCase();
  if (/error|failed|timed out|could not|cannot/.test(text)) return "bad";
  if (/login|sign-in|retry|catch-up|code/.test(text)) return "warn";
  if (/checked|complete|success|found|started/.test(text)) return "ok";
  return "neutral";
}

export function activitySummary(
  email: EmailStatus | null,
  job: ActivityState | null,
): ActivitySummary {
  if (job && job.status !== "done") {
    return {
      title:
        job.kind === "login"
          ? "Signing in"
          : job.identifier
            ? `Searching ${job.identifier}`
            : "Checking",
      icon: job.kind === "login" ? KeyRound : Search,
      tone: "neutral",
      time: "",
    };
  }

  if (email?.status === "error") {
    return {
      title: "Outlook error",
      icon: AlertCircle,
      tone: "bad",
      time: email.last_scan ? scanTime(email.last_scan) : "",
    };
  }

  const logs = (email?.logs || [])
    .filter((entry) => !isProgressLog(entry.message))
    .map((entry) => ({ time: entry.time || "", message: entry.message || "" }));
  const last = logs[logs.length - 1];

  if (last) {
    const text = last.message.toLowerCase();
    if (text.includes("ncd check complete")) {
      const identifier = /ncd check complete for ([A-Z0-9]+)/i.exec(last.message);
      return {
        title: identifier ? `Completed ${identifier[1].toUpperCase()}` : "Completed",
        icon: CheckCircle2,
        tone: "ok",
        time: last.time,
      };
    }
    if (text.includes("checking ncd for")) {
      const identifier = activityId(last.message);
      return {
        title: identifier ? `Searching ${identifier}` : "Searching",
        icon: Search,
        tone: "neutral",
        time: last.time,
      };
    }
    if (text.includes("login complete")) {
      return { title: "Signed in", icon: CheckCircle2, tone: "ok", time: last.time };
    }
    if (text.includes("login required") || text.includes("logging in")) {
      return { title: "Signing in", icon: KeyRound, tone: "warn", time: last.time };
    }
    if (text.includes("scan complete") || text.includes("no new mail")) {
      return { title: "No new mail", icon: Mail, tone: "neutral", time: last.time };
    }
    if (text.includes("manual scan") || text.includes("scanning")) {
      return { title: "Checking Outlook", icon: RefreshCw, tone: "neutral", time: last.time };
    }
    if (text.includes("monitor started") || text.includes("watching")) {
      return { title: "Watching for mail", icon: Mail, tone: "neutral", time: last.time };
    }
    if (text.includes("failed") || text.includes("error")) {
      return { title: "Outlook error", icon: AlertCircle, tone: "bad", time: last.time };
    }
    return {
      title: last.message.slice(0, 80),
      icon: Activity,
      tone: logKind(last.message),
      time: last.time,
    };
  }

  if (email?.running) {
    return { title: "Watching for mail", icon: Mail, tone: "neutral", time: "" };
  }
  return { title: "Paused", icon: Pause, tone: "neutral", time: "" };
}

function simplifyLog(message: string) {
  const text = String(message || "").trim().replace(/\.$/, "");
  let match = /ncd check complete for ([A-Z0-9]+)/i.exec(text);
  if (match) return `Checked ${match[1].toUpperCase()}`;
  match = /checking ncd for ([A-Z0-9]+)/i.exec(text);
  if (match) return `Checking ${match[1].toUpperCase()}`;
  if (/scan complete/i.test(text)) {
    return text.replace(/\s*·.*$/, "");
  }
  if (/no new mail/i.test(text)) return "No new mail";
  if (/login complete/i.test(text)) return "Signed in";
  if (/login required/i.test(text)) return "Sign-in needed";
  if (/logging in/i.test(text)) return "Signing in";
  if (/monitor started|watching/i.test(text)) return "Monitor started";
  if (/monitor stopped|paused/i.test(text)) return "Monitor paused";
  if (/manual scan|scanning/i.test(text)) return "Checking Outlook";
  if (/sign-in valid|using saved session/i.test(text)) return "Using saved session";
  if (/reprocess/i.test(text)) return "Reprocessing last 24h";
  return text.length > 90 ? `${text.slice(0, 87)}...` : text;
}

export function activityEvents(
  email: EmailStatus | null,
  jobLogs: LogEntry[],
): { time: string; message: string }[] {
  const entries = [
    ...(email?.logs || []),
    ...jobLogs,
  ]
    .filter((entry) => entry.message && !isProgressLog(entry.message))
    .map((entry) => ({
      time: entry.time || "",
      message: simplifyLog(entry.message || ""),
    }))
    .filter((entry) => entry.message);

  return entries
    .sort((a, b) => String(b.time).localeCompare(String(a.time)))
    .slice(0, 40);
}
