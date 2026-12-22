import type {
  CheckedEmail,
  EmailReply,
  EmailStatus,
  HistoryDetail,
  HistoryItem,
  Job,
  ResultData,
  ReviewItem,
  SentEmail,
  Status,
  Vehicle,
} from "./types";

const now = Date.now();
const iso = (minutesAgo: number) => new Date(now - minutesAgo * 60000).toISOString();

const vehicles: Vehicle[] = [
  {
    vrn: "SBA1234G",
    insurer: "AIG Asia Pacific",
    currentNcd: "30%",
    renewalNcd: "10%",
    protection: "Comprehensive",
    attention: true,
  },
  {
    vrn: "SGB5678M",
    insurer: "Income Insurance",
    currentNcd: "30%",
    renewalNcd: "30%",
    protection: "Comprehensive",
    attention: false,
  },
  {
    vrn: "SLA9012T",
    insurer: "Great Eastern",
    currentNcd: "20%",
    renewalNcd: "0%",
    protection: "Third party",
    attention: true,
  },
];

const reviewItems: ReviewItem[] = [
  {
    id: 1042,
    nric: "S1234567D",
    identifier_type: "NRIC",
    source: "email",
    time: iso(12),
    email_subject: "NCD renewal — S1234567D",
    reasons: [
      { kind: "ncd", text: "NCD dropped from 30% to 10% on SBA1234G" },
      { kind: "claims", text: "Open claim found on the policy" },
    ],
    vehicles,
    context: [
      { label: "Renewal", value: "12 Dec 2026" },
      { label: "Insurer", value: "AIG Asia Pacific" },
      { label: "Vehicles", value: "3 checked" },
    ],
    severity: "ncd",
  },
  {
    id: 1041,
    nric: "S7654321A",
    identifier_type: "NRIC",
    source: "manual",
    time: iso(48),
    reasons: [{ kind: "missing", text: "No vehicle record returned by GEARS" }],
    vehicles: [],
    context: [{ label: "Checked", value: "Today, 09:12" }],
    severity: "missing",
  },
  {
    id: 1040,
    nric: "G1234567X",
    identifier_type: "FIN",
    source: "email",
    time: iso(120),
    email_subject: "Motor renewal list — December",
    reasons: [
      { kind: "accidents", text: "Accident record found in the last 3 years" },
      { kind: "ncd", text: "NCD changed after the accident" },
    ],
    vehicles: [vehicles[2]],
    context: [
      { label: "Renewal", value: "20 Dec 2026" },
      { label: "Insurer", value: "Great Eastern" },
    ],
    severity: "accidents",
  },
  {
    id: 1039,
    nric: "SBA1234G",
    identifier_type: "VRN",
    source: "manual",
    time: iso(240),
    reasons: [{ kind: "error", text: "GEARS returned an incomplete vehicle record" }],
    vehicles: [vehicles[0]],
    context: [{ label: "Checked", value: "Yesterday, 16:40" }],
    severity: "error",
  },
];

const history: HistoryItem[] = [
  { id: 1042, nric: "S1234567D", identifier_type: "NRIC", source: "email", needs_review: true, status: "success", review_reason: "NCD dropped", email_subject: "NCD renewal — S1234567D", started_at: iso(13), finished_at: iso(12) },
  { id: 1041, nric: "S7654321A", identifier_type: "NRIC", source: "manual", needs_review: true, status: "success", review_reason: "No vehicle record", started_at: iso(49), finished_at: iso(48) },
  { id: 1040, nric: "G1234567X", identifier_type: "FIN", source: "email", needs_review: true, status: "success", review_reason: "Accident record", email_subject: "Motor renewal list — December", started_at: iso(121), finished_at: iso(120) },
  { id: 1039, nric: "SBA1234G", identifier_type: "VRN", source: "manual", needs_review: true, status: "error", review_reason: "Incomplete record", started_at: iso(241), finished_at: iso(240) },
  { id: 1038, nric: "S9876543B", identifier_type: "NRIC", source: "email", needs_review: false, manual_complete: true, status: "success", email_subject: "NCD renewal — S9876543B", started_at: iso(1440), finished_at: iso(1439) },
  { id: 1037, nric: "T0123456C", identifier_type: "FIN", source: "manual", needs_review: false, status: "success", started_at: iso(1500), finished_at: iso(1499) },
  { id: 1036, nric: "SGB5678M", identifier_type: "VRN", source: "email", needs_review: false, dismissed: true, status: "success", email_subject: "Renewal reminder", started_at: iso(2000), finished_at: iso(1999) },
  { id: 1035, nric: "S5432109E", identifier_type: "NRIC", source: "manual", needs_review: false, status: "success", started_at: iso(2880), finished_at: iso(2879) },
];

