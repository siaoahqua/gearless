export type View =
  | "dashboard"
  | "automation"
  | "search"
  | "history"
  | "settings";

export type Reason = {
  kind?: string;
  text?: string;
};

export type Vehicle = {
  vrn?: string;
  insurer?: string;
  currentNcd?: string;
  renewalNcd?: string;
  protection?: string;
  attention?: boolean;
};

export type ContextField = {
  label?: string;
  value?: string;
};

export type ReviewItem = {
  id: number;
  nric?: string;
  identifier_type?: string;
  source?: string;
  time?: string;
  email_subject?: string;
  reasons?: Reason[];
  vehicles?: Vehicle[];
  context?: ContextField[];
  severity?: string;
  reason?: string;
};

export type HistoryStats = {
  today_total?: number;
  today_success?: number;
  needs_review?: number;
  email_total?: number;
  manual_total?: number;
  review_items?: ReviewItem[];
  automation_hourly?: { hour: string; count: number }[];
};

export type Status = {
  token?: {
    valid?: boolean;
    exists?: boolean;
    expires_display?: string;
  };
  credentials?: {
    configured?: boolean;
    email?: string;
    email_full?: string;
  };
  paths?: {
    data_dir?: string;
  };
  history_stats?: HistoryStats;
  login_mode?: string;
};

export type LogEntry = {
  time?: string;
  message?: string;
};

export type EmailTemplate = {
  name?: string;
  subject_filter: string;
  label_mappings?: { label: string; key: string }[];
};

export type EmailIdentifier = {
  key?: string;
  label?: string;
  value?: string;
};

export type ReplyTemplate = {
  id: string;
  name: string;
  modules: string[];
};

export type ReplyModule = {
  key: string;
  label: string;
};

export type EmailConfig = {
  poll_seconds?: number;
  cooldown_seconds?: number;
  cooldown_minutes?: number;
  auto_start?: boolean;
  auto_login?: boolean;
  subject_filter?: string;
  variable_labels?: Record<string, string>;
  label_mappings?: { label: string; key: string }[];
  templates?: EmailTemplate[];
  reply_templates?: ReplyTemplate[];
  default_reply_template?: string;
  reply_modules?: ReplyModule[];
  gears_email?: string;
  last_check?: string;
  move_okta_email_to_trash?: boolean;
  reply_email_folder_id?: string;
  reply_email_folder_store_id?: string;
  reply_email_folder_name?: string;
};

export type OutlookFolder = {
  entry_id: string;
  store_id?: string;
  name?: string;
  path?: string;
};

export type CheckedEmail = {
  id: number;
  entry_id?: string | null;
  subject?: string;
  sender?: string;
  received?: string;
  received_ts?: number | null;
  status?: string;
  checked_at?: string;
  updated_at?: string;
  sent_at?: string;
  match?: EmailMatch;
};

export type SentEmail = {
  id: number;
  to_address?: string;
  subject?: string;
  body?: string;
  sent_at?: string;
  checked_email_id?: number | null;
  reply_id?: number | null;
  source?: string;
};

export type EmailHistoryItem =
  | ({ kind: "checked"; history_id: string } & CheckedEmail)
  | ({ kind: "sent"; history_id: string } & SentEmail);

export type EmailMatch = {
  id: string;
  entry_id?: string;
  subject?: string;
  from?: string;
  received?: string;
  received_ts?: number;
  folder?: string;
  variables?: Record<string, string>;
  persons?: EmailIdentifier[];
  vrns?: string[];
  identifiers?: { label?: string; value?: string }[];
  to?: string[];
  cc?: string[];
};

export type EmailStatus = {
  status?: string;
  running?: boolean;
  processing?: boolean;
  login_required?: boolean;
  login_job_id?: string;
  last_scan?: string;
  last_match?: {
    identifier?: string;
    vrn?: string;
  };
  pending_retry_count?: number;
  last_error?: string;
  config?: EmailConfig;
  logs?: LogEntry[];
};

export type EmailReply = {
  id: number;
  search_id?: number | null;
  search_ids?: number[];
  entry_id?: string;
  to_address?: string;
  subject?: string;
  body?: string;
  source_subject?: string;
  source_received?: string;
  vrn?: string;
  status?: string;
  template_id?: string;
  template_name?: string;
  created_at?: string;
  sent_at?: string;
  error?: string;
};

export type HistoryItem = {
  id: number;
  nric?: string;
  identifier_type?: string;
  source?: string;
  search_type?: string;
  needs_review?: boolean;
  manual_complete?: boolean;
  dismissed?: boolean;
  status?: string;
  review_reason?: string;
  email_subject?: string;
  started_at?: string;
  finished_at?: string;
  issues?: Reason[];
};

export type SummaryField = {
  label?: string;
  value?: string;
};

export type VehicleGroup = {
  type?: string;
  vehicles?: Vehicle[];
};

export type ClaimDetail = {
  record_type?: "claim" | "accident_report" | string;
  reference?: string;
  claim_type?: string;
  /** Legacy fields kept so previously stored checks still display. */
  type?: string;
  category?: string;
  status?: string;
  date?: string;
  amount?: string;
  insurer?: string;
  party?: string;
  policy?: string;
  vehicle?: string;
  claim_year?: string;
  submission_date?: string;
  liability_code?: string;
  liability_percent?: string;
  circumstances?: string;
  owner_name?: string;
  owner_nric?: string;
  driver_name?: string;
  driver_ic?: string;
  make?: string;
  model?: string;
  vehicle_type?: string;
  late_report?: string;
  any_injured?: string;
  any_other_vehicle_damage?: string;
  matched_reports?: { reference?: string; vehicle?: string }[];
  purchased_by?: string;
};

export type AccidentDetail = {
  period?: string;
  total?: string;
  start?: string;
  end?: string;
};

export type PolicyDetail = {
  reference?: string;
  insurer?: string;
  effective?: string;
  expiration?: string;
  vehicle?: string;
  persons?: string;
  name?: string;
  nric?: string;
  last_process?: string;
  current_ncd?: string;
  renewal_ncd?: string;
  protection?: string;
  policy_type?: string;
  cancellation_date?: string;
  remark?: string;
};

export type Summary = {
  title?: string;
  fields?: SummaryField[];
  vehicle_groups?: VehicleGroup[];
  claims?: ClaimDetail[];
  accidents?: AccidentDetail[];
  policies?: PolicyDetail[];
};

export type ResultData = {
  input?: string;
  identifier?: string;
  nric?: string;
  billableActionID?: string;
  search_type?: string;
  summary?: Summary;
  issues?: Reason[];
};

export type HistoryDetail = HistoryItem & {
  result?: ResultData;
  error?: string;
};

export type Job = {
  id: string;
  kind?: string;
  identifier?: string;
  search_type?: string;
  identifier_type?: string;
  nric?: string;
  status?: string;
  logs?: LogEntry[];
  result?: ResultData;
  error?: string;
};

export type ActiveJob = {
  id: string;
  kind: string;
  identifier?: string;
};

export type ConfirmOptions = {
  title: string;
  text: string;
  confirmLabel?: string;
  danger?: boolean;
};

export type ConfirmState = ConfirmOptions & {
  onConfirm: () => void | Promise<void>;
};
