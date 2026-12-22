import type {
  CheckedEmail,
  EmailHistoryItem,
  EmailMatch,
  SentEmail,
} from "./types";

const NRIC_FIN_VALUE_RE = /^[STFGM]\d{7}[A-Z]$/i;
const NRIC_FIN_TOKEN_RE =
  /\b([STFGM](?:\d{7}[A-Z]|X{3,7}[A-Z0-9]{1,5}))\b/gi;
const RESULT_HEADING_RE =
  /Results for\s+[^\n:]{0,60}?\s+number\s+([A-Za-z0-9/-]+)\s*:/gi;
const IDENTIFIER_LINE_RE =
  /(?:^|\n)\s*(?:Vehicle number|Identifier|VRN|NRIC(?:\s*\/\s*FIN)?|FIN|UEN|Workpass(?:\s+pass)?)\s*:\s*([A-Za-z0-9/-]+)/gi;

function redactIdentifierValue(value: string) {
  const raw = String(value || "").trim();
  if (!raw) return "";
  const compact = raw.replace(/[\s-]+/g, "").toUpperCase();
  if (NRIC_FIN_VALUE_RE.test(compact)) {
    return `${compact[0]}${"X".repeat(compact.length - 5)}${compact.slice(-4)}`;
  }
  return compact;
}

function collectValues(rawValues: string[]) {
  const values: string[] = [];
  const seen = new Set<string>();
  for (const rawValue of rawValues) {
    const value = redactIdentifierValue(rawValue);
    if (!value || value === "-") continue;
    const key = value.toUpperCase();
    if (seen.has(key)) continue;
    seen.add(key);
    values.push(value);
  }
  return values;
}

export function detectedIdentifiers(email?: CheckedEmail | null) {
  const match = (email?.match || {}) as EmailMatch;
  const rawValues: string[] = [];
  for (const identifier of match.identifiers || []) {
    if (identifier.value) rawValues.push(identifier.value);
  }
  for (const person of match.persons || []) {
    if (person.value) rawValues.push(person.value);
  }
  for (const vrn of match.vrns || []) {
    if (vrn) rawValues.push(vrn);
  }
  for (const value of Object.values(match.variables || {})) {
    if (value) rawValues.push(value);
  }
  return collectValues(rawValues);
}

export function sentEmailIdentifiers(email?: SentEmail | null) {
  if (!email) return [];
  const rawValues: string[] = [];
  const texts = [String(email.subject || ""), String(email.body || "")];
  for (const text of texts) {
    if (!text) continue;
    for (const match of text.matchAll(RESULT_HEADING_RE)) {
      rawValues.push(match[1]);
    }
    for (const match of text.matchAll(IDENTIFIER_LINE_RE)) {
      rawValues.push(match[1]);
    }
    for (const match of text.matchAll(NRIC_FIN_TOKEN_RE)) {
      rawValues.push(match[1]);
    }
  }
  return collectValues(rawValues);
}

export function emailHistoryIdentifiers(item: EmailHistoryItem) {
  return item.kind === "sent"
    ? sentEmailIdentifiers(item)
    : detectedIdentifiers(item);
}

export function emailHistoryDateValue(item: EmailHistoryItem) {
  return item.kind === "sent"
    ? item.sent_at
    : item.checked_at || item.updated_at;
}

export function emailHistoryTime(item: EmailHistoryItem) {
  const value = emailHistoryDateValue(item);
  if (!value) return 0;
  const time = new Date(value).getTime();
  return Number.isNaN(time) ? 0 : time;
}

export function emailHistorySearchText(item: EmailHistoryItem) {
  if (item.kind === "sent") {
    return [
      "outgoing",
      item.subject,
      item.to_address,
      item.body,
      ...sentEmailIdentifiers(item),
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
  }
  const variables = Object.values((item.match || {}).variables || {});
  return [
    "incoming",
    item.subject,
    item.sender,
    ...detectedIdentifiers(item),
    ...variables,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
}