function summaryFor(identifier: string, itemVehicles = vehicles): ResultData {
  return {
    input: identifier,
    search_type: "person",
    billableActionID: "BA-2026-1042",
    issues: [
      { kind: "claims", text: "1 accident in the past 3 years." },
    ],
    summary: {
      title: identifier,
      fields: [
        { label: "Name", value: "Tan Wei Ming" },
        { label: "NRIC / FIN", value: identifier },
        { label: "Date of birth", value: "14 Mar 1988" },
        { label: "Licence", value: "Class 3" },
        { label: "Vehicles", value: String(itemVehicles.length) },
        { label: "No. of accidents past 3 years", value: "1" },
        { label: "No. of accidents past 5 years", value: "2" },
        { label: "Total claim amount past 3 years", value: "$11,850.00" },
        { label: "Total claim amount past 5 years", value: "$13,050.00" },
      ],
      vehicle_groups: [
        { type: "Motor vehicles", vehicles: itemVehicles },
      ],
      claims: [
        {
          record_type: "claim",
          reference: "D26001827MFCT",
          claim_type: "Own Damage",
          status: "Close",
          date: "24/02/2026",
          amount: "$0.00",
          insurer: "MS First Capital Insurance Ltd",
          party: "First party",
          policy: "D-26104461MFCT",
          vehicle: "SHC7009U",
          claim_year: "2026",
          submission_date: "20/11/2026 02:06",
          liability_code: "-",
          liability_percent: "-",
          circumstances: "SHC6065M > IV",
        },
        {
          record_type: "accident_report",
          reference: "SA2H262P000F",
          claim_type: "-",
          status: "InProgress",
          date: "24/02/2026",
          amount: "-",
          insurer: "MS First Capital Insurance Ltd",
          party: "First party, Third party",
          policy: "D-26104461MFCT",
          vehicle: "SHC7009U",
          owner_name: "CITYCAB PTE LTD",
          driver_name: "SOH HOCK LEONG (SU FULIANG)",
          driver_ic: "S7422247A",
          make: "Toyota",
          late_report: "No",
          any_injured: "No",
          any_other_vehicle_damage: "Yes",
          matched_reports: [
            { reference: "SS49262P0001", vehicle: "SHC6065M" },
          ],
          purchased_by: "MS First Capital Insurance Ltd",
          circumstances:
            "AN UNKNOWN VEHICLE IN FRONT APPLIED ITS BRAKES ABRUPTLY. VEHICLE SHC6065M COLLIDED INTO THE REAR.",
        },
      ],
      accidents: [
        {
          period: "Last 3 years",
          total: "1",
          start: "11/12/2023",
          end: "11/12/2026",
        },
      ],
    },
  };
}

const details = new Map<number, HistoryDetail>();
history.forEach((item, index) => {
  details.set(item.id, {
    ...item,
    result: summaryFor(item.nric || "Unknown", index === 1 ? [] : vehicles),
  });
});

