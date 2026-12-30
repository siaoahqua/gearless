import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircleIcon } from "lucide-react";
import { toast } from "sonner";
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { CloseButton } from "@/components/ui/close-button";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar";
import { Spinner } from "@/components/ui/spinner";
import { Toaster } from "@/components/ui/sonner";
import { AccountDialog } from "@/components/account-dialog";
import { AppContextMenu } from "@/components/app-context-menu";
import { AppSidebar } from "@/components/app-sidebar";
import { CaseSheet } from "@/components/case-sheet";
import { ConfirmDialog } from "@/components/confirm-dialog";
import {
  EmailComposeDialog,
  type ComposeState,
} from "@/components/email-compose-dialog";
import { OtpDialog } from "@/components/otp-dialog";
import { ProcessEmailsModal } from "@/components/process-emails-modal";
import { WindowControls } from "@/components/window-controls";
import { AutomationView } from "@/views/automation-view";
import { DashboardView } from "@/views/dashboard-view";
import { SearchView } from "@/views/search-view";
import { HistoryView } from "@/views/history-view";
import { SettingsView } from "@/views/settings-view";
import { useUpdater } from "@/hooks/use-updater";
import { api, quitDesktop } from "@/lib/api";
import { classifyIdentifier } from "@/lib/identifier";
import { buildResultText, resultEmailSubject } from "@/lib/result-text";
import type {
  ActiveJob,
  CheckedEmail,
  ConfirmOptions,
  ConfirmState,
  EmailConfig,
  EmailHistoryItem,
  EmailMatch,
  EmailReply,
  EmailStatus,
  HistoryDetail,
  HistoryItem,
  Job,
  LogEntry,
  OutlookFolder,
  ResultData,
  ReviewItem,
  SentEmail,
  Status,
  View,
} from "@/lib/types";

const VIEW_META: Record<View, string> = {
  dashboard: "Dashboard",
  automation: "Automation",
  search: "Search",
  history: "History",
  settings: "Settings",
};

const VIEWS = Object.keys(VIEW_META) as View[];