let emailStatus: EmailStatus = {
  status: "running",
  running: true,
  processing: false,
  login_required: false,
  last_scan: "09/12/2026 10:24",
  last_match: { identifier: "S1234567D", vrn: "SBA1234G" },
  pending_retry_count: 0,
  config: {
    poll_seconds: 10,
    cooldown_seconds: 0,
    auto_start: true,
    gears_email: "ops@example.com",
    last_check: "09/12/2026 10:20",
    move_okta_email_to_trash: false,
    reply_email_folder_id: "",
    reply_email_folder_store_id: "",
    reply_email_folder_name: "",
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
      {
        id: "full",
        name: "Full report",
        modules: [
          "current_insurer",
          "claims_last_3_years",
          "claims_last_5_years",
          "accident_reports_last_3_years",
          "accident_reports_last_5_years",
          "policy",
        ],
      },
    ],
    default_reply_template: "default",
  },
  logs: [
    { time: "10:24:02", message: "Scan complete. 1 new matching email." },
    { time: "10:23:58", message: "Found NCD renewal — S1234567D" },
    { time: "10:23:40", message: "NCD check complete for S1234567D" },
    { time: "10:23:12", message: "Checking NCD for S1234567D / SBA1234G" },
    { time: "10:22:50", message: "Sign-in valid. Using saved session." },
  ],
};

let replies: EmailReply[] = [
  {
    id: 201,
    search_id: 1042,
    entry_id: "mail-1",
    to_address: "agent@example.com",
    subject: "RE: NCD CHECK — S1234567D",
    vrn: "SBA1234G",
    status: "pending",
    template_id: "default",
    template_name: "Default template",
    created_at: iso(12),
    source_subject: "NCD CHECK — S1234567D",
    source_received: "10/12/2026 14:20:00",
    body: [
      "Dear Intermediary,",
      "",
      "Results for vehicle number SBA1234G:",
      "",
      "Current Insurer: Income Insurance Limited (09/01/2026-09/01/2027)",
      "Current NCD: 10 %",
      "Renewal NCD: 0 %",
      "NCD Protection: No",
      "No. of accidents past 3 years: 2",
      "Total claim amount past 3 years: $5408.83",
    ].join("\n"),
  },
  {
    id: 200,
    search_id: 1040,
    entry_id: "mail-3",
    to_address: "renewals@example.org",
    subject: "RE: Motor renewal list — December",
    vrn: "G1234567X",
    status: "pending",
    created_at: iso(120),
    source_subject: "Motor renewal list — December",
    source_received: "10/12/2026 11:40:00",
    body: [
      "Dear Intermediary,",
      "",
      "Results for vehicle number G1234567X:",
      "",
      "Current Insurer: Great Eastern (01/02/2026-01/02/2027)",
      "Current NCD: 20 %",
      "Renewal NCD: 0 %",
      "NCD Protection: No",
      "No. of accidents past 3 years: 1",
      "Total claim amount past 3 years: $0.00",
    ].join("\n"),
  },
];

let checkedEmails: CheckedEmail[] = [
  {
    id: 1,
    entry_id: "mail-1",
    subject: "NCD CHECK — S1234567D",
    sender: "agent@example.com",
    received: "10/12/2026 14:20:00",
    status: "checked",
    checked_at: iso(12),
    updated_at: iso(12),
    match: {
      id: "mail-1",
      entry_id: "mail-1",
      subject: "NCD CHECK — S1234567D",
      from: "agent@example.com",
      received: "10/12/2026 14:20:00",
      persons: [{ key: "NRIC", label: "NRIC", value: "S1234567D" }],
      vrns: ["SBA1234G"],
      identifiers: [
        { label: "NRIC", value: "S1234567D" },
        { label: "VRN", value: "SBA1234G" },
      ],
    },
  },
  {
    id: 2,
    entry_id: "mail-3",
    subject: "Motor renewal list — December",
    sender: "renewals@example.org",
    received: "10/12/2026 11:40:00",
    status: "sent",
    checked_at: iso(120),
    updated_at: iso(110),
    sent_at: iso(110),
  },
];

let sentEmails: SentEmail[] = [
  {
    id: 2,
    to_address: "renewals@example.org",
    subject: "RE: Motor renewal list — December",
    body: [
      "Dear Renewals,",
      "",
      "Results for vehicle number G1234567X:",
      "",
      "Current Insurer: Income Insurance Limited",
      "Current NCD: 20 %",
      "Renewal NCD: 0 %",
      "NCD Protection: No",
    ].join("\n"),
    sent_at: iso(105),
    checked_email_id: 2,
    reply_id: null,
    source: "reply",
  },
  {
    id: 1,
    to_address: "underwriting@example.org",
    subject: "NCD check results — S7654321A",
    body: [
      "Dear Underwriting,",
      "",
      "Results for vehicle number SGB5678M:",
      "",
      "Current Insurer: Income Insurance Limited",
      "Current NCD: 30 %",
      "Renewal NCD: 30 %",
      "NCD Protection: Yes",
    ].join("\n"),
    sent_at: iso(170),
    checked_email_id: null,
    reply_id: null,
    source: "compose",
  },
];

let savedCredEmail = "ops@example.com";
let savedCredPassword = "gearless-demo";

let status: Status = {
  token: { valid: true, exists: true, expires_display: "4:20 PM" },
  credentials: { configured: true, email: "ops", email_full: "ops@example.com" },
  paths: { data_dir: "C:\\Users\\demo\\AppData\\Local\\gearless" },
  login_mode: "browser",
  history_stats: {
    today_total: 18,
    today_success: 14,
    needs_review: 4,
    automation_hourly: Array.from({ length: 24 }, (_, index) => ({
      hour: `${String((index + 13) % 24).padStart(2, "0")}:00`,
      count: [0, 1, 0, 2, 1, 3, 0, 1, 2, 1, 0, 0, 1, 2, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0][index] || 0,
    })),
    review_items: reviewItems.map((item) => ({
      ...item,
      reasons: [...(item.reasons || [])],
      vehicles: [...(item.vehicles || [])],
      context: [...(item.context || [])],
    })),
  },
};

const jobs = new Map<string, { job: Job; ticks: number }>();
let jobCounter = 0;

function newJob(kind: string, identifier?: string): Job {
  jobCounter += 1;
  const id = `mock-${jobCounter}`;
  const job: Job = {
    id,
    kind,
    identifier,
    nric: identifier,
    status: "running",
    logs: [
      { time: "10:25:01", message: kind === "login" ? "Logging in to GEARS" : `Checking NCD for ${identifier}` },
      { time: "10:25:02", message: "Fetching vehicle records" },
    ],
    result: kind === "search" ? summaryFor(identifier || "S1234567D") : undefined,
  };
  jobs.set(id, { job, ticks: 0 });
  return job;
}

function tickJob(id: string): Job | null {
  const entry = jobs.get(id);
  if (!entry) return null;
  entry.ticks += 1;
  if (entry.ticks >= 2) {
    entry.job.status = "done";
    entry.job.logs = [
      ...(entry.job.logs || []),
      { time: "10:25:03", message: "Search complete." },
      { time: "10:25:03", message: "NCD check complete." },
    ];
  }
  return entry.job;
}