function displayName(email?: string) {
  const local = String(email || "").split("@")[0];
  if (!local) return "User";
  const parts = local.split(/[._-]+/).filter(Boolean);
  if (!parts.length) return "User";
  return parts
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function viewFromHash(): View {
  const name = window.location.hash.replace(/^#\/?/, "");
  return VIEWS.includes(name as View) ? (name as View) : "dashboard";
}

export default function App() {
  const [view, setView] = useState<View>(viewFromHash);
  const [status, setStatus] = useState<Status | null>(null);
  const [email, setEmail] = useState<EmailStatus | null>(null);
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);
  const [checkedEmails, setCheckedEmails] = useState<CheckedEmail[]>([]);
  const [sentEmails, setSentEmails] = useState<SentEmail[]>([]);
  const [replies, setReplies] = useState<EmailReply[]>([]);
  const [reviewFilter, setReviewFilter] = useState("all");
  const [automationTab, setAutomationTab] = useState("controls");
  const [historyTab, setHistoryTab] = useState<"checks" | "emails">("checks");
  const [historyFilter, setHistoryFilter] = useState("all");
  const [historySource, setHistorySource] = useState("all");
  const [historyQuery, setHistoryQuery] = useState("");
  const [emailQuery, setEmailQuery] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [result, setResult] = useState<{ data: ResultData; identifier: string } | null>(null);
  const [activeJob, setActiveJob] = useState<ActiveJob | null>(null);
  const [jobState, setJobState] = useState<Job | null>(null);
  const [jobLogs, setJobLogs] = useState<LogEntry[]>([]);
  const [otpOpen, setOtpOpen] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [otpBusy, setOtpBusy] = useState(false);
  const [confirm, setConfirm] = useState<ConfirmState | null>(null);
  const [error, setError] = useState("");
  const [compose, setCompose] = useState<ComposeState | null>(null);
  const [composeResult, setComposeResult] = useState<ResultData | null>(null);
  const [composeBusy, setComposeBusy] = useState(false);
  const [caseOpen, setCaseOpen] = useState(false);
  const [caseItem, setCaseItem] = useState<HistoryDetail | null>(null);
  const [caseReview, setCaseReview] = useState<ReviewItem | null>(null);
  const [caseLoading, setCaseLoading] = useState(false);
  const [caseError, setCaseError] = useState<string | null>(null);
  const { updater, checkForUpdates, installNow } = useUpdater();
  const [config, setConfig] = useState<EmailConfig>({
    poll_seconds: 10,
    cooldown_seconds: 0,
    auto_start: false,
    auto_login: false,
    subject_filter: "NCD CHECK",
    variable_labels: {
      NRIC: "NRIC",
      VRN: "VRN",
      UEN: "UEN",
      FIN: "FIN",
      WORKPASS: "Workpass",
    },
    label_mappings: [
      { label: "NRIC", key: "NRIC" },
      { label: "VRN", key: "VRN" },
      { label: "UEN", key: "UEN" },
      { label: "FIN", key: "FIN" },
      { label: "Workpass", key: "WORKPASS" },
    ],
    templates: [
      {
        name: "NCD CHECK",
        subject_filter: "NCD CHECK",
        label_mappings: [
          { label: "NRIC", key: "NRIC" },
          { label: "VRN", key: "VRN" },
          { label: "UEN", key: "UEN" },
          { label: "FIN", key: "FIN" },
          { label: "Workpass", key: "WORKPASS" },
        ],
      },
    ],
    reply_templates: [
      {
        id: "default",
        name: "Default template",
        modules: [
          "current_insurer",
          "current_ncd",
          "renewal_ncd",
          "ncd_protection",
          "accidents_past_3_years",
          "total_claim_amount_past_3_years",
        ],
      },
    ],
    default_reply_template: "default",
    gears_email: "",
    move_okta_email_to_trash: false,
    reply_email_folder_id: "",
    reply_email_folder_store_id: "",
    reply_email_folder_name: "",
  });
  const [configLoaded, setConfigLoaded] = useState(false);
  const [addresses, setAddresses] = useState<string[]>([]);
  const [folderOptions, setFolderOptions] = useState<OutlookFolder[]>([]);
  const [foldersLoading, setFoldersLoading] = useState(false);
  const [foldersError, setFoldersError] = useState("");
  const [credEmail, setCredEmail] = useState("");
  const [credPassword, setCredPassword] = useState("");
  const [stopped, setStopped] = useState(false);
  const [searchLoading, setSearchLoading] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [processEmailsOpen, setProcessEmailsOpen] = useState(false);

  const handledLoginJob = useRef<string | null>(null);
  const replyDirtyIds = useRef<Set<number>>(new Set());
  const replyLocalBodies = useRef<Map<number, string>>(new Map());
  const replyMutationSeq = useRef(0);

  const showError = useCallback((message: string) => {
    const text = message || "Something went wrong.";
    setError(text);
    toast.error(text);
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      setStatus(await api<Status>("/api/status"));
    } catch {
      setStatus(null);
    }
  }, []);

  const loadSavedCredentials = useCallback(async () => {
    try {
      const data = await api<{
        configured?: boolean;
        email_full?: string;
        password?: string;
      }>("/api/credentials");
      if (!data.configured) return;
      setCredEmail((current) => current || data.email_full || "");
      setCredPassword((current) => current || data.password || "");
    } catch {
      // Saved credentials are loaded into the sign-in card when available.
    }
  }, []);

  const refreshEmail = useCallback(async () => {
    try {
      const data = await api<EmailStatus>("/api/email-monitor/status");
      setEmail(data);
      return data;
    } catch {
      setEmail(null);
      return null;
    }
  }, []);

  const refreshHistory = useCallback(async () => {
    try {
      const data = await api<{ items: HistoryItem[] }>("/api/history");
      setHistoryItems(data.items || []);
    } catch {
      setHistoryItems([]);
    }
  }, []);

  const refreshReplies = useCallback(async () => {
    const seqAtRequest = replyMutationSeq.current;
    try {
      const data = await api<{ items: EmailReply[] }>("/api/email-replies");
      if (seqAtRequest !== replyMutationSeq.current) return;
      const items = data.items || [];
      setReplies((prev) => {
        const previousById = new Map(prev.map((item) => [item.id, item]));
        for (const id of Array.from(replyDirtyIds.current)) {
          if (!items.some((item) => item.id === id)) {
            replyDirtyIds.current.delete(id);
            replyLocalBodies.current.delete(id);
          }
        }
        return items.map((item) => {
          if (!replyDirtyIds.current.has(item.id)) return item;
          const localBody = replyLocalBodies.current.get(item.id);
          return localBody !== undefined ? { ...item, body: localBody } : item;
        });
      });
    } catch {
      if (seqAtRequest !== replyMutationSeq.current) return;
      if (replyDirtyIds.current.size === 0) setReplies([]);
    }
  }, []);

  const refreshCheckedEmails = useCallback(async () => {
    try {
      const data = await api<{ items: CheckedEmail[] }>(
        "/api/checked-emails",
      );
      setCheckedEmails(data.items || []);
    } catch {
      setCheckedEmails([]);
    }
  }, []);

  const refreshSentEmails = useCallback(async () => {
    try {
      const data = await api<{ items: SentEmail[] }>("/api/sent-emails");
      setSentEmails(data.items || []);
    } catch {
      setSentEmails([]);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    await Promise.allSettled([
      refreshStatus(),
      refreshEmail(),
      refreshHistory(),
      refreshReplies(),
      refreshCheckedEmails(),
      refreshSentEmails(),
    ]);
  }, [
    refreshStatus,
    refreshEmail,
    refreshHistory,
    refreshReplies,
    refreshCheckedEmails,
    refreshSentEmails,
  ]);

  const addressesLoaded = useRef(false);
  const [addressesLoading, setAddressesLoading] = useState(false);

  const loadAddresses = useCallback(async (force = false) => {
    if (!force && addressesLoaded.current) return;
    setAddressesLoading(true);
    try {
      const data = await api<{ addresses: string[] }>("/api/outlook/addresses");
      setAddresses(data.addresses || []);
      addressesLoaded.current = true;
    } catch {
      // Suggestions are optional; the saved email is still available.
    } finally {
      setAddressesLoading(false);
    }
  }, []);

  const foldersLoaded = useRef(false);
  const foldersRequestPending = useRef(false);
  const loadFolders = useCallback(async (force = false) => {
    if (!force && (foldersLoaded.current || foldersRequestPending.current)) {
      return;
    }
    foldersRequestPending.current = true;
    setFoldersLoading(true);
    setFoldersError("");
    try {
      const data = await api<{ folders: OutlookFolder[]; error?: string }>(
        "/api/outlook/folders",
      );
      setFolderOptions(data.folders || []);
      if (data.error) {
        setFoldersError(data.error);
      } else {
        foldersLoaded.current = true;
      }
    } catch (err) {
      setFolderOptions([]);
      setFoldersError(err instanceof Error ? err.message : String(err));
    } finally {
      foldersRequestPending.current = false;
      setFoldersLoading(false);
    }
  }, []);

  const navigate = useCallback((next: View) => {
    setView(next);
    setError("");
    if (window.location.hash !== `#/${next}`) {
      window.history.replaceState(null, "", `#/${next}`);
    }
  }, []);

  useEffect(() => {
    const onHashChange = () => setView(viewFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    const preventNativeMenu = (event: MouseEvent) => event.preventDefault();
    document.addEventListener("contextmenu", preventNativeMenu);
    return () => document.removeEventListener("contextmenu", preventNativeMenu);
  }, []);

  const autoUpdateChecked = useRef(false);
  useEffect(() => {
    if (autoUpdateChecked.current) return;
    autoUpdateChecked.current = true;
    const timer = window.setTimeout(() => {
      void checkForUpdates({ auto: true });
    }, 2500);
    return () => window.clearTimeout(timer);
  }, [checkForUpdates]);

  useEffect(() => {
    setError("");
    setCaseOpen(false);
    if (view === "history" || view === "automation") refreshHistory();
    if (view === "history") {
      refreshCheckedEmails();
      refreshSentEmails();
    }
    if (view === "dashboard" || view === "automation" || view === "settings") {
      refreshStatus();
      refreshEmail();
    }
    if (view === "automation") refreshReplies();
  }, [
    view,
    refreshStatus,
    refreshEmail,
    refreshHistory,
    refreshReplies,
    refreshCheckedEmails,
    refreshSentEmails,
  ]);

  useEffect(() => {
    refreshAll();
    loadSavedCredentials();
    const emailTimer = window.setInterval(() => {
      refreshEmail();
      refreshReplies();
    }, 5000);
    const statusTimer = window.setInterval(refreshStatus, 30000);
    const historyTimer = window.setInterval(() => {
      refreshHistory();
      refreshCheckedEmails();
      refreshSentEmails();
    }, 15000);
    return () => {
      window.clearInterval(emailTimer);
      window.clearInterval(statusTimer);
      window.clearInterval(historyTimer);
    };
  }, [
    refreshAll,
    refreshEmail,
    refreshReplies,
    refreshStatus,
    refreshHistory,
    refreshCheckedEmails,
    refreshSentEmails,
    loadSavedCredentials,
  ]);

  useEffect(() => {
    if (email?.config && !configLoaded) {
      setConfig({
        poll_seconds: 10,
        cooldown_seconds: 0,
        auto_start: false,
        auto_login: false,
        subject_filter: "NCD CHECK",
        variable_labels: {
          NRIC: "NRIC",
          VRN: "VRN",
          UEN: "UEN",
          FIN: "FIN",
          WORKPASS: "Workpass",
        },
        label_mappings: [
          { label: "NRIC", key: "NRIC" },
          { label: "VRN", key: "VRN" },
          { label: "UEN", key: "UEN" },
          { label: "FIN", key: "FIN" },
          { label: "Workpass", key: "WORKPASS" },
        ],
        templates: [
          {
            name: "NCD CHECK",
            subject_filter: "NCD CHECK",
            label_mappings: [
              { label: "NRIC", key: "NRIC" },
              { label: "VRN", key: "VRN" },
              { label: "UEN", key: "UEN" },
              { label: "FIN", key: "FIN" },
              { label: "Workpass", key: "WORKPASS" },
            ],
          },
        ],
        reply_templates: [
          {
            id: "default",
            name: "Default template",
            modules: [
              "current_insurer",
              "current_ncd",
              "renewal_ncd",
              "ncd_protection",
              "accidents_past_3_years",
              "total_claim_amount_past_3_years",
            ],
          },
        ],
        default_reply_template: "default",
        gears_email: "",
        move_okta_email_to_trash: false,
        reply_email_folder_id: "",
        reply_email_folder_store_id: "",
        reply_email_folder_name: "",
        ...email.config,
      });
      setConfigLoaded(true);
    }
  }, [email, configLoaded]);

  const attachJob = useCallback((id: string, kind: string, jobIdentifier?: string) => {
    setActiveJob({ id, kind, identifier: jobIdentifier });
    setJobState({ id, kind, identifier: jobIdentifier, status: "queued" });
    setJobLogs([]);
    setOtpOpen(false);
    setOtpCode("");
    setError("");
    sessionStorage.setItem(
      "gearlessJobId",
      JSON.stringify({ id, kind, identifier: jobIdentifier }),
    );
  }, []);

  useEffect(() => {
    const raw = sessionStorage.getItem("gearlessJobId");
    if (!raw) return;
    try {
      const saved = JSON.parse(raw) as { id?: string; kind?: string; identifier?: string };
      if (saved?.id) attachJob(saved.id, saved.kind || "search", saved.identifier);
    } catch {
      attachJob(raw, "search");
    }
  }, [attachJob]);

  useEffect(() => {
    if (!activeJob) return;
    let cancelled = false;
    let timer: number | undefined;

    const tick = async () => {
      try {
        const data = await api<Job>(`/api/job/${encodeURIComponent(activeJob.id)}`);
        if (cancelled) return;
        setJobState(data);
        setJobLogs(data.logs || []);

        if (data.status === "otp_required") setOtpOpen(true);

        if (data.status === "done") {
          setOtpOpen(false);
          sessionStorage.removeItem("gearlessJobId");
          setActiveJob(null);
          setJobState(null);
          setJobLogs(data.logs || []);
          if (data.kind === "search" && data.result) {
            setView("search");
            window.history.replaceState(null, "", "#/search");
            setResult({
              data: data.result,
              identifier: data.identifier || data.nric || "",
            });
          } else if (data.kind === "login") {
            toast("Signed in to GEARS.");
          }
          refreshAll();
          return;
        }

        if (data.status === "error") {
          setOtpOpen(false);
          sessionStorage.removeItem("gearlessJobId");
          setActiveJob(null);
          setJobState(null);
          showError(data.error || "The job failed.");
          refreshAll();
          return;
        }

        timer = window.setTimeout(tick, 1000);
      } catch (err) {
        if (cancelled) return;
        const message = err instanceof Error ? err.message : String(err);
        if (message.toLowerCase().includes("job not found")) {
          sessionStorage.removeItem("gearlessJobId");
          setActiveJob(null);
          setJobState(null);
          setJobLogs([]);
        } else {
          setActiveJob(null);
          setJobState(null);
          showError(message);
        }
      }
    };

    tick();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [activeJob, refreshAll, showError]);

  const startLogin = useCallback(async () => {
    if (activeJob) return;
    let jobId = email?.login_job_id;
    if (!jobId) {
      try {
        const data = await api<{ job_id: string }>("/api/login", {
          method: "POST",
          body: {},
        });
        jobId = data.job_id;
      } catch (err) {
        const current = await refreshEmail();
        jobId = current?.login_job_id;
        if (!jobId) {
          showError(err instanceof Error ? err.message : String(err));
          return;
        }
      }
    }
    attachJob(jobId, "login");
  }, [activeJob, email?.login_job_id, refreshEmail, attachJob, showError]);

  useEffect(() => {
    if (!email?.login_required || !email.login_job_id) return;
    if (activeJob) return;
    if (handledLoginJob.current === email.login_job_id) return;
    handledLoginJob.current = email.login_job_id;
    attachJob(email.login_job_id, "login");
  }, [email, activeJob, attachJob]);

  const autoLoginAttempted = useRef(false);
  useEffect(() => {
    if (autoLoginAttempted.current) return;
    if (!config.auto_login) return;
    if (!status || !email) return;
    if (activeJob) return;
    if (!status.credentials?.configured) return;
    if (status.token?.valid) return;
    autoLoginAttempted.current = true;
    startLogin();
  }, [config.auto_login, status, email, activeJob, startLogin]);

  const submitOtp = useCallback(async () => {
    if (!activeJob) return;
    if (!otpCode.trim()) {
      showError("Enter the one-time code first.");
      return;
    }
    setOtpBusy(true);
    try {
      await api("/api/otp", {
        method: "POST",
        body: { job_id: activeJob.id, code: otpCode.trim() },
      });
      setOtpOpen(false);
      setOtpCode("");
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    } finally {
      setOtpBusy(false);
    }
  }, [activeJob, otpCode, showError]);

  const askConfirm = useCallback(
    (options: ConfirmOptions, action: () => void | Promise<void>) => {
      setConfirm({ ...options, onConfirm: action });
    },
    [],
  );

  const runConfirm = async () => {
    const action = confirm?.onConfirm;
    setConfirm(null);
    if (!action) return;
    try {
      await action();
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const startSearch = useCallback(async () => {
    if (activeJob) return;
    const detected = classifyIdentifier(identifier);
    if (!detected.normalized) {
      return;
    }
    if (detected.type === "invalid") {
      showError(`${detected.message}. Check the number and try again.`);
      return;
    }
    setSearchLoading(true);
    setError("");
    setResult(null);
    try {
      const data = await api<{ job_id: string }>("/api/search", {
        method: "POST",
        body: { identifier: detected.normalized },
      });
      attachJob(data.job_id, "search", detected.normalized);
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    } finally {
      setSearchLoading(false);
    }
  }, [activeJob, identifier, attachJob, showError]);

  const openCase = useCallback(
    async (id: number) => {
      setCaseOpen(true);
      setCaseLoading(true);
      setCaseError(null);
      setCaseItem(null);
      const review =
        (status?.history_stats?.review_items || []).find((item) => item.id === id) ||
        null;
      setCaseReview(review);
      try {
        const item = await api<HistoryDetail>(`/api/history/${id}`);
        setCaseItem(item);
      } catch (err) {
        setCaseError(err instanceof Error ? err.message : String(err));
      } finally {
        setCaseLoading(false);
      }
    },
    [status],
  );

  const completeCase = (id: number) =>
    askConfirm(
      {
        title: "Mark as completed?",
        text: "History will show Marked as completed.",
        confirmLabel: "Mark as completed",
        danger: false,
      },
      async () => {
        await api(`/api/history/${id}/complete`, { method: "POST", body: {} });
        setCaseOpen(false);
        toast("Marked as completed.");
        await refreshAll();
      },
    );

  const dismissCase = (id: number) =>
    askConfirm(
      {
        title: "Dismiss this case?",
        text: "History will show Dismissed.",
        confirmLabel: "Dismiss",
        danger: false,
      },
      async () => {
        await api(`/api/history/${id}/dismiss`, { method: "POST", body: {} });
        setCaseOpen(false);
        toast("Dismissed.");
        await refreshAll();
      },
    );

  const deleteHistory = (id: number) =>
    askConfirm(
      {
        title: "Delete this check?",
        text: "The stored result will be removed from history. This cannot be undone.",
        confirmLabel: "Delete",
      },
      async () => {
        await api(`/api/history/${id}`, { method: "DELETE" });
        setCaseOpen(false);
        toast("Check deleted.");
        await refreshAll();
      },
    );

  const deleteMany = (ids: number[]) => {
    if (!ids.length) return;
    askConfirm(
      {
        title: `Delete ${ids.length} check${ids.length === 1 ? "" : "s"}?`,
        text: "The selected checks and results will be removed from this PC. This cannot be undone.",
        confirmLabel: "Delete",
      },
      async () => {
        for (const id of ids) {
          await api(`/api/history/${id}`, { method: "DELETE" });
        }
        setCaseOpen(false);
        toast(`${ids.length} check${ids.length === 1 ? "" : "s"} deleted.`);
        await refreshAll();
      },
    );
  };

  const deleteEmails = (emails: EmailHistoryItem[]) => {
    if (!emails.length) return;
    askConfirm(
      {
        title: `Delete ${emails.length} email${emails.length === 1 ? "" : "s"}?`,
        text: "The selected emails will be removed from this PC. This cannot be undone.",
        confirmLabel: "Delete",
      },
      async () => {
        for (const email of emails) {
          if (email.kind === "checked") {
            await api(`/api/checked-emails/${email.id}`, {
              method: "DELETE",
            });
          } else {
            await api(`/api/sent-emails/${email.id}`, {
              method: "DELETE",
            });
          }
        }
        toast(
          `${emails.length} email${emails.length === 1 ? "" : "s"} deleted.`,
        );
        await refreshAll();
      },
    );
  };

  const openInGears = useCallback(
    async (data: ResultData) => {
      if (!data?.billableActionID) {
        toast.error("No billable search ID is available for this result.");
        return;
      }
      const target = data.input || data.identifier || data.nric;
      if (!target) {
        toast.error("No identifier is available for this result.");
        return;
      }
      const detected = classifyIdentifier(target);
      const searchType =
        data.search_type || (detected.type === "vehicle" ? "vehicle" : "person");
      try {
        const response = await api<{ message?: string }>("/api/open-in-gears", {
          method: "POST",
          body: {
            identifier: target,
            search_type: searchType,
            billableActionID: data.billableActionID,
          },
        });
        toast(response.message || "Opened GEARS.");
      } catch (err) {
        showError(err instanceof Error ? err.message : String(err));
      }
    },
    [showError],
  );

  const copyCase = async (item: HistoryDetail, _review: ReviewItem | null) => {
    try {
      await navigator.clipboard.writeText(buildResultText(item.result));
      toast("Copied.");
    } catch {
      showError("Could not copy to the clipboard.");
    }
  };

  const renderComposeTemplate = useCallback(
    async (
      data: ResultData | null,
      templateId: string,
      recipient: string,
      checkedEmailId?: number,
    ): Promise<string | null> => {
      try {
        const response = await api<{ body: string }>(
          "/api/email-template/render",
          {
            method: "POST",
            body: {
              result: data || undefined,
              checked_email_id: checkedEmailId,
              template_id: templateId,
              recipient,
            },
          },
        );
        return response.body || null;
      } catch {
        return null;
      }
    },
    [],
  );

  const openCompose = useCallback(
    (data: ResultData) => {
      const templateId =
        config.default_reply_template ||
        config.reply_templates?.[0]?.id ||
        "default";
      setComposeResult(data);
      setCompose({
        to: "",
        subject: resultEmailSubject(data),
        body: buildResultText(data),
        templateId,
      });
      renderComposeTemplate(data, templateId, "").then((body) => {
        if (body) {
          setCompose((current) =>
            current && current.to === ""
              ? { ...current, body }
              : current,
          );
        }
      });
    },
    [
      config.default_reply_template,
      config.reply_templates,
      renderComposeTemplate,
    ],
  );

  const selectComposeTemplate = async (templateId: string) => {
    if (!compose) return;
    if (!composeResult && !compose.checkedEmailId) return;
    const body = await renderComposeTemplate(
      composeResult,
      templateId,
      compose.to.trim(),
      compose.checkedEmailId,
    );
    if (!body) return;
    setCompose((current) =>
      current
        ? { ...current, templateId, body }
        : current,
    );
  };

  const refreshComposeRecipient = async () => {
    if (!compose || !compose.templateId) return;
    if (!composeResult && !compose.checkedEmailId) return;
    if (!compose.to.includes("@")) return;
    const body = await renderComposeTemplate(
      composeResult,
      compose.templateId,
      compose.to.trim(),
      compose.checkedEmailId,
    );
    if (!body) return;
    setCompose((current) =>
      current && current.templateId === compose.templateId
        ? { ...current, body }
        : current,
    );
  };

  const openReplyEmail = async (email: CheckedEmail) => {
    try {
      const data = await api<{
        item: CheckedEmail;
        draft: {
          to?: string;
          subject?: string;
          body?: string;
          template_id?: string;
        };
      }>(`/api/checked-emails/${email.id}`);
      const draft = data.draft || {};
      setComposeResult(null);
      setCompose({
        to: draft.to || email.sender || "",
        subject: draft.subject || `RE: ${email.subject || "NCD CHECK"}`,
        body: draft.body || "",
        templateId:
          draft.template_id ||
          config.default_reply_template ||
          config.reply_templates?.[0]?.id ||
          "default",
        checkedEmailId: email.id,
      });
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const sendCompose = async () => {
    if (!compose) return;
    if (!compose.to.includes("@")) {
      showError("Enter a valid recipient email.");
      return;
    }
    setComposeBusy(true);
    try {
      await api("/api/send-email", {
        method: "POST",
        body: {
          to: compose.to.trim(),
          subject: compose.subject.trim(),
          body: compose.body,
          checked_email_id: compose.checkedEmailId,
        },
      });
      toast("Email sent.");
      setCompose(null);
      setComposeResult(null);
      await Promise.allSettled([
        refreshCheckedEmails(),
        refreshSentEmails(),
        refreshReplies(),
      ]);
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    } finally {
      setComposeBusy(false);
    }
  };

  const copyResult = async () => {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(buildResultText(result.data));
      toast("Copied.");
    } catch {
      showError("Could not copy to the clipboard.");
    }
  };

  const saveConfig = useCallback(
    async (notify: boolean) => {
      try {
        const data = await api<EmailStatus>("/api/email-monitor/config", {
          method: "POST",
          body: {
            poll_seconds: 10,
            cooldown_seconds: 0,
            auto_start: Boolean(config.auto_start),
            auto_login: Boolean(config.auto_login),
            subject_filter: String(config.subject_filter || "NCD CHECK").trim(),
            variable_labels: config.variable_labels || {},
            label_mappings: config.label_mappings || [],
            templates: config.templates || [],
            reply_templates: config.reply_templates || [],
            default_reply_template: config.default_reply_template || "default",
            gears_email: String(config.gears_email || "").trim(),
            move_okta_email_to_trash: Boolean(
              config.move_okta_email_to_trash,
            ),
            reply_email_folder_id: String(config.reply_email_folder_id || ""),
            reply_email_folder_store_id: String(
              config.reply_email_folder_store_id || "",
            ),
            reply_email_folder_name: String(config.reply_email_folder_name || ""),
          },
        });
        setEmail(data);
        if (notify) toast("Settings saved.");
        return data;
      } catch (err) {
        showError(err instanceof Error ? err.message : String(err));
        return null;
      }
    },
    [config, showError],
  );

  const autoSaveReady = useRef(false);
  useEffect(() => {
    if (!configLoaded) return;
    if (!autoSaveReady.current) {
      autoSaveReady.current = true;
      return;
    }
    const timer = window.setTimeout(() => {
      saveConfig(false);
    }, 600);
    return () => window.clearTimeout(timer);
  }, [config, configLoaded, saveConfig]);

  const toggleMonitor = async () => {
    try {
      if (email?.running) {
        const data = await api<EmailStatus>("/api/email-monitor/stop", {
          method: "POST",
          body: {},
        });
        setEmail(data);
        toast("Automation paused.");
      } else {
        const saved = await saveConfig(false);
        if (!saved) return;
        const data = await api<EmailStatus>("/api/email-monitor/start", {
          method: "POST",
          body: {},
        });
        setEmail(data);
        toast("Automation started.");
      }
      refreshStatus();
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const scanNow = async () => {
    try {
      const data = await api<EmailStatus>("/api/email-monitor/scan-now", {
        method: "POST",
        body: {},
      });
      setEmail(data);
      toast("Scan requested.");
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const syncOutlook = async () => {
    try {
      const data = await api<{ ok?: boolean; error?: string }>("/api/outlook/sync", {
        method: "POST",
        body: {},
      });
      if (data.ok) toast("Outlook sync started.");
      else toast.error(data.error || "Sync failed.");
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const previewEmails = async (from: Date, to: Date) => {
    try {
      const saved = await saveConfig(false);
      if (!saved) return null;
      const data = await api<{ matches: EmailMatch[] }>(
        "/api/email-monitor/preview",
        {
          method: "POST",
          body: { start: from.toISOString(), end: to.toISOString() },
        },
      );
      return data.matches;
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
      return null;
    }
  };

  const processSelectedEmails = async (matches: EmailMatch[]) => {
    try {
      const data = await api<EmailStatus>(
        "/api/email-monitor/process-selected",
        { method: "POST", body: { matches } },
      );
      setEmail(data);
      toast(`Processing ${matches.length} selected email${matches.length === 1 ? "" : "s"}.`);
      refreshStatus();
      return true;
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
      return false;
    }
  };

  const sendReply = (reply: EmailReply) =>
    askConfirm(
      {
        title: "Send this reply?",
        text: `To: ${reply.to_address || "unknown"}\nSubject: ${reply.subject || "NCD reply"}\n\nReview the template in Mailing before sending.`,
        confirmLabel: "Send reply",
        danger: false,
      },
      async () => {
        await api(`/api/email-replies/${reply.id}/send`, {
          method: "POST",
          body: { body: reply.body },
        });
        toast("Reply sent.");
        await refreshReplies();
        await refreshHistory();
        await refreshCheckedEmails();
        await refreshSentEmails();
      },
    );

  const dismissReply = (reply: EmailReply) =>
    askConfirm(
      {
        title: "Dismiss this reply?",
        text: `The reply to ${reply.to_address || "the sender"} will not be sent.`,
        confirmLabel: "Dismiss",
        danger: false,
      },
      async () => {
        await api(`/api/email-replies/${reply.id}`, { method: "DELETE" });
        toast("Reply dismissed.");
        await refreshReplies();
      },
    );

  const renderReplyTemplate = async (replyId: number, templateId: string) => {
    try {
      const data = await api<{ item: EmailReply }>(
        `/api/email-replies/${replyId}/render`,
        { method: "POST", body: { template_id: templateId } },
      );
      replyMutationSeq.current += 1;
      replyDirtyIds.current.delete(replyId);
      replyLocalBodies.current.delete(replyId);
      setReplies((prev) =>
        prev.map((item) => (item.id === replyId ? data.item : item)),
      );
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const editReplyBody = (replyId: number, body: string) => {
    replyDirtyIds.current.add(replyId);
    replyLocalBodies.current.set(replyId, body);
    replyMutationSeq.current += 1;
    setReplies((prev) =>
      prev.map((item) => (item.id === replyId ? { ...item, body } : item)),
    );
  };

  const saveReplyBody = async (replyId: number, body: string) => {
    try {
      await api(`/api/email-replies/${replyId}/body`, {
        method: "PUT",
        body: { body },
      });
      replyMutationSeq.current += 1;
      if (replyLocalBodies.current.get(replyId) === body) {
        replyDirtyIds.current.delete(replyId);
        replyLocalBodies.current.delete(replyId);
      }
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const recheckEmail = async (id: number) => {
    try {
      await api(`/api/checked-emails/${id}/recheck`, {
        method: "POST",
        body: {},
      });
      toast("Email queued to check again.");
      await refreshCheckedEmails();
      await refreshEmail();
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const setLoginMode = async (mode: string) => {
    try {
      await api("/api/login-mode", { method: "POST", body: { mode } });
      setStatus((prev) => (prev ? { ...prev, login_mode: mode } : prev));
      toast("Saved.");
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const signIn = async () => {
    const emailValue = credEmail.trim();
    if (!emailValue || !credPassword) {
      showError("Enter both email and password.");
      return;
    }
    try {
      await api("/api/credentials", {
        method: "POST",
        body: { email: emailValue, password: credPassword },
      });
      setAccountOpen(false);
      const data = await api<{ job_id: string }>("/api/login", {
        method: "POST",
        body: {},
      });
      attachJob(data.job_id, "login");
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
    }
  };

  const signInSaved = () => {
    setAccountOpen(false);
    startLogin();
  };

  const signOut = () =>
    askConfirm(
      {
        title: "Sign out of GEARS?",
        text: "This clears the cached token and browser session. Saved credentials and history stay.",
        confirmLabel: "Sign out",
      },
      async () => {
        await api("/api/sign-out", { method: "POST", body: {} });
        toast("Signed out of GEARS.");
        refreshAll();
      },
    );

  const quit = () =>
    askConfirm(
      {
        title: "Quit gearless?",
        text: "Automation will not run until you open gearless again.",
        confirmLabel: "Quit",
      },
      async () => {
        try {
          await api("/api/quit", { method: "POST", body: { force: false } });
          await quitDesktop();
          setStopped(true);
        } catch (err) {
          const message = err instanceof Error ? err.message : String(err);
          askConfirm(
            {
              title: "A job is still running",
              text: `${message}\n\nForce quit anyway? The running job will be aborted.`,
              confirmLabel: "Force quit",
            },
            async () => {
              await api("/api/quit", { method: "POST", body: { force: true } });
              await quitDesktop();
              setStopped(true);
            },
          );
        }
      },
    );

  const reviewItems = useMemo(
    () => status?.history_stats?.review_items || [],
    [status],
  );

  const emailHistory = useMemo(() => {
    const cutoff = Date.now() - 12 * 60 * 60 * 1000;
    return historyItems
      .filter((item) => item.source === "email")
      .filter((item) => {
        const value = item.finished_at || item.started_at;
        if (!value) return false;
        const time = new Date(value).getTime();
        return !Number.isNaN(time) && time >= cutoff;
      })
      .slice(0, 30);
  }, [historyItems]);

  const watchedAddresses = useMemo(() => {
    const values = new Set<string>();
    const add = (value?: string) => {
      const text = String(value || "").trim();
      if (text.includes("@")) values.add(text);
    };
    addresses.forEach(add);
    add(status?.credentials?.email_full);
    add(config.gears_email);
    return [...values];
  }, [addresses, status?.credentials?.email_full, config.gears_email]);

  const jobStatusText = activeJob
    ? jobState?.status === "otp_required"
      ? "Waiting for the one-time code..."
      : jobState?.status === "running"
        ? "Checking GEARS..."
        : "Starting..."
    : "";

  if (stopped) {
    return (
      <div className="flex min-h-svh items-center justify-center bg-background p-6">
        <Card className="w-full max-w-md">
          <CardContent>
            <Empty>
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <img src="/gearless-icon.png" alt="" className="size-6" />
                </EmptyMedia>
                <EmptyTitle>gearless has stopped</EmptyTitle>
                <EmptyDescription>
                  Automation is no longer running. You can close this window.
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <AppContextMenu
      onRefresh={() => {
        refreshAll();
        toast("Refreshed.");
      }}
    >
      <div className="h-svh w-full">
        <SidebarProvider>
      <AppSidebar
        view={view}
        reviewCount={status?.history_stats?.needs_review || 0}
        status={status}
        email={email}
        onNavigate={navigate}
        onOpenAccount={() => setAccountOpen(true)}
      />

      <SidebarInset className="h-svh min-w-0 overflow-hidden">
        <header
          className="flex h-16 shrink-0 items-center gap-2 border-b border-border/60 px-4 select-none"
          data-tauri-drag-region="deep"
        >
          <SidebarTrigger className="-ml-1" />
          <Separator
            orientation="vertical"
            className="mr-2 data-[orientation=vertical]:h-4"
          />
          <Breadcrumb>
            <BreadcrumbList>
              <BreadcrumbItem className="hidden md:block">
                <span className="select-none">gearless</span>
              </BreadcrumbItem>
              <BreadcrumbSeparator className="hidden md:block" />
              <BreadcrumbItem>
                <BreadcrumbPage>{VIEW_META[view]}</BreadcrumbPage>
              </BreadcrumbItem>
            </BreadcrumbList>
          </Breadcrumb>
          <div className="ml-auto flex items-center gap-2">
            <WindowControls />
          </div>
        </header>

        <ScrollArea className="min-h-0 flex-1">
          <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 p-4 md:p-6">
              {error ? (
                <Alert variant="destructive">
                  <AlertCircleIcon />
                  <AlertTitle>Something went wrong</AlertTitle>
                  <AlertDescription>{error}</AlertDescription>
                  <AlertAction>
                    <CloseButton
                      onClick={() => setError("")}
                      aria-label="Dismiss error"
                    />
                  </AlertAction>
                </Alert>
              ) : null}

              {jobStatusText && view !== "search" ? (
                <Alert>
                  <Spinner />
                  <AlertTitle>
                    {activeJob?.kind === "login"
                      ? "Signing in to GEARS"
                      : "Checking GEARS"}
                  </AlertTitle>
                  <AlertDescription>{jobStatusText}</AlertDescription>
                </Alert>
              ) : null}

              {view === "dashboard" ? (
                <DashboardView
                  status={status}
                  email={email}
                  jobLogs={jobLogs}
                  reviewItems={reviewItems}
                  userName={displayName(status?.credentials?.email_full)}
                  pendingReplies={replies.length}
                  onOpenCase={openCase}
                  onOpenReview={() => {
                    setAutomationTab("review");
                    navigate("automation");
                  }}
                  onOpenMail={() => {
                    setAutomationTab("sender");
                    navigate("automation");
                  }}
                  onOpenAutomation={() => {
                    setAutomationTab("controls");
                    navigate("automation");
                  }}
                />
              ) : null}

              {view === "automation" ? (
                <AutomationView
                  status={status}
                  email={email}
                  jobLogs={jobLogs}
                  reviewItems={reviewItems}
                  replies={replies}
                  emailHistory={emailHistory}
                  tab={automationTab}
                  onTabChange={setAutomationTab}
                  reviewFilter={reviewFilter}
                  onReviewFilterChange={setReviewFilter}
                  onOpenCase={openCase}
                  onComplete={completeCase}
                  onDismiss={dismissCase}
                  onNavigate={navigate}
                  onToggleMonitor={toggleMonitor}
                  onScanNow={() => setProcessEmailsOpen(true)}
                  onSyncOutlook={syncOutlook}
                  onStartLogin={startLogin}
                  onSendReply={sendReply}
                  onDismissReply={dismissReply}
                  onRenderReplyTemplate={renderReplyTemplate}
                  onEditReplyBody={editReplyBody}
                  onSaveReplyBody={saveReplyBody}
                  config={config}
                  onConfigChange={setConfig}
                />
              ) : null}

              {view === "search" ? (
                <SearchView
                  identifier={identifier}
                  onIdentifierChange={setIdentifier}
                  busy={searchLoading || Boolean(activeJob)}
                  result={result}
                  onSearch={startSearch}
                  onOpenInGears={openInGears}
                  onCopyResult={copyResult}
                  onSendEmail={openCompose}
                  onCloseSearch={() => setResult(null)}
                />
              ) : null}

              {view === "history" ? (
                <HistoryView
                  items={historyItems}
                  checkedEmails={checkedEmails}
                  sentEmails={sentEmails}
                  tab={historyTab}
                  onTabChange={setHistoryTab}
                  filter={historyFilter}
                  source={historySource}
                  query={historyQuery}
                  emailQuery={emailQuery}
                  onFilterChange={setHistoryFilter}
                  onSourceChange={setHistorySource}
                  onQueryChange={setHistoryQuery}
                  onEmailQueryChange={setEmailQuery}
                  onOpenCase={openCase}
                  onDelete={deleteHistory}
                  onDeleteMany={deleteMany}
                  onDeleteEmails={deleteEmails}
                  onNavigate={navigate}
                  onRecheckEmail={recheckEmail}
                  onReplyEmail={openReplyEmail}
                />
              ) : null}

              {view === "settings" ? (
                <SettingsView
                  status={status}
                  email={email}
                  config={config}
                  onConfigChange={setConfig}
                  addresses={watchedAddresses}
                  addressesLoading={addressesLoading}
                  onLoadAddresses={() => loadAddresses(false)}
                  folderOptions={folderOptions}
                  foldersLoading={foldersLoading}
                  foldersError={foldersError}
                  onLoadFolders={loadFolders}
                  onSetLoginMode={setLoginMode}
                  onOpenAccount={() => setAccountOpen(true)}
                  onOpenProcessEmails={() => setProcessEmailsOpen(true)}
                  updater={updater}
                  onCheckForUpdates={() => {
                    void checkForUpdates();
                  }}
                  onInstallUpdate={() => {
                    void installNow();
                  }}
                />
              ) : null}
          </div>
        </ScrollArea>
      </SidebarInset>

      <CaseSheet
        open={caseOpen}
        onOpenChange={setCaseOpen}
        item={caseItem}
        review={caseReview}
        loading={caseLoading}
        error={caseError}
        onComplete={completeCase}
        onDismiss={dismissCase}
        onOpenInGears={openInGears}
        onCopy={copyCase}
        onSendEmail={openCompose}
      />

      <AccountDialog
        open={accountOpen}
        onOpenChange={setAccountOpen}
        status={status}
        credEmail={credEmail}
        onCredEmailChange={setCredEmail}
        credPassword={credPassword}
        onCredPasswordChange={setCredPassword}
        onSignIn={signIn}
        onSignInSaved={signInSaved}
        onSignOut={signOut}
      />

      <OtpDialog
        open={otpOpen}
        onOpenChange={setOtpOpen}
        email={status?.credentials?.email_full || "your GEARS email"}
        code={otpCode}
        onCodeChange={setOtpCode}
        onSubmit={submitOtp}
        busy={otpBusy}
      />

      <ProcessEmailsModal
        open={processEmailsOpen}
        onOpenChange={setProcessEmailsOpen}
        onPreviewEmails={previewEmails}
        onProcessEmails={processSelectedEmails}
      />

      <EmailComposeDialog
        open={Boolean(compose)}
        onOpenChange={(open) => {
          if (!open) {
            setCompose(null);
            setComposeResult(null);
          }
        }}
        value={compose}
        onChange={setCompose}
        onSend={sendCompose}
        busy={composeBusy}
        templates={
          config.reply_templates?.length
            ? config.reply_templates
            : [
                {
                  id: "default",
                  name: "Default template",
                  modules: [],
                },
              ]
        }
        onSelectTemplate={selectComposeTemplate}
        onRecipientBlur={refreshComposeRecipient}
      />

      <ConfirmDialog
        state={confirm}
        onCancel={() => setConfirm(null)}
        onConfirm={runConfirm}
      />

          <Toaster position="bottom-right" closeButton />
        </SidebarProvider>
      </div>
    </AppContextMenu>
  );
}