export async function mockApi<T>(path: string, method: string, body: unknown): Promise<T> {
  await new Promise((resolve) => setTimeout(resolve, 120));
  const payload = (body || {}) as Record<string, unknown>;

  if (path === "/api/status") return structuredClone(status) as T;
  if (path === "/api/email-monitor/status") return structuredClone(emailStatus) as T;
  if (path === "/api/history") return { items: structuredClone(history) } as T;
  if (path === "/api/outlook/addresses") {
    return { addresses: ["ops@example.com", "ncd@example.com", "renewals@example.com"] } as T;
  }
  if (path === "/api/outlook/folders") {
    return {
      folders: [
        { entry_id: "inbox", store_id: "store-1", name: "Inbox", path: "Inbox" },
        {
          entry_id: "inbox-processed",
          store_id: "store-1",
          name: "Processed",
          path: "Inbox / Processed",
        },
        {
          entry_id: "sent-items",
          store_id: "store-1",
          name: "Sent Items",
          path: "Sent Items",
        },
        {
          entry_id: "archive",
          store_id: "store-1",
          name: "Archive",
          path: "Archive",
        },
        {
          entry_id: "ncd-checks",
          store_id: "store-1",
          name: "NCD Checks",
          path: "Archive / NCD Checks",
        },
      ],
    } as T;
  }

  if (path.startsWith("/api/history/")) {
    const [, , , rawId, action] = path.split("/");
    const id = Number(rawId);
    if (action === "complete" || action === "dismiss") {
      const item = history.find((entry) => entry.id === id);
      if (item) {
        item.manual_complete = action === "complete";
        item.dismissed = action === "dismiss";
        item.needs_review = false;
      }
      status.history_stats!.needs_review = Math.max(0, (status.history_stats!.needs_review || 0) - 1);
      status.history_stats!.review_items = (status.history_stats!.review_items || []).filter((entry) => entry.id !== id);
      return { ok: true } as T;
    }
    if (method === "DELETE") {
      const index = history.findIndex((entry) => entry.id === id);
      if (index >= 0) history.splice(index, 1);
      details.delete(id);
      return { ok: true } as T;
    }
    return structuredClone(details.get(id) || history.find((entry) => entry.id === id)) as T;
  }

  if (path === "/api/history" && method === "DELETE") {
    history.splice(0, history.length);
    details.clear();
    status.history_stats = { today_total: 0, today_success: 0, needs_review: 0, review_items: [] };
    return { ok: true } as T;
  }

  if (path === "/api/search") {
    return { job_id: newJob("search", String(payload.identifier || "")).id } as T;
  }
  if (path === "/api/login") {
    return { job_id: newJob("login").id } as T;
  }
  if (path.startsWith("/api/job/")) {
    const id = decodeURIComponent(path.slice("/api/job/".length));
    return structuredClone(tickJob(id)) as T;
  }
  if (path === "/api/otp") return { ok: true } as T;

  if (path === "/api/login-mode") {
    status.login_mode = String(payload.mode || "browser");
    return { ok: true } as T;
  }
  if (path === "/api/credentials" && method === "GET") {
    return {
      configured: true,
      email_full: savedCredEmail,
      password: savedCredPassword,
    } as T;
  }
  if (path === "/api/credentials" && method === "POST") {
    const email = String(payload.email || "");
    savedCredEmail = email;
    savedCredPassword = String(payload.password || "");
    status.credentials = { configured: true, email: email.split("@")[0], email_full: email };
    return { ok: true } as T;
  }
  if (path === "/api/credentials" && method === "DELETE") {
    status.credentials = { configured: false };
    return { ok: true } as T;
  }
  if (path === "/api/sign-out") {
    status.token = { valid: false, exists: true };
    return { ok: true } as T;
  }

  if (path === "/api/email-monitor/config") {
    emailStatus.config = { ...emailStatus.config, ...(payload as EmailStatus["config"]) };
    return structuredClone(emailStatus) as T;
  }
  if (path === "/api/email-monitor/start") {
    emailStatus = { ...emailStatus, status: "running", running: true };
    return structuredClone(emailStatus) as T;
  }
  if (path === "/api/email-monitor/stop") {
    emailStatus = { ...emailStatus, status: "stopped", running: false };
    return structuredClone(emailStatus) as T;
  }
  if (path === "/api/email-monitor/preview") {
    return {
      matches: [
        {
          id: "mail-1",
          entry_id: "mail-1",
          subject: "NCD CHECK — S1234567D",
          received: "10/12/2026 14:20:00",
          received_ts: Date.now() / 1000 - 3600,
          folder: "Inbox",
          variables: { NRIC: "S1234567D", VRN: "SBA1234G" },
          persons: [
            { key: "NRIC", label: "NRIC", value: "S1234567D" },
          ],
          vrns: ["SBA1234G"],
          identifiers: [
            { label: "NRIC", value: "S1234567D" },
            { label: "VRN", value: "SBA1234G" },
          ],
          to: ["ops@example.com"],
          cc: [],
        },
        {
          id: "mail-2",
          entry_id: "mail-2",
          subject: "NCD CHECK — S7654321A",
          received: "10/12/2026 13:05:00",
          received_ts: Date.now() / 1000 - 7200,
          folder: "Inbox",
          variables: { NRIC: "S7654321A" },
          persons: [{ key: "NRIC", label: "NRIC", value: "S7654321A" }],
          vrns: [],
          identifiers: [{ label: "NRIC", value: "S7654321A" }],
          to: ["ops@example.com"],
          cc: [],
        },
        {
          id: "mail-3",
          entry_id: "mail-3",
          subject: "NCD CHECK — G1234567X",
          received: "10/12/2026 11:40:00",
          received_ts: Date.now() / 1000 - 10800,
          folder: "Inbox",
          variables: { FIN: "G1234567X" },
          persons: [{ key: "FIN", label: "FIN", value: "G1234567X" }],
          vrns: [],
          identifiers: [{ label: "FIN", value: "G1234567X" }],
          to: ["ops@example.com"],
          cc: [],
        },
      ],
    } as T;
  }
  if (path === "/api/email-monitor/process-selected") {
    const count = Array.isArray(payload.matches) ? payload.matches.length : 0;
    emailStatus = {
      ...emailStatus,
      status: "running",
      running: true,
      logs: [
        ...(emailStatus.logs || []),
        { time: "10:30:00", message: `Processing ${count} selected email(s).` },
      ],
    };
    return structuredClone(emailStatus) as T;
  }

  if (path === "/api/email-monitor/scan-now" || path === "/api/email-monitor/reprocess") {
    emailStatus = { ...emailStatus, status: "scanning_catchup", running: true };
    return structuredClone(emailStatus) as T;
  }
  if (path === "/api/email-replies") {
    const items = replies.filter((reply) => reply.status === "pending");
    return { items: structuredClone(items), pending: items.length } as T;
  }
  if (path === "/api/checked-emails") {
    return { items: structuredClone(checkedEmails) } as T;
  }
  if (path === "/api/sent-emails") {
    return { items: structuredClone(sentEmails) } as T;
  }
  if (path === "/api/send-email") {
    const to = String(payload.to || "");
    const subject = String(payload.subject || "");
    const body = String(payload.body || "");
    const checkedEmailId = payload.checked_email_id
      ? Number(payload.checked_email_id)
      : null;
    const item: SentEmail = {
      id: Math.max(0, ...sentEmails.map((email) => email.id)) + 1,
      to_address: to,
      subject,
      body,
      sent_at: new Date().toISOString(),
      checked_email_id: checkedEmailId,
      reply_id: null,
      source: "compose",
    };
    sentEmails = [item, ...sentEmails];
    if (checkedEmailId) {
      const checked = checkedEmails.find((email) => email.id === checkedEmailId);
      if (checked) {
        checked.status = "sent";
        checked.updated_at = item.sent_at;
        checked.sent_at = item.sent_at;
      }
    }
    return { ok: true, item: structuredClone(item) } as T;
  }
  if (path === "/api/checked-emails/recheck-all") {
    checkedEmails = checkedEmails.map((item) => ({
      ...item,
      status: "checked",
    }));
    return { ok: true, count: checkedEmails.length } as T;
  }
  if (path.startsWith("/api/checked-emails/") && method === "DELETE") {
    const id = Number(path.split("/")[3]);
    checkedEmails = checkedEmails.filter((entry) => entry.id !== id);
    return { ok: true } as T;
  }
  if (path.startsWith("/api/sent-emails/") && method === "DELETE") {
    const id = Number(path.split("/")[3]);
    sentEmails = sentEmails.filter((entry) => entry.id !== id);
    return { ok: true } as T;
  }
  if (path.startsWith("/api/checked-emails/")) {
    const [, , , rawId, action] = path.split("/");
    const id = Number(rawId);
    const item = checkedEmails.find((entry) => entry.id === id);
    if (!action) {
      return {
        item: structuredClone(item),
        draft: item
          ? {
              to: item.sender || "",
              subject: `RE: ${item.subject || "NCD CHECK"}`,
              body: `Dear Intermediary,\n\nResults for vehicle number SBA1234G:\n\nCurrent Insurer: Income Insurance Limited\nCurrent NCD: 10 %\nRenewal NCD: 0 %\nNCD Protection: No\nNo. of accidents past 3 years: 2\nTotal claim amount past 3 years: $5408.83`,
              template_id: "default",
            }
          : null,
      } as T;
    }
    if (item) {
      if (action === "recheck") item.status = "checked";
      else if (action === "complete") item.status = "completed";
      else if (action === "dismiss") item.status = "dismissed";
      else if (action === "sent") item.status = "sent";
      item.updated_at = new Date().toISOString();
    }
    return { ok: true, item: structuredClone(item) } as T;
  }

  if (path.startsWith("/api/email-replies/")) {
    const [, , , rawId, action] = path.split("/");
    const id = Number(rawId);
    if (action === "send") {
      const reply = replies.find((entry) => entry.id === id);
      if (reply) {
        reply.status = "sent";
        reply.sent_at = new Date().toISOString();
        const checked = checkedEmails.find(
          (email) => email.entry_id === reply.entry_id,
        );
        if (checked) {
          checked.status = "sent";
          checked.updated_at = reply.sent_at;
          checked.sent_at = reply.sent_at;
        }
        sentEmails = [
          {
            id: Math.max(0, ...sentEmails.map((email) => email.id)) + 1,
            to_address: reply.to_address,
            subject: reply.subject,
            body: reply.body,
            sent_at: reply.sent_at,
            checked_email_id: checked?.id ?? null,
            reply_id: reply.id,
            source: "reply",
          },
          ...sentEmails,
        ];
      }
      return { ok: true, item: structuredClone(reply) } as T;
    }
    if (action === "render") {
      const reply = replies.find((entry) => entry.id === id);
      const templateId = String(payload.template_id || "");
      const template = (emailStatus.config?.reply_templates || []).find(
        (item) => item.id === templateId,
      );
      if (reply && template) {
        reply.template_id = template.id;
        reply.template_name = template.name;
        const local = String(reply.to_address || "")
          .split("@")[0]
          .split(/[._-]+/)
          .filter(Boolean)[0];
        const name = local
          ? local.charAt(0).toUpperCase() + local.slice(1)
          : "Intermediary";
        reply.body = [
          `Dear ${name},`,
          "",
          `Results for vehicle number ${reply.vrn || "SBA1234G"}:`,
          "",
          ...template.modules.map((key) => `${key}: -`),
        ].join("\n");
      }
      return { ok: true, item: structuredClone(reply) } as T;
    }
    if (action === "body") {
      const reply = replies.find((entry) => entry.id === id);
      if (reply) reply.body = String(payload.body || "");
      return { ok: true, item: structuredClone(reply) } as T;
    }
    if (method === "DELETE") {
      replies = replies.filter((entry) => entry.id !== id);
      return { ok: true } as T;
    }
  }
  if (path === "/api/email-template/render") {
    const result = (payload.result || {}) as ResultData;
    if (payload.checked_email_id) {
      const email = checkedEmails.find(
        (entry) => entry.id === Number(payload.checked_email_id),
      );
      if (email) {
        result.input = email.match?.vrns?.[0] || "SBA1234G";
      }
    }
    const templateId = String(payload.template_id || "");
    const templates = emailStatus.config?.reply_templates?.length
      ? emailStatus.config.reply_templates
      : [{ id: "default", name: "Default template", modules: [] }];
    const template =
      templates.find((item) => item.id === templateId) || templates[0];
    const recipient = String(payload.recipient || "");
    const local = recipient
      .split("@")[0]
      .split(/[._-]+/)
      .filter(Boolean)[0];
    const name = local
      ? local.charAt(0).toUpperCase() + local.slice(1)
      : "Intermediary";
    const identifier = String(
      result.input || result.identifier || result.nric || "SBA1234G",
    );
    const body = [
      `Dear ${name},`,
      "",
      `Results for vehicle number ${identifier}:`,
      "",
      ...template.modules.map((key) => `${key}: -`),
    ].join("\n");
    return { ok: true, body } as T;
  }
  if (path === "/api/outlook/sync") return { ok: true } as T;
  if (path === "/api/open-in-gears") return { ok: true, message: "Opened GEARS." } as T;
  if (path === "/api/quit") return { ok: true } as T;

  throw new Error(`Mock API has no route for ${method} ${path}`);
}
