#!/usr/bin/env python3
"""Persistent Outlook NCD monitor with hard-coded matching rules.

Rule:
- Subject contains "NCD CHECK" (case-insensitive).
- The saved GEARS email must be in To, and must not be in CC.
- The body must contain at least one labelled identifier:
  NRIC, VRN, UEN, FIN, Workpass / Work Permit / WP.
- If an identity/entity identifier is present, check that first and use VRN
  only to focus that person's owned vehicle.
- If no identity/entity identifier is present, check VRN as a vehicle.

Reliability notes:
- Outlook or network failures never kill the monitor thread.
- Transient GEARS errors (rate limits, 5xx, timeouts, login problems) leave
  the email pending and retry with exponential backoff.
- Billable searches are never retried automatically after an ambiguous
  failure; only the email is retried later.
"""

import html
import json
import re
import threading
import time
from datetime import datetime

import gears_core
import history_store
from gears_token import (
    DATA_DIR,
    OUTLOOK_LOCK,
    _is_valid,
    _load_cache,
    _load_config as _load_gears_config,
    _load_credentials as _load_gears_credentials,
    _mask_email,
    _outlook_epoch,
    _strip_html,
)

CONFIG_FILE = DATA_DIR / "email_monitor.json"
MAX_SCAN_PER_FOLDER = 500
MAX_PROCESSED_IDS = 2000
MAX_RETRY_AGE_SECONDS = 30 * 86400
MAX_RETRY_ATTEMPTS = 500
# Re-scan a window before the watermark so mail that reaches Outlook late
# (but has an older ReceivedTime) is still picked up automatically.
SCAN_LOOKBACK_SECONDS = 2 * 3600
DEEP_SCAN_LOOKBACK_SECONDS = 24 * 3600
DEEP_SCAN_INTERVAL_SECONDS = 30 * 60
BASE_RETRY_DELAY = 60
MAX_RETRY_DELAY = 3600
LOGIN_WAIT_SECONDS = 600
SMTP_PROPERTY = "http://schemas.microsoft.com/mapi/proptag/0x39FE001E"
OUTLOOK_CONNECTION_ERROR = (
    "Connection to Outlook (classic) has failed. Press Ctrl + Shift + Esc "
    "or search Task Manager and end task for Outlook."
)
EMAIL_RE = re.compile(
    r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"
)
IDENTIFIER_KEYS = ("NRIC", "UEN", "FIN", "WORKPASS")
DEFAULT_VARIABLE_LABELS = {
    "NRIC": "NRIC",
    "VRN": "VRN",
    "UEN": "UEN",
    "FIN": "FIN",
    "WORKPASS": "Workpass",
}
LABEL_ALIASES = {
    "NRIC": ("NRIC", "NRIC / FIN", "NRIC/FIN"),
    "VRN": ("VRN", "Vehicle No", "Vehicle Number"),
    "UEN": ("UEN",),
    "FIN": ("FIN",),
    "WORKPASS": ("Workpass", "Work Pass", "Work Permit", "WP"),
}
DEFAULT_LABEL_MAPPINGS = [
    {"label": label, "key": key}
    for key, label in DEFAULT_VARIABLE_LABELS.items()
]
DEFAULT_TEMPLATES = [
    {
        "name": "NCD CHECK",
        "subject_filter": "NCD CHECK",
        "label_mappings": [dict(item) for item in DEFAULT_LABEL_MAPPINGS],
    }
]

# Matches labelled values anywhere in the body, including several labels
# on one line. The value stops at the next label or at the end of the line.
_LABEL_NAMES = (
    r"(?:NRIC\s*/\s*FIN|NRIC|FIN|VRN(?:\s*(?:NO\.?|NUMBER))?|"
    r"VEHICLE\s*(?:NO\.?|NUMBER)|UEN|WORK\s*PASS(?:PORT)?|"
    r"WORK\s*PERMIT|WP)"
)
BODY_LABEL_RE = re.compile(
    rf"(?i)(?<![A-Za-z0-9])({_LABEL_NAMES})\s*(?:NO\.?|NUMBER)?\s*[:\-]\s*"
    rf"(.+?)(?=\s+{_LABEL_NAMES}\s*(?:NO\.?|NUMBER)?\s*[:\-]|$)",
    re.IGNORECASE | re.MULTILINE,
)

PERSON_IDENTIFIER_KEYS = ("NRIC", "FIN", "UEN", "WORKPASS")
_NRIC_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])([STFGM]\d{7}[A-Z])(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_UEN_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])((?:19|20)\d{7}[A-Z]|\d{8}[A-Z]|"
    r"[TSR]\d{2}[A-Z]{2}\d{4}[A-Z])(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_WORKPASS_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])(\d{9})(?![A-Za-z0-9])")
_VRN_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Z]{1,3}\d{1,4}[A-Z])(?![A-Za-z0-9])",
    re.IGNORECASE,
)


def _person_key_for_identifier(info):
    identifier_type = str((info or {}).get("identifier_type") or "")
    if identifier_type == "NRIC":
        return "NRIC"
    if identifier_type == "FIN":
        return "FIN"
    if identifier_type == "UEN":
        return "UEN"
    if identifier_type in ("Workpass", "UEN/Workpass"):
        return "WORKPASS"
    return identifier_type.upper() or "NRIC"


def extract_email_identifiers(subject, body):
    """Find every person identifier and VRN anywhere in the email.

    Labels and body templates are not required: the email is scanned for
    valid NRIC/FIN, UEN, Workpass and VRN patterns in both the subject and
    the body. Person identifiers are always returned before VRNs so they
    are checked first.
    """
    text = f"{subject or ''}\n{body or ''}"
    options = []
    for pattern in (
        _NRIC_TOKEN_RE,
        _UEN_TOKEN_RE,
        _WORKPASS_TOKEN_RE,
        _VRN_TOKEN_RE,
    ):
        for match in pattern.finditer(text):
            options.append(
                (match.start(1), match.end(1), match.group(1).upper())
            )
    options.sort(key=lambda item: (item[0], item[1]))

    persons = []
    vrns = []
    seen_person = set()
    seen_vrn = set()
    seen_spans = set()
    for start, end, token in options:
        span = (start, end)
        if span in seen_spans:
            continue
        seen_spans.add(span)
        try:
            info = gears_core.classify_identifier(token)
        except ValueError:
            continue
        search_type = info.get("search_type")
        normalized = info.get("normalized") or token
        if search_type == "person":
            if normalized in seen_person:
                continue
            seen_person.add(normalized)
            persons.append(
                {
                    "key": _person_key_for_identifier(info),
                    "label": info.get("identifier_type") or "Identifier",
                    "value": normalized,
                }
            )
        elif search_type == "vehicle":
            if normalized in seen_vrn:
                continue
            seen_vrn.add(normalized)
            vrns.append(normalized)
    return persons, vrns


def _identifiers_list(persons, vrns):
    items = [
        {
            "label": str(person.get("label") or person.get("key") or ""),
            "value": str(person.get("value") or ""),
        }
        for person in persons or []
        if person.get("value")
    ]
    items.extend({"label": "VRN", "value": vrn} for vrn in vrns or [])
    return items


def _variables_from(persons, vrns):
    variables = {}
    for person in persons or []:
        key = str(person.get("key") or "").upper()
        value = person.get("value")
        if key and value and key not in variables:
            variables[key] = value
    if vrns:
        variables["VRN"] = vrns[0]
    return variables


REPLY_MODULE_CATALOG = [
    {"key": "current_insurer", "label": "Current Insurer"},
    {"key": "current_ncd", "label": "Current NCD"},
    {"key": "renewal_ncd", "label": "Renewal NCD"},
    {"key": "ncd_protection", "label": "NCD Protection"},
    {
        "key": "accidents_past_3_years",
        "label": "No. of accidents past 3 years",
    },
    {
        "key": "accidents_past_5_years",
        "label": "No. of accidents past 5 years",
    },
    {
        "key": "total_claim_amount_past_3_years",
        "label": "Total claim amount past 3 years",
    },
    {
        "key": "total_claim_amount_past_5_years",
        "label": "Total claim amount past 5 years",
    },
    {"key": "claims_last_3_years", "label": "Claims last 3 years"},
    {"key": "claims_last_5_years", "label": "Claims last 5 years"},
    {
        "key": "accident_reports_last_3_years",
        "label": "Accident Report last 3 years",
    },
    {
        "key": "accident_reports_last_5_years",
        "label": "Accident Report last 5 years",
    },
    {"key": "policy", "label": "Policy / Vehicle details"},
]
LEGACY_MODULE_EXPANSIONS = {
    "claims": ["claims_last_3_years", "claims_last_5_years"],
    "accident_reports": [
        "accident_reports_last_3_years",
        "accident_reports_last_5_years",
    ],
}
REPLY_MODULE_KEYS = [item["key"] for item in REPLY_MODULE_CATALOG]
DEFAULT_REPLY_MODULES = [
    "current_insurer",
    "current_ncd",
    "renewal_ncd",
    "ncd_protection",
    "accidents_past_3_years",
    "total_claim_amount_past_3_years",
]
DEFAULT_REPLY_TEMPLATES = [
    {
        "id": "default",
        "name": "Default template",
        "modules": list(DEFAULT_REPLY_MODULES),
    }
]



def _clean_reply_templates(raw):
    templates = []
    seen = set()
    if isinstance(raw, list):
        for index, item in enumerate(raw):
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip() or f"Template {index + 1}"
            template_id = (
                str(item.get("id") or "").strip() or f"template-{index + 1}"
            )
            if template_id in seen:
                template_id = f"{template_id}-{index + 1}"
            seen.add(template_id)
            modules = []
            for raw_key in item.get("modules") or []:
                raw_key = str(raw_key or "").strip()
                keys = LEGACY_MODULE_EXPANSIONS.get(raw_key, [raw_key])
                for key in keys:
                    if key in REPLY_MODULE_KEYS and key not in modules:
                        modules.append(key)
            templates.append(
                {
                    "id": template_id,
                    "name": name,
                    "modules": modules,
                }
            )
    if not templates:
        templates = [
            {
                "id": item["id"],
                "name": item["name"],
                "modules": list(item["modules"]),
            }
            for item in DEFAULT_REPLY_TEMPLATES
        ]
    return templates


def greeting_first_name(recipient):
    text = str(recipient or "").strip().lower()
    if "@" in text:
        text = text.split("@", 1)[0]
    text = re.sub(r"[^a-z0-9._-]+", "", text)
    for part in re.split(r"[._-]+", text):
        if part:
            return part[:1].upper() + part[1:]
    return "Intermediary"


def reply_module_catalog():
    return [dict(item) for item in REPLY_MODULE_CATALOG]


def find_reply_template(config, template_id=None):
    templates = config.get("reply_templates") or DEFAULT_REPLY_TEMPLATES
    if template_id:
        for template in templates:
            if template.get("id") == template_id:
                return template
    default_id = config.get("default_reply_template")
    if default_id:
        for template in templates:
            if template.get("id") == default_id:
                return template
    return templates[0] if templates else DEFAULT_REPLY_TEMPLATES[0]


def redact_identifier(value):
    """Mask the middle characters: T123174G -> TXXXX174G."""
    text = re.sub(r"[\s-]+", "", str(value or "")).upper()
    if len(text) <= 5:
        return text
    return f"{text[0]}{'X' * (len(text) - 5)}{text[-4:]}"


def _summary_field_map(result):
    summary = (result or {}).get("summary") or {}
    fields = {}
    for field in summary.get("fields") or []:
        if isinstance(field, dict) and field.get("label"):
            fields[str(field["label"])] = str(field.get("value") or "").strip()
    return fields


def _display_value(value):
    text = str(value if value is not None else "").strip()
    return text if text and text != "-" else "-"


def _vehicle_group_value(summary, key):
    values = []
    for group in (summary or {}).get("vehicle_groups") or []:
        for vehicle in group.get("vehicles") or []:
            value = vehicle.get(key)
            if value:
                values.append((str(vehicle.get("vrn") or "-"), str(value)))
    if not values:
        return None
    if len(values) == 1:
        return values[0][1]
    return "; ".join(f"{vrn}: {value}" for vrn, value in values)


def _claim_age_years(claim):
    try:
        parsed = datetime.strptime(
            str((claim or {}).get("date") or "")[:10], "%d/%m/%Y"
        )
    except ValueError:
        return None
    now = datetime.now().replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    def years_ago(years):
        try:
            return now.replace(year=now.year - years)
        except ValueError:
            return now.replace(year=now.year - years, day=28)

    if parsed >= years_ago(3):
        return 3
    if parsed >= years_ago(5):
        return 5
    return None


def _claim_reply_lines(claim):
    return [
        f"  - Claim {claim.get('reference') or '-'}",
        f"    Claim year: {claim.get('claim_year') or '-'}",
        f"    Claim type: {claim.get('claim_type') or '-'}",
        f"    Claim Status: {claim.get('status') or '-'}",
        f"    Incurred amount: {claim.get('amount') or '-'}",
        f"    Date of Accident: {claim.get('date') or '-'}",
        f"    Liability code: {claim.get('liability_code') or '-'}",
        f"    Liability percent: {claim.get('liability_percent') or '-'}",
        f"    Policy: {claim.get('policy') or '-'}",
        f"    Insurer: {claim.get('insurer') or '-'}",
        f"    Last Process Date: {claim.get('submission_date') or '-'}",
        f"    Claim Description: {claim.get('circumstances') or '-'}",
    ]


def _accident_report_reply_lines(report):
    matched = ", ".join(
        f"{item.get('reference')} ({item.get('vehicle')})"
        for item in report.get("matched_reports") or []
    ) or "-"
    driver_ic = report.get("driver_ic") or "-"
    if driver_ic != "-":
        driver_ic = redact_identifier(driver_ic)
    return [
        f"  - Accident Report {report.get('reference') or '-'}",
        f"    Date of Accident: {report.get('date') or '-'}",
        f"    Owner name: {report.get('owner_name') or '-'}",
        f"    Driver name: {report.get('driver_name') or '-'}",
        f"    Driver IC: {driver_ic}",
        f"    Vehicle Manufacturer: {report.get('make') or '-'}",
        f"    Late report: {report.get('late_report') or '-'}",
        f"    Any Injured Persons: {report.get('any_injured') or '-'}",
        (
            "    Any 3rd Party Involved: "
            f"{report.get('any_other_vehicle_damage') or '-'}"
        ),
        f"    Insurer: {report.get('insurer') or '-'}",
        f"    Matched Reports: {matched}",
        f"    Purchased by: {report.get('purchased_by') or '-'}",
    ]


def _policy_module_lines(section):
    result = section.get("result") or {}
    summary = result.get("summary") or {}
    fields = _summary_field_map(result)
    claims = [c for c in summary.get("claims") or [] if isinstance(c, dict)]
    first_claim = claims[0] if claims else {}
    lines = ["Policy / Vehicle details:"]
    if section.get("kind") == "vehicle":
        vrn = section.get("vrn") or fields.get("VRN") or "-"
        lines.append(f"  VRN: {vrn}")
        for label in (
            "Vehicle type",
            "Manufacturer",
            "Model",
            "Last Update",
            "Current Insurer",
        ):
            if label in fields:
                lines.append(f"  {label}: {_display_value(fields.get(label))}")
        policy = first_claim.get("policy") or fields.get("Policy")
        if policy and policy != "-":
            lines.append(f"  Policy: {policy}")
        insurer = first_claim.get("insurer")
        if insurer and insurer != "-":
            lines.append(f"  Insurer: {insurer}")
        owner = first_claim.get("owner_name")
        if owner and owner != "-":
            lines.append(f"  Owner name: {owner}")
    else:
        lines.append(
            f"  Name: {_display_value(fields.get('Name'))}"
        )
        raw_identifier = fields.get("Identifier") or section.get(
            "identifier"
        )
        redacted_identifier = (
            redact_identifier(raw_identifier)
            if raw_identifier and raw_identifier != "-"
            else raw_identifier
        )
        lines.append(
            f"  Identifier: {_display_value(redacted_identifier)}"
        )
        lines.append(f"  Type: {_display_value(fields.get('Type') or section.get('identifier_type'))}")
        for group in summary.get("vehicle_groups") or []:
            for vehicle in group.get("vehicles") or []:
                lines.append(
                    "  Vehicle: "
                    + " | ".join(
                        part
                        for part in (
                            vehicle.get("vrn"),
                            vehicle.get("insurer"),
                            f"Current NCD {vehicle.get('currentNcd')}"
                            if vehicle.get("currentNcd")
                            else None,
                            f"Renewal NCD {vehicle.get('renewalNcd')}"
                            if vehicle.get("renewalNcd")
                            else None,
                        )
                        if part
                    )
                )
    return lines


def _module_lines(section, module):
    result = section.get("result") or {}
    summary = result.get("summary") or {}
    fields = _summary_field_map(result)
    if module in ("current_insurer", "current_ncd", "renewal_ncd", "ncd_protection"):
        labels = {
            "current_insurer": ("Current Insurer", "insurer"),
            "current_ncd": ("Current NCD", "currentNcd"),
            "renewal_ncd": ("Renewal NCD", "renewalNcd"),
            "ncd_protection": ("NCD Protection", "protection"),
        }
        label, group_key = labels[module]
        value = fields.get(label)
        if value in (None, "", "-"):
            value = _vehicle_group_value(summary, group_key)
        return [f"{label}: {_display_value(value)}"]
    if module in ("accidents_past_3_years", "accidents_past_5_years"):
        if module == "accidents_past_3_years":
            label = "No. of accidents past 3 years"
        else:
            label = "No. of accidents past 5 years"
        return [f"{label}: {_display_value(fields.get(label))}"]
    if module in (
        "total_claim_amount_past_3_years",
        "total_claim_amount_past_5_years",
    ):
        if module == "total_claim_amount_past_3_years":
            label = "Total claim amount past 3 years"
            options = [label, "Claim amount past 3 years"]
        else:
            label = "Total claim amount past 5 years"
            options = [label, "Claim amount past 5 years"]
        value = next(
            (fields.get(name) for name in options if fields.get(name)),
            None,
        )
        return [f"{label}: {_display_value(value)}"]
    if module in ("claims_last_3_years", "claims_last_5_years"):
        years = 3 if module == "claims_last_3_years" else 5
        title = (
            "Claims last 3 years"
            if years == 3
            else "Claims last 5 years"
        )
        claims = [
            claim
            for claim in summary.get("claims") or []
            if isinstance(claim, dict)
            and claim.get("record_type") != "accident_report"
            and _claim_age_years(claim) == years
        ]
        if not claims:
            return [f"{title}: -"]
        lines = [f"{title}:"]
        for index, claim in enumerate(claims):
            if index:
                lines.append("")
            lines.extend(_claim_reply_lines(claim))
        return lines
    if module in (
        "accident_reports_last_3_years",
        "accident_reports_last_5_years",
    ):
        years = (
            3
            if module == "accident_reports_last_3_years"
            else 5
        )
        title = (
            "Accident Report last 3 years"
            if years == 3
            else "Accident Report last 5 years"
        )
        reports = [
            claim
            for claim in summary.get("claims") or []
            if isinstance(claim, dict)
            and claim.get("record_type") == "accident_report"
            and _claim_age_years(claim) == years
        ]
        if not reports:
            return [f"{title}: -"]
        lines = [f"{title}:"]
        for index, report in enumerate(reports):
            if index:
                lines.append("")
            lines.extend(_accident_report_reply_lines(report))
        return lines
    if module == "policy":
        return _policy_module_lines(section)
    return []


def _section_heading(section):
    if section.get("kind") == "vehicle":
        return f"Results for vehicle number {section.get('vrn') or '-'}:"
    identifier_type = str(section.get("identifier_type") or "NRIC")
    if identifier_type in ("UEN/Workpass",):
        label = identifier_type
    elif identifier_type:
        label = identifier_type
    else:
        label = "NRIC"
    masked = redact_identifier(section.get("identifier"))
    return f"Results for {label} number {masked}:"


def _section_label(section):
    if section.get("kind") == "vehicle":
        return str(section.get("vrn") or "-")
    return redact_identifier(section.get("identifier"))


_ID_VALUE_RE = re.compile(
    r"(?<![A-Za-z0-9])([STFGM]\d{7}[A-Z])(?![A-Za-z0-9])",
    re.IGNORECASE,
)


def _redact_identifier_values(text):
    return _ID_VALUE_RE.sub(
        lambda match: redact_identifier(match.group(1)), str(text or "")
    )


def render_reply_for_sections(sections, template, recipient=None):
    template = template or DEFAULT_REPLY_TEMPLATES[0]
    module_order = {
        key: index for index, key in enumerate(REPLY_MODULE_KEYS)
    }
    modules = [
        key
        for key in template.get("modules") or []
        if key in REPLY_MODULE_KEYS
    ]
    if not modules:
        modules = list(DEFAULT_REPLY_MODULES)
    modules = sorted(modules, key=lambda key: module_order.get(key, 999))
    bulky_modules = {
        "claims_last_3_years",
        "claims_last_5_years",
        "accident_reports_last_3_years",
        "accident_reports_last_5_years",
        "policy",
    }
    lines = [f"Dear {greeting_first_name(recipient)},", ""]
    rendered = 0
    for section in sections or []:
        if not isinstance(section, dict) or section.get("result") is None:
            continue
        if rendered:
            lines.append("")
        lines.append(_section_heading(section))
        lines.append("")
        previous_module = None
        for module in modules:
            module_lines = _module_lines(section, module)
            if not module_lines:
                continue
            if previous_module is not None and (
                module in bulky_modules or previous_module in bulky_modules
            ):
                lines.append("")
            lines.extend(module_lines)
            previous_module = module
        rendered += 1
    if not rendered:
        return None
    lines = [_redact_identifier_values(line) for line in lines]
    return "\n".join(lines)


def reply_sections_from_search_ids(search_ids):
    ids = []
    for value in search_ids or []:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number not in ids:
            ids.append(number)
    order = []
    by_key = {}
    for search_id in sorted(ids):
        item = history_store.get_search(search_id)
        if not item:
            continue
        if item.get("status") != "success" or not item.get("result"):
            continue
        result = item.get("result") or {}
        identifier = str(
            item.get("nric") or result.get("input") or ""
        ).strip()
        identifier_type = (
            result.get("identifier_type")
            or item.get("identifier_type")
            or ""
        )
        search_type = (
            result.get("search_type") or item.get("search_type") or "person"
        )
        focus_vrn = result.get("focus_vrn")
        if focus_vrn or search_type == "vehicle":
            vrn = str(focus_vrn or identifier).upper()
            section = {
                "kind": "vehicle",
                "vrn": vrn,
                "identifier": identifier,
                "identifier_type": identifier_type,
                "result": result,
            }
            key = ("vehicle", vrn)
        else:
            section = {
                "kind": "person",
                "vrn": None,
                "identifier": identifier,
                "identifier_type": identifier_type,
                "result": result,
            }
            key = ("person", identifier_type, identifier.upper())
        if key not in by_key:
            order.append(key)
        by_key[key] = section
    return [by_key[key] for key in order]


def render_reply_for_search_ids(search_ids, template, recipient=None):
    sections = reply_sections_from_search_ids(search_ids)
    if not sections:
        return None, ""
    body = render_reply_for_sections(sections, template, recipient=recipient)
    labels = []
    for section in sections:
        label = _section_label(section)
        if label and label not in labels:
            labels.append(label)
    return body, ", ".join(labels)


DEFAULT_CONFIG = {
    "auto_start": False,
    "auto_login": False,
    "poll_seconds": 10,
    "cooldown_seconds": 0,
    "catch_up_policy": "all",
    "subject_filter": "NCD CHECK",
    "variable_labels": dict(DEFAULT_VARIABLE_LABELS),
    "label_mappings": [dict(item) for item in DEFAULT_LABEL_MAPPINGS],
    "templates": [
        {
            "name": item["name"],
            "subject_filter": item["subject_filter"],
            "label_mappings": [dict(m) for m in item["label_mappings"]],
        }
        for item in DEFAULT_TEMPLATES
    ],
    "reply_templates": [
        {
            "id": item["id"],
            "name": item["name"],
            "modules": list(item["modules"]),
        }
        for item in DEFAULT_REPLY_TEMPLATES
    ],
    "default_reply_template": "default",
    "last_received_ts": None,
    "processed_ids": [],
    "pending_retries": {},
    "identifier_cooldowns": {},
    "gears_email": None,
    "move_okta_email_to_trash": False,
    "reply_email_folder_id": "",
    "reply_email_folder_store_id": "",
    "reply_email_folder_name": "",
}


def _now():
    return time.time()


def _format_time(ts):
    if not ts:
        return "-"
    try:
        return datetime.fromtimestamp(float(ts)).strftime("%d/%m/%Y %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return "-"


def _load_monitor_config():
    config = dict(DEFAULT_CONFIG)
    data = {}
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            loaded = json.load(fh)
        if isinstance(loaded, dict):
            data = loaded
            config.update(data)
    except (OSError, ValueError):
        pass
    if not isinstance(config.get("processed_ids"), list):
        config["processed_ids"] = []
    if not isinstance(config.get("pending_retries"), dict):
        config["pending_retries"] = {}
    if not isinstance(config.get("identifier_cooldowns"), dict):
        config["identifier_cooldowns"] = {}
    config["auto_login"] = bool(config.get("auto_login"))
    config["move_okta_email_to_trash"] = bool(
        config.get("move_okta_email_to_trash")
    )
    for folder_key in (
        "reply_email_folder_id",
        "reply_email_folder_store_id",
        "reply_email_folder_name",
    ):
        value = config.get(folder_key)
        config[folder_key] = str(value or "").strip()
    if not config["reply_email_folder_id"]:
        config["reply_email_folder_store_id"] = ""
        config["reply_email_folder_name"] = ""
    config["subject_filter"] = (
        str(config.get("subject_filter") or "NCD CHECK").strip()
        or "NCD CHECK"
    )
    labels = dict(DEFAULT_VARIABLE_LABELS)
    configured = config.get("variable_labels")
    if isinstance(configured, dict):
        for key in labels:
            value = str(configured.get(key) or "").strip()
            if value:
                labels[key] = value
    mappings = config.get("label_mappings")
    cleaned = []
    if isinstance(mappings, list):
        for item in mappings:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "").upper()
            label = str(item.get("label") or "").strip()
            if key in labels and label:
                cleaned.append({"label": label, "key": key})
    if not cleaned:
        cleaned = [
            {"label": labels[key], "key": key} for key in labels
        ]
    config["label_mappings"] = cleaned
    for item in cleaned:
        labels[item["key"]] = item["label"]
    config["variable_labels"] = labels

    raw_templates = data.get("templates") if isinstance(data, dict) else None
    templates = []
    if isinstance(raw_templates, list):
        for index, item in enumerate(raw_templates):
            if not isinstance(item, dict):
                continue
            subject = str(item.get("subject_filter") or "").strip()
            if not subject:
                continue
            name = str(item.get("name") or "").strip() or f"Template {index + 1}"
            template_mappings = []
            candidates = item.get("label_mappings")
            if isinstance(candidates, list):
                for mapping in candidates:
                    if not isinstance(mapping, dict):
                        continue
                    key = str(mapping.get("key") or "").upper()
                    label = str(mapping.get("label") or "").strip()
                    if key in labels and label:
                        template_mappings.append(
                            {"label": label, "key": key}
                        )
            if not template_mappings:
                template_mappings = [dict(mapping) for mapping in cleaned]
            templates.append(
                {
                    "name": name,
                    "subject_filter": subject,
                    "label_mappings": template_mappings,
                }
            )
    if not templates:
        templates = [
            {
                "name": config["subject_filter"],
                "subject_filter": config["subject_filter"],
                "label_mappings": [dict(mapping) for mapping in cleaned],
            }
        ]
    config["templates"] = templates
    config["subject_filter"] = templates[0]["subject_filter"]
    config["label_mappings"] = [
        dict(mapping) for mapping in templates[0]["label_mappings"]
    ]
    for template in templates:
        for mapping in template["label_mappings"]:
            labels[mapping["key"]] = mapping["label"]
    config["variable_labels"] = labels
    reply_templates = _clean_reply_templates(
        data.get("reply_templates") if isinstance(data, dict) else None
    )
    config["reply_templates"] = reply_templates
    default_reply = str(
        (data.get("default_reply_template") if isinstance(data, dict) else "")
        or ""
    ).strip()
    template_ids = {item["id"] for item in reply_templates}
    if default_reply not in template_ids:
        default_reply = reply_templates[0]["id"]
    config["default_reply_template"] = default_reply
    config.pop("notifications", None)
    # The UI no longer asks about catch-up. Always catch up on mail that
    # arrived while gearless was not running.
    config["catch_up_policy"] = "all"
    # Polling and cooldown are fixed; they are no longer settings.
    config["poll_seconds"] = 10
    config["cooldown_seconds"] = 0
    config.pop("cooldown_minutes", None)
    return config


def _save_monitor_config(config):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    clean = dict(config)
    for legacy in (
        "title_pattern",
        "body_mode",
        "body_text",
        "body_extract_pattern",
        "case_sensitive",
    ):
        clean.pop(legacy, None)
    tmp = CONFIG_FILE.with_name(CONFIG_FILE.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(clean, fh, indent=2, ensure_ascii=False)
    tmp.replace(CONFIG_FILE)


def _config_for_ui(config):
    return {
        "auto_start": bool(config.get("auto_start")),
        "auto_login": bool(config.get("auto_login")),
        "subject_filter": config.get("subject_filter") or "NCD CHECK",
        "variable_labels": dict(
            config.get("variable_labels") or DEFAULT_VARIABLE_LABELS
        ),
        "label_mappings": [
            dict(item)
            for item in (
                config.get("label_mappings") or DEFAULT_LABEL_MAPPINGS
            )
        ],
        "templates": [
            {
                "name": item.get("name") or "Template",
                "subject_filter": item.get("subject_filter") or "",
                "label_mappings": [
                    dict(mapping)
                    for mapping in (item.get("label_mappings") or [])
                ],
            }
            for item in (
                config.get("templates") or DEFAULT_TEMPLATES
            )
        ],
        "reply_templates": [
            {
                "id": item.get("id"),
                "name": item.get("name") or "Template",
                "modules": list(item.get("modules") or []),
            }
            for item in (
                config.get("reply_templates") or DEFAULT_REPLY_TEMPLATES
            )
        ],
        "default_reply_template": config.get("default_reply_template")
        or "default",
        "reply_modules": reply_module_catalog(),
        "poll_seconds": 10,
        "cooldown_seconds": 0,
        "catch_up_policy": "all",
        "last_check": _format_time(config.get("last_received_ts")),
        "gears_email": config.get("gears_email") or "",
        "pending_retries": len(config.get("pending_retries") or {}),
        "move_okta_email_to_trash": bool(
            config.get("move_okta_email_to_trash")
        ),
        "reply_email_folder_id": config.get("reply_email_folder_id") or "",
        "reply_email_folder_store_id": config.get(
            "reply_email_folder_store_id"
        )
        or "",
        "reply_email_folder_name": config.get("reply_email_folder_name") or "",
    }


def validate_config(config):
    if config.get("catch_up_policy") not in (
        "ask",
        "all",
        "24h",
        "7d",
        "now",
    ):
        raise ValueError("Invalid catch-up policy.")


def _addresses_from_text(text):
    return {match.lower() for match in EMAIL_RE.findall(str(text or ""))}


def _recipient_addresses(item, recipient_type):
    addresses = set()
    try:
        recipients = item.Recipients
    except Exception:
        recipients = []
    for recipient in recipients:
        try:
            if int(recipient.Type) != int(recipient_type):
                continue
        except Exception:
            continue
        address = None
        try:
            address = recipient.PropertyAccessor.GetProperty(SMTP_PROPERTY)
        except Exception:
            pass
        if not address or "@" not in str(address):
            try:
                address = (
                    recipient.AddressEntry.GetExchangeUser().PrimarySmtpAddress
                )
            except Exception:
                pass
        if not address or "@" not in str(address):
            try:
                address = recipient.Address
            except Exception:
                pass
        if address and "@" in str(address):
            addresses.add(str(address).strip().lower())
    return addresses


def _item_addresses(item):
    to_addresses = _recipient_addresses(item, 1)
    cc_addresses = _recipient_addresses(item, 2)
    try:
        to_addresses |= _addresses_from_text(item.To)
    except Exception:
        pass
    try:
        cc_addresses |= _addresses_from_text(item.CC)
    except Exception:
        pass
    return to_addresses, cc_addresses


def _sender_address(item):
    """Best-effort SMTP address for the person who sent the email."""
    try:
        address = item.SenderEmailAddress
    except Exception:
        address = None
    if address and "@" in str(address):
        return str(address).strip().lower()
    try:
        sender = item.Sender
    except Exception:
        return None
    try:
        address = sender.PropertyAccessor.GetProperty(SMTP_PROPERTY)
    except Exception:
        address = None
    if not address or "@" not in str(address):
        try:
            address = sender.GetExchangeUser().PrimarySmtpAddress
        except Exception:
            address = None
    if address and "@" in str(address):
        return str(address).strip().lower()
    return None


def _normalize_label(raw):
    label = re.sub(r"\s+", "", str(raw or "")).upper()
    if "NRIC" in label:
        return "NRIC"
    if label == "FIN":
        return "FIN"
    if label.startswith("VRN") or label.startswith("VEHICLE"):
        return "VRN"
    if label.startswith("UEN"):
        return "UEN"
    if label.startswith("WORK") or label == "WP":
        return "WORKPASS"
    return label


def _clean_label_value(label, value):
    """Pull the plausible identifier out of a labelled line."""
    compact = re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()
    if not compact:
        return ""
    if label in ("NRIC", "FIN"):
        match = re.search(r"[STFGM]\d{7}[A-Z]", compact)
        return match.group(0) if match else compact
    if label == "VRN":
        match = re.search(r"[A-Z]{1,3}\d{1,4}[A-Z]", compact)
        return match.group(0) if match else compact
    if label == "UEN":
        match = re.search(
            r"(?:19|20)\d{7}[A-Z]|\d{8}[A-Z]|[TSR]\d{2}[A-Z]{2}\d{4}[A-Z]",
            compact,
        )
        return match.group(0) if match else compact
    if label == "WORKPASS":
        match = re.search(r"\d{9}", compact)
        return match.group(0) if match else compact
    return compact


def _label_entries(variable_labels=None, label_mappings=None):
    labels = dict(DEFAULT_VARIABLE_LABELS)
    if isinstance(variable_labels, dict):
        for key in labels:
            value = str(variable_labels.get(key) or "").strip()
            if value:
                labels[key] = value

    entries = []
    seen = set()

    def add(label, key):
        text = str(label or "").strip()
        if not text or key not in labels:
            return
        marker = (text.lower(), key)
        if marker in seen:
            return
        seen.add(marker)
        entries.append((text, key))

    if isinstance(label_mappings, list) and label_mappings:
        for item in label_mappings:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "").upper()
            label = str(item.get("label") or "").strip()
            add(label, key)
            for alias in LABEL_ALIASES.get(key, ()):
                add(alias, key)
    else:
        for key, label in labels.items():
            add(label, key)
            for alias in LABEL_ALIASES.get(key, ()):
                add(alias, key)
    return sorted(entries, key=lambda item: len(item[0]), reverse=True)


def parse_body_variables(body, variable_labels=None, label_mappings=None):
    entries = _label_entries(variable_labels, label_mappings)
    if not entries:
        return {}
    alternation = "|".join(re.escape(label) for label, _ in entries)
    regex = re.compile(
        rf"(?i)(?<![A-Za-z0-9])({alternation})\s*(?:NO\.?|NUMBER)?\s*[:\-]\s*"
        rf"(.+?)(?=\s+(?:{alternation})\s*(?:NO\.?|NUMBER)?\s*[:\-]|$)",
        re.IGNORECASE | re.MULTILINE,
    )
    label_to_key = {
        re.sub(r"\s+", "", label).upper(): key for label, key in entries
    }
    variables = {}
    for match in regex.finditer(str(body or "")):
        raw_label = re.sub(r"\s+", "", match.group(1)).upper()
        key = label_to_key.get(raw_label) or _normalize_label(match.group(1))
        value = _clean_label_value(key, match.group(2))
        if value and key not in variables:
            variables[key] = value
    return variables


def email_matches(
    subject,
    body,
    to_addresses,
    cc_addresses,
    gears_email,
    subject_filter="NCD CHECK",
    variable_labels=None,
    label_mappings=None,
    templates=None,
):
    target = str(gears_email or "").strip().lower()
    if not target:
        return False, {}, "No saved GEARS email."
    if target not in to_addresses:
        return False, {}, f"GEARS email {target} is not in To."
    if target in cc_addresses:
        return False, {}, f"GEARS email {target} is in CC."

    if isinstance(templates, list) and templates:
        attempts = templates
    else:
        attempts = [
            {
                "subject_filter": subject_filter,
                "label_mappings": label_mappings,
            }
        ]

    reasons = []
    for attempt in attempts:
        attempt_subject = str(
            attempt.get("subject_filter") or "NCD CHECK"
        ).strip()
        if attempt_subject.lower() not in str(subject or "").lower():
            reasons.append(f"Subject does not contain {attempt_subject}.")
            continue
        persons, vrns = extract_email_identifiers(subject, body)
        if not persons and not vrns:
            reasons.append(
                "No NRIC/VRN/UEN/FIN/Workpass identifier found in the email."
            )
            continue
        return True, _variables_from(persons, vrns), None
    return (
        False,
        {},
        reasons[0] if reasons else "No template matched this email.",
    )


def list_outlook_addresses():
    """Return SMTP addresses available in the classic Outlook profile."""
    import pythoncom
    import win32com.client

    found = []
    seen = set()

    def add(value):
        text = str(value or "").strip()
        if "@" in text and text.lower() not in seen:
            seen.add(text.lower())
            found.append(text)

    pythoncom.CoInitialize()
    OUTLOOK_LOCK.acquire()
    try:
        outlook = win32com.client.Dispatch("Outlook.Application")
        namespace = outlook.GetNamespace("MAPI")
        try:
            add(namespace.CurrentUser.Address)
        except Exception:
            pass
        try:
            add(
                namespace.CurrentUser.AddressEntry.GetExchangeUser()
                .PrimarySmtpAddress
            )
        except Exception:
            pass
        try:
            accounts = namespace.Accounts
            for index in range(1, int(accounts.Count) + 1):
                try:
                    add(accounts.Item(index).SmtpAddress)
                except Exception:
                    continue
        except Exception:
            pass
        return found
    finally:
        try:
            OUTLOOK_LOCK.release()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _folder_entry(folder, path, name, store_id=""):
    try:
        entry_id = str(folder.EntryID or "")
    except Exception:
        entry_id = ""
    if not entry_id:
        return None
    if not store_id:
        try:
            store_id = str(folder.StoreID or "")
        except Exception:
            store_id = ""
    return {
        "entry_id": entry_id,
        "store_id": store_id,
        "name": name,
        "path": path,
    }


# Internal Outlook folders that cannot be useful destinations for checked mail.
_OUTLOOK_SYSTEM_FOLDERS = {
    "conversation action settings",
    "conversation history",
    "eventcheckpoints",
    "externalcontacts",
    "files",
    "personmetadata",
    "quick step settings",
    "recoverable items",
    "rss feeds",
    "social activity notifications",
    "sync issues",
    "sync issues1",
    "yammer root",
}


def list_outlook_folders(max_depth=2, max_folders=250):
    """Return mail folders in the primary Outlook mailbox for the selector.

    Only the default mailbox and two folder levels are walked. Walking every
    shared/archive store recursively was very slow with Exchange profiles and
    blocked the sidecar and desktop window while Outlook answered COM calls.
    """
    import pythoncom
    import win32com.client

    folders = []
    seen_entry_ids = set()
    pythoncom.CoInitialize()
    OUTLOOK_LOCK.acquire()
    try:
        try:
            outlook = win32com.client.Dispatch("Outlook.Application")
            namespace = outlook.GetNamespace("MAPI")
            inbox = namespace.GetDefaultFolder(6)
        except Exception as exc:
            raise RuntimeError(OUTLOOK_CONNECTION_ERROR) from exc

        try:
            root = inbox.Parent
            root_folders = root.Folders
            root_folders.Count
        except Exception:
            try:
                root = inbox.Store.GetRootFolder()
                root_folders = root.Folders
                root_folders.Count
            except Exception as exc:
                raise RuntimeError(OUTLOOK_CONNECTION_ERROR) from exc

        try:
            store_id = str(root.StoreID or inbox.StoreID or "")
        except Exception:
            store_id = ""

        def walk(folder, prefix, depth):
            if len(folders) >= max_folders or depth > max_depth:
                return
            try:
                name = str(folder.Name or "").strip()
            except Exception:
                name = ""
            if not name:
                return
            try:
                is_mail = int(folder.DefaultItemType) == 0
            except Exception:
                is_mail = True
            if not is_mail:
                return
            if name.casefold() in _OUTLOOK_SYSTEM_FOLDERS:
                return
            path = f"{prefix} / {name}" if prefix else name
            entry = _folder_entry(folder, path, name, store_id)
            if entry and entry["entry_id"] not in seen_entry_ids:
                seen_entry_ids.add(entry["entry_id"])
                folders.append(entry)
            if depth >= max_depth:
                return
            try:
                count = int(folder.Folders.Count)
            except Exception:
                return
            for index in range(1, count + 1):
                if len(folders) >= max_folders:
                    return
                try:
                    child = folder.Folders.Item(index)
                except Exception:
                    continue
                walk(child, path, depth + 1)

        top_level_count = int(root_folders.Count)
        for index in range(1, top_level_count + 1):
            if len(folders) >= max_folders:
                break
            try:
                folder = root_folders.Item(index)
            except Exception:
                continue
            walk(folder, "", 1)

        folders.sort(key=lambda item: item["path"].casefold())
        return folders
    finally:
        try:
            OUTLOOK_LOCK.release()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _resolve_outlook_folder(namespace, folder_id, store_id=None):
    folder_id = str(folder_id or "").strip()
    if not folder_id:
        return None
    try:
        if store_id:
            return namespace.GetFolderFromID(folder_id, str(store_id).strip())
        return namespace.GetFolderFromID(folder_id)
    except Exception:
        return None


def move_email_to_folder(entry_id, config=None):
    """Move the original checked email to the configured Outlook folder.

    Returns the (possibly changed) EntryID when the email was moved, or None
    when the setting is off / no source email exists.
    """
    entry_id = str(entry_id or "").strip()
    if not entry_id:
        return None
    config = config if config is not None else _load_monitor_config()
    folder_id = str(config.get("reply_email_folder_id") or "").strip()
    if not folder_id:
        return None

    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    OUTLOOK_LOCK.acquire()
    try:
        try:
            outlook = win32com.client.Dispatch("Outlook.Application")
            namespace = outlook.GetNamespace("MAPI")
        except Exception as exc:
            raise RuntimeError(OUTLOOK_CONNECTION_ERROR) from exc
        folder = _resolve_outlook_folder(
            namespace,
            folder_id,
            config.get("reply_email_folder_store_id"),
        )
        if folder is None:
            raise RuntimeError("The selected Outlook folder could not be found.")
        try:
            item = namespace.GetItemFromID(entry_id)
        except Exception as exc:
            raise RuntimeError(
                f"Could not find the email in Outlook: {exc}"
            ) from exc
        try:
            moved = item.Move(folder)
        except Exception as exc:
            raise RuntimeError(f"Could not move the email: {exc}") from exc
        try:
            return str(moved.EntryID or entry_id)
        except Exception:
            return entry_id
    finally:
        try:
            OUTLOOK_LOCK.release()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def move_okta_email_to_trash_enabled():
    try:
        return bool(
            _load_monitor_config().get("move_okta_email_to_trash")
        )
    except Exception:
        return False


def scan_emails(
    since_ts,
    config,
    limit=MAX_SCAN_PER_FOLDER,
    ignore_processed=False,
    until_ts=None,
):
    import pythoncom
    import win32com.client

    gears_email = str(config.get("gears_email") or "").strip().lower()
    if not gears_email:
        raise RuntimeError("No saved GEARS email; save credentials first.")
    subject_filter = str(config.get("subject_filter") or "NCD CHECK").strip()
    variable_labels = config.get("variable_labels") or DEFAULT_VARIABLE_LABELS
    label_mappings = config.get("label_mappings")
    templates = config.get("templates") or []
    if not isinstance(templates, list) or not templates:
        templates = [
            {
                "subject_filter": subject_filter,
                "label_mappings": label_mappings,
            }
        ]

    processed = set() if ignore_processed else set(
        config.get("processed_ids") or []
    )
    matches = []
    pythoncom.CoInitialize()
    OUTLOOK_LOCK.acquire()
    try:
        try:
            outlook = win32com.client.Dispatch("Outlook.Application")
            namespace = outlook.GetNamespace("MAPI")
        except Exception as exc:
            raise RuntimeError(OUTLOOK_CONNECTION_ERROR) from exc
        folders = []
        folder_errors = []
        for folder_id, name in ((6, "Inbox"), (23, "Junk")):
            try:
                folders.append((name, namespace.GetDefaultFolder(folder_id)))
            except Exception as exc:
                folder_errors.append(f"{name}: {exc}")
        if not folders:
            raise RuntimeError(OUTLOOK_CONNECTION_ERROR)

        opened_folders = 0
        for folder_name, folder in folders:
            try:
                items = folder.Items
                items.Sort("[ReceivedTime]", True)
                total = items.Count
                opened_folders += 1
            except Exception as exc:
                folder_errors.append(f"{folder_name}: {exc}")
                continue
            for index in range(1, min(total, limit) + 1):
                try:
                    item = items.Item(index)
                    received_ts = _outlook_epoch(item.ReceivedTime)
                except Exception:
                    continue
                if received_ts < since_ts:
                    break
                if until_ts is not None and received_ts > until_ts:
                    continue
                try:
                    entry_id = str(item.EntryID)
                except Exception:
                    entry_id = f"{received_ts}:{index}"
                if entry_id in processed:
                    continue
                try:
                    subject = str(item.Subject or "")
                except Exception:
                    subject = ""
                template = None
                for candidate in templates:
                    candidate_subject = str(
                        candidate.get("subject_filter") or ""
                    ).strip()
                    if (
                        candidate_subject
                        and candidate_subject.lower() in subject.lower()
                    ):
                        template = candidate
                        break
                if template is None:
                    continue
                to_addresses, cc_addresses = _item_addresses(item)
                if (
                    gears_email not in to_addresses
                    or gears_email in cc_addresses
                ):
                    continue
                body = ""
                try:
                    body = item.Body or ""
                except Exception:
                    body = ""
                if not body:
                    try:
                        body = _strip_html(item.HTMLBody or "")
                    except Exception:
                        body = ""
                persons, vrns = extract_email_identifiers(
                    subject, body[:200000]
                )
                if not persons and not vrns:
                    continue
                matches.append(
                    {
                        "entry_id": entry_id,
                        "subject": subject,
                        "from": _sender_address(item),
                        "received_ts": received_ts,
                        "received": _format_time(received_ts),
                        "folder": folder_name,
                        "variables": _variables_from(persons, vrns),
                        "persons": persons,
                        "vrns": vrns,
                        "identifiers": _identifiers_list(persons, vrns),
                        "to": sorted(to_addresses),
                        "cc": sorted(cc_addresses),
                    }
                )
        if opened_folders == 0:
            raise RuntimeError(OUTLOOK_CONNECTION_ERROR)
        matches.sort(key=lambda item: item["received_ts"])
        return matches
    finally:
        try:
            OUTLOOK_LOCK.release()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def preview_emails(start_ts, end_ts):
    now = _now()
    try:
        start = max(0.0, float(start_ts))
        end = min(float(end_ts), now)
    except (TypeError, ValueError):
        raise ValueError("Choose a valid start and end time.")
    if start >= end:
        raise ValueError("The start time must be before the end time.")
    if end - start > 7 * 86400:
        start = end - 7 * 86400
    config = _load_monitor_config()
    if not config.get("gears_email"):
        credentials = _load_gears_credentials(_load_gears_config())
        if credentials:
            config["gears_email"] = credentials[0]
    matches = scan_emails(
        start,
        config,
        limit=MAX_SCAN_PER_FOLDER,
        ignore_processed=True,
        until_ts=end,
    )
    return [
        {
            "id": match.get("entry_id"),
            "entry_id": match.get("entry_id"),
            "subject": match.get("subject"),
            "from": match.get("from"),
            "received": match.get("received"),
            "received_ts": match.get("received_ts"),
            "folder": match.get("folder"),
            "variables": match.get("variables") or {},
            "persons": match.get("persons") or [],
            "vrns": match.get("vrns") or [],
            "identifiers": match.get("identifiers") or [],
            "to": match.get("to") or [],
            "cc": match.get("cc") or [],
        }
        for match in reversed(matches)
    ]


def _is_transient_error(message):
    """Classify a GEARS failure.

    Anything that looks like a temporary account/network problem is retried.
    Unknown errors are also retried: losing an email forever is worse than a
    slow retry loop.
    """
    text = str(message or "").lower()
    permanent = (
        "could not find billableactionid",
        "invalid nric",
        "invalid fin",
        "invalid vrn",
        "invalid uen",
        "invalid workpass",
        "checksum",
        "cannot query field",
        "unknown field",
        "not defined",
    )
    if any(marker in text for marker in permanent):
        return False
    return True


def _summary_field(summary, label):
    for field in (summary or {}).get("fields") or []:
        if str(field.get("label") or "") == label:
            return str(field.get("value") or "").strip()
    return ""


def _reply_vrn(result, focus_vrn, identifier):
    if focus_vrn:
        return focus_vrn
    summary = (result or {}).get("summary") or {}
    vrn = _summary_field(summary, "VRN")
    if vrn and vrn != "-":
        return vrn
    if (result or {}).get("search_type") == "vehicle":
        return identifier
    for group in summary.get("vehicle_groups") or []:
        vehicles = group.get("vehicles") or []
        if len(vehicles) == 1 and vehicles[0].get("vrn"):
            return str(vehicles[0]["vrn"])
    return None


def _reply_section_lines(result, vrn):
    summary = (result or {}).get("summary") or {}

    def value(label):
        text = _summary_field(summary, label)
        return text if text and text != "-" else "-"

    return [
        f"Results for vehicle number {vrn}:",
        "",
        f"Current Insurer: {value('Current Insurer')}",
        f"Current NCD: {value('Current NCD')}",
        f"Renewal NCD: {value('Renewal NCD')}",
        f"NCD Protection: {value('NCD Protection')}",
        (
            "No. of accidents past 3 years: "
            f"{value('No. of accidents past 3 years')}"
        ),
        (
            "Total claim amount past 3 years: "
            f"{value('Claim amount past 3 years')}"
        ),
    ]


def _checked_note_lines(checked):
    lines = ["This single email provides information for all the checked:"]
    for item in checked or []:
        label = str(item.get("label") or "").strip()
        value = str(item.get("value") or "").strip()
        if not value:
            continue
        lines.append(f"- {label}: {value}" if label else f"- {value}")
    lines.append("")
    return lines


def build_combined_reply_body(sections, checked=None):
    """Build one reply body covering every check from a single email."""
    valid = [
        section
        for section in sections or []
        if section.get("vrn") and section.get("result") is not None
    ]
    if not valid:
        return None
    multiple = len(valid) > 1 or len(checked or []) > 1
    lines = ["Dear Intermediary,", ""]
    if multiple:
        lines.extend(_checked_note_lines(checked))
    for index, section in enumerate(valid):
        if index:
            lines.append("")
        lines.extend(_reply_section_lines(section.get("result"), section["vrn"]))
    return "\n".join(lines)


def build_reply_body(result, vrn, checked=None):
    multiple = len(checked or []) > 1
    return build_combined_reply_body(
        [{"result": result, "vrn": vrn}],
        checked if multiple else None,
    )


def _plain_body_to_html(body):
    """Convert the visible plain-text email body into clean HTML paragraphs.

    Sending HTML keeps the body readable in external mail clients and lets
    Exchange's outbound disclaimer/footer render as a separate styled block
    instead of being flattened into the last sentence.
    """
    text = str(body or "").replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = []
    current = []

    def flush():
        if not current:
            return
        paragraphs.append(
            '<p style="margin:0 0 12pt 0; font-family:Calibri,Arial,sans-serif; '
            'font-size:11pt; color:#000000;">'
            + "<br>".join(current)
            + "</p>"
        )
        current.clear()

    for line in text.split("\n"):
        if line.strip():
            current.append(html.escape(line, quote=False))
        else:
            flush()
    flush()
    if not paragraphs:
        paragraphs.append(
            '<p style="margin:0 0 12pt 0; font-family:Calibri,Arial,sans-serif; '
            'font-size:11pt; color:#000000;">&nbsp;</p>'
        )
    return (
        '<html><head><meta charset="utf-8"></head>'
        '<body style="font-family:Calibri,Arial,sans-serif; font-size:11pt; '
        'color:#000000;">'
        + "".join(paragraphs)
        + '<p style="margin:0; font-family:Calibri,Arial,sans-serif; '
        'font-size:11pt;">&nbsp;</p></body></html>'
    )


def send_email_reply(reply):
    """Send an approved reply through classic Outlook."""
    to_address = str(reply.get("to_address") or "").strip()
    body = str(reply.get("body") or "")
    subject = str(reply.get("subject") or "").strip()
    entry_id = reply.get("entry_id")
    if not to_address or "@" not in to_address:
        raise ValueError("The original sender address is missing.")
    if not body.strip():
        raise ValueError("The reply is empty.")

    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    OUTLOOK_LOCK.acquire()
    try:
        try:
            outlook = win32com.client.Dispatch("Outlook.Application")
            namespace = outlook.GetNamespace("MAPI")
        except Exception as exc:
            raise RuntimeError(f"Could not open classic Outlook: {exc}") from exc

        mail = None
        if entry_id:
            try:
                original = namespace.GetItemFromID(str(entry_id))
                mail = original.Reply()
            except Exception:
                mail = None
        if mail is None:
            mail = outlook.CreateItem(0)

        try:
            mail.To = to_address
        except Exception:
            pass
        if subject:
            mail.Subject = subject
        try:
            mail.BodyFormat = 2
        except Exception:
            pass
        try:
            mail.HTMLBody = _plain_body_to_html(body)
        except Exception:
            mail.Body = body
        mail.Send()
    finally:
        try:
            OUTLOOK_LOCK.release()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


class EmailMonitor:
    def __init__(self):
        self.config = _load_monitor_config()
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._catchup_event = threading.Event()
        self._catchup_choice = None
        self._thread = None
        self.status = "stopped"
        self.logs = []
        self.last_scan = None
        self.last_scan_ok = None
        self.last_error = None
        self.last_match = None
        self.pending_catchup = None
        self.login_callback = None
        self.login_status_callback = None
        self.login_job_id = None
        self._force_baseline = None
        self._force_until = None
        self._manual_queue = []
        self._manual_event = threading.Event()
        self._scan_now = threading.Event()
        self._deep_scan_once = False
        self._baseline_ready = False
        self._ignore_processed_once = False
        self._reprocess_seen = set()
        self._login_retry_ts = 0.0
        self._login_attempts = 0
        self.processing = False
        self._last_deep_scan = _now()

    def configure_login_callback(self, callback, status_callback=None):
        self.login_callback = callback
        self.login_status_callback = status_callback

    def _log(self, message):
        with self._lock:
            self.logs.append(
                {
                    "time": datetime.now().strftime("%H:%M:%S"),
                    "message": str(message),
                }
            )
            if len(self.logs) > 200:
                del self.logs[:-200]

    def _persist(self):
        with self._lock:
            try:
                _save_monitor_config(self.config)
            except Exception as exc:
                self._log(f"Could not save monitor settings: {exc}")

    def _is_running(self):
        return bool(self._thread and self._thread.is_alive())

    def _token_valid(self):
        cached = _load_cache()
        return bool(cached and _is_valid(cached))

    def get_status(self):
        with self._lock:
            return {
                "status": self.status,
                "running": self._is_running(),
                "config": _config_for_ui(self.config),
                "logs": list(self.logs[-100:]),
                "last_scan": self.last_scan,
                "last_scan_ok": self.last_scan_ok,
                "last_error": self.last_error,
                "last_match": self.last_match,
                "pending_catchup": self.pending_catchup,
                "processing": bool(self.processing),
                "pending_retry_count": len(
                    self.config.get("pending_retries") or {}
                ),
                "login_required": self.status == "awaiting_login",
                "login_job_id": self.login_job_id,
            }

    def save_config(self, data):
        # Update in place. Restarting here would interrupt a billable check
        # and could leave the monitor stopped after the check finished.
        with self._lock:
            for key in (
                "auto_start",
                "auto_login",
                "poll_seconds",
                "cooldown_seconds",
                "catch_up_policy",
            ):
                if key in data:
                    self.config[key] = data[key]
            self.config["auto_login"] = bool(self.config.get("auto_login"))
            if "move_okta_email_to_trash" in data:
                self.config["move_okta_email_to_trash"] = bool(
                    data.get("move_okta_email_to_trash")
                )
            for folder_key in (
                "reply_email_folder_id",
                "reply_email_folder_store_id",
                "reply_email_folder_name",
            ):
                if folder_key in data:
                    self.config[folder_key] = str(
                        data.get(folder_key) or ""
                    ).strip()
            if not self.config.get("reply_email_folder_id"):
                self.config["reply_email_folder_id"] = ""
                self.config["reply_email_folder_store_id"] = ""
                self.config["reply_email_folder_name"] = ""
            if "gears_email" in data:
                email = str(data.get("gears_email") or "").strip()
                if email and (
                    "@" not in email
                    or any(character.isspace() for character in email)
                ):
                    raise ValueError("Enter a valid email address.")
                self.config["gears_email"] = email or None
            if "subject_filter" in data:
                subject_filter = str(data.get("subject_filter") or "").strip()
                if not subject_filter:
                    raise ValueError("Enter a subject filter.")
                self.config["subject_filter"] = subject_filter
            if "variable_labels" in data:
                configured = data.get("variable_labels")
                if not isinstance(configured, dict):
                    raise ValueError("Invalid variable labels.")
                labels = dict(DEFAULT_VARIABLE_LABELS)
                for key in labels:
                    value = str(configured.get(key) or "").strip()
                    if not value:
                        raise ValueError("Every variable needs a label.")
                    labels[key] = value
                self.config["variable_labels"] = labels
            if "label_mappings" in data:
                configured = data.get("label_mappings")
                if not isinstance(configured, list) or not configured:
                    raise ValueError("Add at least one label mapping.")
                cleaned = []
                for item in configured:
                    if not isinstance(item, dict):
                        continue
                    key = str(item.get("key") or "").upper()
                    label = str(item.get("label") or "").strip()
                    if key not in DEFAULT_VARIABLE_LABELS:
                        raise ValueError("Choose a valid variable.")
                    if not label:
                        raise ValueError("Every label needs text.")
                    cleaned.append({"label": label, "key": key})
                if not cleaned:
                    raise ValueError("Add at least one label mapping.")
                self.config["label_mappings"] = cleaned
                labels = dict(
                    self.config.get("variable_labels") or DEFAULT_VARIABLE_LABELS
                )
                for item in cleaned:
                    labels[item["key"]] = item["label"]
                self.config["variable_labels"] = labels
            if "templates" in data:
                configured = data.get("templates")
                if not isinstance(configured, list) or not configured:
                    raise ValueError("Add at least one template.")
                templates = []
                labels = dict(
                    self.config.get("variable_labels")
                    or DEFAULT_VARIABLE_LABELS
                )
                default_mappings = [
                    dict(mapping)
                    for mapping in (
                        self.config.get("label_mappings")
                        or [
                            {"label": labels[key], "key": key}
                            for key in labels
                        ]
                    )
                    if mapping.get("key") in labels and mapping.get("label")
                ] or [
                    {"label": labels[key], "key": key} for key in labels
                ]
                for index, item in enumerate(configured):
                    if not isinstance(item, dict):
                        continue
                    subject = str(item.get("subject_filter") or "").strip()
                    if not subject:
                        raise ValueError("Every template needs a subject.")
                    name = (
                        str(item.get("name") or "").strip()
                        or subject
                        or f"Template {index + 1}"
                    )
                    mappings = item.get("label_mappings")
                    cleaned = []
                    if isinstance(mappings, list):
                        for mapping in mappings:
                            if not isinstance(mapping, dict):
                                continue
                            key = str(mapping.get("key") or "").upper()
                            label = str(mapping.get("label") or "").strip()
                            if key not in DEFAULT_VARIABLE_LABELS:
                                raise ValueError("Choose a valid variable.")
                            if not label:
                                raise ValueError("Every label needs text.")
                            cleaned.append({"label": label, "key": key})
                    if not cleaned:
                        cleaned = [dict(mapping) for mapping in default_mappings]
                    templates.append(
                        {
                            "name": name,
                            "subject_filter": subject,
                            "label_mappings": cleaned,
                        }
                    )
                    for mapping in cleaned:
                        labels[mapping["key"]] = mapping["label"]
                if not templates:
                    raise ValueError("Add at least one template.")
                self.config["templates"] = templates
                self.config["subject_filter"] = templates[0]["subject_filter"]
                self.config["label_mappings"] = [
                    dict(mapping)
                    for mapping in templates[0]["label_mappings"]
                ]
                self.config["variable_labels"] = labels
            elif self.config.get("templates"):
                templates = [
                    {
                        "name": item.get("name") or "Template",
                        "subject_filter": item.get("subject_filter") or "",
                        "label_mappings": [
                            dict(mapping)
                            for mapping in item.get("label_mappings") or []
                        ],
                    }
                    for item in self.config["templates"]
                ]
                if templates:
                    templates[0]["subject_filter"] = self.config.get(
                        "subject_filter", templates[0]["subject_filter"]
                    )
                    templates[0]["label_mappings"] = [
                        dict(mapping)
                        for mapping in self.config.get(
                            "label_mappings",
                            templates[0]["label_mappings"],
                        )
                    ]
                    self.config["templates"] = templates
            if "reply_templates" in data:
                configured = data.get("reply_templates")
                if not isinstance(configured, list) or not configured:
                    raise ValueError("Add at least one template.")
                cleaned = []
                seen_ids = set()
                seen_names = set()
                for index, item in enumerate(configured):
                    if not isinstance(item, dict):
                        continue
                    name = (
                        str(item.get("name") or "").strip()
                        or f"Template {index + 1}"
                    )
                    if name in seen_names:
                        raise ValueError("Template names must be unique.")
                    seen_names.add(name)
                    template_id = (
                        str(item.get("id") or "").strip()
                        or f"template-{index + 1}"
                    )
                    if template_id in seen_ids:
                        template_id = f"{template_id}-{index + 1}"
                    seen_ids.add(template_id)
                    modules = []
                    for raw_key in item.get("modules") or []:
                        raw_key = str(raw_key or "").strip()
                        keys = LEGACY_MODULE_EXPANSIONS.get(
                            raw_key, [raw_key]
                        )
                        for key in keys:
                            if key not in REPLY_MODULE_KEYS:
                                raise ValueError(
                                    "Choose valid template modules."
                                )
                            if key not in modules:
                                modules.append(key)
                    cleaned.append(
                        {
                            "id": template_id,
                            "name": name,
                            "modules": modules,
                        }
                    )
                if not cleaned:
                    raise ValueError("Add at least one template.")
                self.config["reply_templates"] = cleaned
            if "default_reply_template" in data:
                default_id = str(
                    data.get("default_reply_template") or ""
                ).strip()
                templates_now = (
                    self.config.get("reply_templates")
                    or DEFAULT_REPLY_TEMPLATES
                )
                ids = {item["id"] for item in templates_now}
                if default_id not in ids:
                    default_id = templates_now[0]["id"]
                self.config["default_reply_template"] = default_id
            else:
                templates_now = (
                    self.config.get("reply_templates")
                    or DEFAULT_REPLY_TEMPLATES
                )
                ids = {item["id"] for item in templates_now}
                if self.config.get("default_reply_template") not in ids:
                    self.config["default_reply_template"] = templates_now[0][
                        "id"
                    ]
            self.config["poll_seconds"] = 10
            self.config["cooldown_seconds"] = 0
            self.config.pop("cooldown_minutes", None)
            validate_config(self.config)
            _save_monitor_config(self.config)
        return self.get_status()

    def _load_gears_email(self):
        credentials = _load_gears_credentials(_load_gears_config())
        if credentials:
            return credentials[0]
        return None

    def update_gears_email(self, email):
        """Set the default watched address only when none is configured."""
        with self._lock:
            if not self.config.get("gears_email"):
                self.config["gears_email"] = str(email or "").strip() or None
        self._persist()

    def get_reply_templates(self):
        with self._lock:
            templates = [
                {
                    "id": item.get("id"),
                    "name": item.get("name") or "Template",
                    "modules": list(item.get("modules") or []),
                }
                for item in (
                    self.config.get("reply_templates")
                    or DEFAULT_REPLY_TEMPLATES
                )
            ]
            default_id = self.config.get("default_reply_template")
        if not templates:
            templates = _clean_reply_templates(None)
        default = next(
            (item for item in templates if item.get("id") == default_id),
            templates[0] if templates else None,
        )
        return templates, default

    def start(self):
        with self._lock:
            if self._is_running():
                if self._stop.is_set():
                    self.status = "stopping"
                return self.get_status()
            gears_email = (
                str(self.config.get("gears_email") or "").strip()
                or self._load_gears_email()
            )
            if not gears_email:
                self.status = "error"
                self._log(
                    "No saved GEARS email. Save GEARS credentials in the "
                    "Account tab first."
                )
                return self.get_status()
            self.config["gears_email"] = gears_email
            try:
                validate_config(self.config)
            except ValueError as exc:
                self.status = "error"
                self._log(f"Cannot start: {exc}")
                return self.get_status()
            self._stop.clear()
            self._catchup_event.clear()
            self._catchup_choice = None
            self.pending_catchup = None
            self._baseline_ready = False
            self._scan_now.clear()
            if self._force_baseline is None and not self._manual_queue:
                self._ignore_processed_once = False
                self._reprocess_seen = set()
            self.status = "starting"
            self._log("Email monitor started.")
            self._thread = threading.Thread(
                target=self._thread_main, daemon=True
            )
            self._thread.start()
        return self.get_status()

    def start_if_enabled(self):
        with self._lock:
            enabled = bool(self.config.get("auto_start"))
        if enabled:
            return self.start()
        return self.get_status()

    def stop(self):
        was_running = self._is_running()
        self._stop.set()
        self._catchup_event.set()
        thread = self._thread
        if (
            thread
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=5)
        with self._lock:
            self.status = "stopping" if self._is_running() else "stopped"
            if was_running:
                self._log("Email monitor paused.")
            self._persist()
        return self.get_status()

    def choose_catch_up(self, choice):
        if choice not in ("all", "24h", "7d", "now", "cancel"):
            raise ValueError("Invalid catch-up choice.")
        with self._lock:
            if not self.pending_catchup:
                raise ValueError("No catch-up choice is pending.")
            self._catchup_choice = choice
        self._catchup_event.set()
        return self.get_status()

    def reprocess(self, hours=24):
        try:
            hours = max(1, min(int(hours), 168))
        except (TypeError, ValueError):
            hours = 24
        if self._is_running():
            self.stop()
            if self._is_running():
                self._log(
                    "Monitor is still stopping. Click Reprocess again in a moment."
                )
                return self.get_status()
        with self._lock:
            self._force_baseline = _now() - hours * 3600
            self._ignore_processed_once = True
            self._reprocess_seen = set()
            self._baseline_ready = False
        self._log(f"Reprocessing emails from the last {hours} hour(s).")
        return self.start()

    def process_selected(self, matches):
        cleaned = [match for match in matches if isinstance(match, dict)]
        if not cleaned:
            raise ValueError("Select at least one email.")
        if len(cleaned) > 500:
            raise ValueError("Too many emails selected.")
        with self._lock:
            self._manual_queue.extend(cleaned)
            self._ignore_processed_once = True
            self._reprocess_seen = set()
            self._manual_event.set()
        self._log(f"Queued {len(cleaned)} selected email(s).")
        if not self._is_running():
            return self.start()
        self._scan_now.set()
        return self.get_status()

    def _run_manual_cycle(self):
        with self._lock:
            matches = list(self._manual_queue)
            self._manual_queue.clear()
            self._manual_event.clear()
        if not matches:
            return
        self.status = "running"
        self._log(f"Processing {len(matches)} selected email(s).")
        for match in matches:
            if self._stop.is_set():
                break
            try:
                outcome = self._process_match(match)
                if outcome == "done":
                    history_store.upsert_checked_email(match)
            except Exception as exc:
                self._log(f"Selected email failed: {exc}")
        with self._lock:
            self._ignore_processed_once = False
            self._reprocess_seen = set()
        self._persist()

    def reprocess_range(self, start_ts, end_ts):
        now = _now()
        try:
            start = float(start_ts)
            end = float(end_ts)
        except (TypeError, ValueError):
            raise ValueError("Choose a valid start and end time.")
        end = min(end, now)
        start = max(0.0, start)
        if start >= end:
            raise ValueError("The start time must be before the end time.")
        if end - start > 7 * 86400:
            start = end - 7 * 86400
        if self._is_running():
            self.stop()
            if self._is_running():
                self._log(
                    "Monitor is still stopping. Click Reprocess again in a moment."
                )
                return self.get_status()
        with self._lock:
            self._force_baseline = start
            self._force_until = end
            self._ignore_processed_once = True
            self._reprocess_seen = set()
            self._baseline_ready = False
        self._log(
            "Reprocessing emails from "
            f"{_format_time(start)} to {_format_time(end)}."
        )
        return self.start()

    def scan_now(self):
        with self._lock:
            self._deep_scan_once = True
        if not self._is_running():
            return self.start()
        self._scan_now.set()
        self._log("Manual scan requested.")
        return self.get_status()

    def test_email(self, subject, body, to_text="", cc_text=""):
        with self._lock:
            gears_email = self.config.get("gears_email") or self._load_gears_email()
            if gears_email:
                self.config["gears_email"] = gears_email
            subject_filter = self.config.get("subject_filter") or "NCD CHECK"
            variable_labels = self.config.get("variable_labels")
            label_mappings = self.config.get("label_mappings")
            templates = self.config.get("templates")
        to_addresses = _addresses_from_text(to_text)
        cc_addresses = _addresses_from_text(cc_text)
        if not to_text.strip() and gears_email:
            to_addresses = {gears_email.lower()}
        matched, variables, reason = email_matches(
            subject,
            body,
            to_addresses,
            cc_addresses,
            gears_email,
            subject_filter,
            variable_labels,
            label_mappings,
            templates,
        )
        persons, vrns = extract_email_identifiers(subject, body)
        parts = [
            f"{person.get('label')} {person.get('value')}"
            for person in persons
        ] + [f"VRN {vrn}" for vrn in vrns]
        mode = " + ".join(parts) if parts else "-"
        return {
            "matched": matched,
            "variables": variables,
            "persons": persons,
            "vrns": vrns,
            "identifiers": _identifiers_list(persons, vrns),
            "mode": mode,
            "reason": reason,
        }

    def _initial_baseline(self):
        pending_floor = self._pending_floor()

        def clamp(value):
            if value is None:
                return None
            if pending_floor is not None:
                return min(value, pending_floor - 1)
            return value

        if self._force_baseline is not None:
            value = self._force_baseline
            self._force_baseline = None
            return clamp(value)
        with self._lock:
            last = self.config.get("last_received_ts")
            policy = self.config.get("catch_up_policy") or "ask"
        now = _now()
        if not last:
            return clamp(now)
        try:
            last = float(last)
        except (TypeError, ValueError):
            return clamp(now)
        if last > now:
            # A clock change should not freeze the monitor in the future.
            last = now
        if policy == "now":
            return clamp(now)
        if policy == "24h":
            return clamp(now - 86400)
        if policy == "7d":
            return clamp(now - 7 * 86400)
        if policy == "all":
            return clamp(last)
        if policy != "ask":
            return clamp(last)
        if now - last < 60:
            return clamp(last)

        self.status = "scanning_catchup"
        self._log(f"Checking emails since {_format_time(last)} for catch-up.")
        try:
            matches = scan_emails(last, self.config)
        except Exception as exc:
            self._log(f"Could not scan for catch-up: {exc}")
            # Keep the old watermark so the backlog is not skipped.
            return clamp(last)
        pending = {
            "since_ts": last,
            "last_check": _format_time(last),
            "count": len(matches),
            "subjects": [match["subject"][:100] for match in matches[:5]],
        }
        if not matches:
            self._log("No matching emails to catch up.")
            return clamp(last)

        with self._lock:
            self.pending_catchup = pending
            self.status = "awaiting_catchup"
            self._catchup_event.clear()
            self._catchup_choice = None
        self._log(
            f"Found {len(matches)} matching email(s) since "
            f"{pending['last_check']}. Waiting for catch-up choice."
        )
        while not self._stop.is_set():
            if self._catchup_event.wait(1):
                break
        if self._stop.is_set():
            return None
        with self._lock:
            choice = self._catchup_choice
            self._catchup_choice = None
            self.pending_catchup = None
            self.status = "running"
        if choice == "cancel":
            self._stop.set()
            return None
        if choice == "all":
            return clamp(last)
        if choice == "24h":
            return clamp(now - 86400)
        if choice == "7d":
            return clamp(now - 7 * 86400)
        return clamp(now)

    def _mark_processed(self, entry_id):
        with self._lock:
            ids = self.config.setdefault("processed_ids", [])
            if entry_id not in ids:
                ids.append(entry_id)
            if len(ids) > MAX_PROCESSED_IDS:
                del ids[:-MAX_PROCESSED_IDS]
            (self.config.get("pending_retries") or {}).pop(entry_id, None)

    def _clear_retry(self, entry_id):
        with self._lock:
            (self.config.get("pending_retries") or {}).pop(entry_id, None)

    def _prune_retries(self):
        retries = self.config.setdefault("pending_retries", {})
        cutoff = _now() - MAX_RETRY_AGE_SECONDS
        for key, item in list(retries.items()):
            try:
                received = float(item.get("received_ts") or 0)
            except (TypeError, ValueError):
                received = 0
            attempts = 0
            try:
                attempts = int(item.get("attempts") or 0)
            except (TypeError, ValueError):
                pass
            if (received and received < cutoff) or attempts > MAX_RETRY_ATTEMPTS:
                del retries[key]
                ids = self.config.setdefault("processed_ids", [])
                if key not in ids:
                    ids.append(key)
                if len(ids) > MAX_PROCESSED_IDS:
                    del ids[:-MAX_PROCESSED_IDS]

    def _schedule_retry(self, match, message, billable_action_id=None):
        entry_id = match.get("entry_id")
        if not entry_id:
            return
        with self._lock:
            retries = self.config.setdefault("pending_retries", {})
            item = dict(retries.get(entry_id) or {})
            item["received_ts"] = match.get("received_ts")
            item["subject"] = str(match.get("subject") or "")[:200]
            item["attempts"] = int(item.get("attempts") or 0) + 1
            if billable_action_id is not None:
                item["billable_action_id"] = billable_action_id
            delay = min(
                MAX_RETRY_DELAY,
                BASE_RETRY_DELAY * (2 ** min(item["attempts"] - 1, 6)),
            )
            item["next_ts"] = _now() + delay
            item["last_error"] = str(message or "")[:500]
            retries[entry_id] = item
            self._prune_retries()
            pending = len(retries)
        self._persist()
        minutes = max(1, int(delay // 60))
        self._log(
            f"Retry {item['attempts']} for '{item['subject'][:60]}' in "
            f"{minutes} min: {str(message)[:160]}"
        )
        self.last_error = str(message or "")[:500]
        self.last_scan_ok = False
        with self._lock:
            self.status = "running" if self._token_valid() else "awaiting_login"
        if pending:
            self._log(f"{pending} email(s) waiting to be retried.")

    def _pending_floor(self):
        with self._lock:
            retries = self.config.get("pending_retries") or {}
            values = []
            for item in retries.values():
                try:
                    values.append(float(item.get("received_ts")))
                except (TypeError, ValueError):
                    continue
            return min(values) if values else None

    def _cooldown_key(self, identifier, focus_vrn):
        key = gears_core.normalize_identifier(identifier)
        if focus_vrn:
            key += "|" + gears_core.normalize_identifier(focus_vrn)
        return key

    def _cooldown_active(self, key):
        with self._lock:
            cooldowns = self.config.setdefault("identifier_cooldowns", {})
            last = cooldowns.get(key)
            seconds = int(self.config.get("cooldown_seconds", 0))
            now = _now()
            if last and seconds > 0 and now - float(last) < seconds:
                return True
            return False

    def _set_cooldown(self, key):
        with self._lock:
            cooldowns = self.config.setdefault("identifier_cooldowns", {})
            now = _now()
            cooldowns[key] = now
            cutoff = now - 86400
            for name in list(cooldowns):
                try:
                    if float(cooldowns[name]) < cutoff:
                        del cooldowns[name]
                except (TypeError, ValueError):
                    del cooldowns[name]

    def _login_backoff(self):
        delay = min(900, 60 * (2 ** min(max(self._login_attempts - 1, 0), 4)))
        return delay

    def _ensure_login(self):
        now = _now()
        if now < self._login_retry_ts:
            remaining = int(self._login_retry_ts - now)
            self._log(f"Login retry cooling down for {remaining}s.")
            return False
        with self._lock:
            self.status = "awaiting_login"
        self._log("Login required. Opening the GEARS login job...")
        self._login_attempts += 1
        if self.login_callback:
            try:
                started = self.login_callback()
                if not started:
                    self._log(
                        "A login or other job is already running; waiting."
                    )
            except Exception as exc:
                self._log(f"Could not start login: {exc}")

        deadline = time.monotonic() + LOGIN_WAIT_SECONDS
        while not self._stop.is_set():
            if self._token_valid():
                with self._lock:
                    self.status = "running"
                self._login_attempts = 0
                self._login_retry_ts = 0.0
                self._log("Login complete; resuming email monitor.")
                return True

            if self.login_status_callback and self.login_job_id:
                try:
                    snapshot = self.login_status_callback(self.login_job_id)
                except Exception:
                    snapshot = None
                if snapshot and snapshot.get("status") == "error":
                    error = snapshot.get("error") or "login failed"
                    self._log(f"Login failed: {error}")
                    self.last_error = f"Login failed: {error}"
                    self._login_retry_ts = _now() + self._login_backoff()
                    return False

            if time.monotonic() > deadline:
                self._log("Login timed out; will retry after a cooldown.")
                self._login_retry_ts = _now() + self._login_backoff()
                return False

            self._stop.wait(3)
        return False

    def _match_checked_items(self, match):
        persons = match.get("persons")
        vrns = match.get("vrns")
        if not isinstance(persons, list) or not isinstance(vrns, list):
            persons = []
            vrns = []
            variables = match.get("variables") or {}
            for key in PERSON_IDENTIFIER_KEYS:
                value = variables.get(key)
                if value:
                    label = "Workpass" if key == "WORKPASS" else key
                    persons.append(
                        {"key": key, "label": label, "value": value}
                    )
            raw_vrn = variables.get("VRN")
            if raw_vrn:
                vrns = [raw_vrn]
        cleaned_persons = []
        for person in persons:
            if not isinstance(person, dict):
                continue
            value = str(person.get("value") or "").strip()
            if not value:
                continue
            key = str(person.get("key") or "").upper() or "NRIC"
            label = str(person.get("label") or key).strip()
            cleaned_persons.append(
                {"key": key, "label": label, "value": value.upper()}
            )
        cleaned_vrns = []
        for vrn in vrns:
            value = str(vrn or "").strip().upper()
            if value and value not in cleaned_vrns:
                cleaned_vrns.append(value)
        return cleaned_persons, cleaned_vrns

    def _target_allowed(self, key, identifier, focus_vrn=None):
        if self._ignore_processed_once:
            if key in self._reprocess_seen:
                label = (
                    f"{identifier} / {focus_vrn}" if focus_vrn else identifier
                )
                self._log(f"Skipped duplicate {label} in this reprocess run.")
                return False
            self._reprocess_seen.add(key)
            return True
        if self._cooldown_active(key):
            label = f"{identifier} / {focus_vrn}" if focus_vrn else identifier
            self._log(f"Skipped {label}: cooldown is still active.")
            return False
        return True

    @staticmethod
    def _person_owned_vrns(result):
        owned = set()
        summary = (result or {}).get("summary") or {}
        for group in summary.get("vehicle_groups") or []:
            for vehicle in group.get("vehicles") or []:
                vrn = gears_core.normalize_identifier(vehicle.get("vrn"))
                if vrn and vrn != "-":
                    owned.add(vrn)
        if not owned:
            for item in (result or {}).get("responses") or []:
                if item.get("label") != "explorationPerson: owned vehicles":
                    continue
                data = (
                    (item.get("response") or {}).get("data") or {}
                ).get("explorePerson") or {}
                for entry in data.get("ownedVehicles") or []:
                    vehicle = entry.get("vehicle") or {}
                    vrn = gears_core.normalize_identifier(vehicle.get("vrn"))
                    if vrn:
                        owned.add(vrn)
        return owned

    def _save_retry_progress(
        self,
        match,
        add_done_key=None,
        add_matched_vrns=None,
        clear_billable=False,
    ):
        entry_id = match.get("entry_id")
        if not entry_id:
            return
        with self._lock:
            retries = self.config.setdefault("pending_retries", {})
            item = dict(retries.get(entry_id) or {})
            if not item:
                item = {
                    "received_ts": match.get("received_ts"),
                    "subject": str(match.get("subject") or "")[:200],
                    "attempts": 0,
                    "next_ts": 0,
                }
            if add_done_key:
                keys = list(item.get("done_keys") or [])
                if add_done_key not in keys:
                    keys.append(add_done_key)
                item["done_keys"] = keys
            if add_matched_vrns:
                matched = list(item.get("matched_vrns") or [])
                for value in add_matched_vrns:
                    if value not in matched:
                        matched.append(value)
                item["matched_vrns"] = matched
            if clear_billable:
                item.pop("billable_action_id", None)
            retries[entry_id] = item

    def _sync_email_reply(
        self, match, search_id, identifier, focus_vrn, result
    ):
        sender = match.get("from")
        if not sender:
            self._log("No sender address was found; reply not queued.")
            return
        entry_id = match.get("entry_id")
        existing = (
            history_store.get_open_email_reply(entry_id)
            if entry_id
            else None
        )
        link_ids = list((existing or {}).get("search_ids") or [])
        if search_id is not None and search_id not in link_ids:
            link_ids.append(search_id)
        kept_ids = []
        for linked_id in link_ids:
            item = history_store.get_search(linked_id)
            if item:
                kept_ids.append(linked_id)
        template = find_reply_template(self.config)
        body, label = render_reply_for_search_ids(
            kept_ids, template, recipient=sender
        )
        if not body or not kept_ids:
            self._log("No stored result was found; reply not queued.")
            return
        status = (
            "held"
            if any(
                history_store.search_needs_review(item)
                for item in kept_ids
            )
            else "pending"
        )
        previous_status = (existing or {}).get("status")
        history_store.upsert_email_reply(
            entry_id=entry_id,
            to_address=sender,
            subject="RE: " + str(match.get("subject") or "NCD CHECK"),
            body=body,
            search_ids=kept_ids,
            primary_search_id=kept_ids[0],
            source_subject=match.get("subject"),
            source_received=match.get("received"),
            vrn=label,
            status=status,
            template_id=template.get("id"),
            template_name=template.get("name"),
        )
        if status == "held":
            self._log(f"Reply held for review: {sender} ({label}).")
        else:
            self._log(f"Reply ready for approval: {sender} ({label}).")

    def _record_success(self, match, identifier, focus_vrn, result):
        search_id = None
        try:
            search_id = history_store.add_search(
                result.get("input") or identifier,
                result.get("search_type") or "person",
                "success",
                result=result,
                identifier_type=result.get("identifier_type"),
                source="email",
                email_subject=match.get("subject"),
                email_received=match.get("received"),
                email_entry_id=match.get("entry_id"),
            )
        except Exception:
            self._log("NCD check succeeded but history write failed.")

        if search_id:
            self._sync_email_reply(
                match, search_id, identifier, focus_vrn, result
            )

        summary = result.get("summary") or {}
        result_field = next(
            (
                field.get("value")
                for field in summary.get("fields", [])
                if field.get("label") == "Result"
            ),
            None,
        )
        if result_field:
            self._log(f"{identifier}: {result_field}")
        else:
            self._log(f"NCD check complete for {identifier}.")
        self.last_match = {
            "identifier": identifier,
            "vrn": focus_vrn,
            "subject": match["subject"],
            "received": match["received"],
            "time": _format_time(_now()),
        }
        self.last_error = None
        self.last_scan_ok = True

    def _record_permanent_error(
        self, match, identifier, message, search_type, identifier_type
    ):
        self._log(f"NCD check failed for {identifier}: {message}")
        try:
            history_store.add_search(
                identifier,
                search_type or "person",
                "error",
                error=str(message or "")[:2000],
                identifier_type=identifier_type,
                source="email",
                email_subject=match.get("subject"),
                email_received=match.get("received"),
                email_entry_id=match.get("entry_id"),
            )
        except Exception:
            self._log("Could not write the failed check to history.")

    def _handle_search_error(
        self,
        match,
        identifier,
        focus_vrn,
        exc,
        search_type,
        identifier_type,
        billable_action_id=None,
    ):
        message = str(exc) or exc.__class__.__name__
        if _is_transient_error(message):
            self._schedule_retry(
                match, message, billable_action_id=billable_action_id
            )
            return "pending"
        self._record_permanent_error(
            match, identifier, message, search_type, identifier_type
        )
        return "error"

    def _run_search_target(
        self,
        match,
        identifier,
        search_type,
        identifier_type,
        focus_vrn,
        reuse_billable_id,
    ):
        if not self._token_valid():
            if not self._ensure_login():
                self._schedule_retry(
                    match,
                    "Login is required.",
                    billable_action_id=reuse_billable_id,
                )
                return None, "pending"
        try:
            try:
                result = gears_core.run_search_with_token(
                    identifier,
                    allow_login=False,
                    focus_vrn=focus_vrn,
                    progress=self._log,
                    billable_action_id=reuse_billable_id,
                )
            except Exception as exc:
                error_name = exc.__class__.__name__
                data_id = (
                    getattr(exc, "billable_action_id", None)
                    or reuse_billable_id
                )
                needs_login = error_name == "AuthError" or bool(
                    getattr(exc, "auth", False)
                )
                if needs_login:
                    if data_id is not None:
                        self._log(
                            f"Saving billableActionID {data_id} before login."
                        )
                        self._schedule_retry(
                            match,
                            str(exc) or error_name,
                            billable_action_id=data_id,
                        )
                    if not self._ensure_login():
                        if data_id is None:
                            self._schedule_retry(
                                match, "Login is required."
                            )
                        return None, "pending"
                    try:
                        result = gears_core.run_search_with_token(
                            identifier,
                            allow_login=False,
                            focus_vrn=focus_vrn,
                            progress=self._log,
                            billable_action_id=data_id,
                        )
                    except Exception as retry_exc:
                        outcome = self._handle_search_error(
                            match,
                            identifier,
                            focus_vrn,
                            retry_exc,
                            search_type,
                            identifier_type,
                            billable_action_id=getattr(
                                retry_exc, "billable_action_id", None
                            )
                            or data_id,
                        )
                        return None, outcome
                else:
                    outcome = self._handle_search_error(
                        match,
                        identifier,
                        focus_vrn,
                        exc,
                        search_type,
                        identifier_type,
                        billable_action_id=data_id,
                    )
                    return None, outcome
            return result, "ok"
        finally:
            pass

    def _process_person_target(
        self,
        match,
        person,
        vrns,
        reuse_billable_id,
        matched_vrns,
    ):
        identifier = str(person.get("value") or "").strip().upper()
        label = str(
            person.get("label") or person.get("key") or "Identifier"
        ).strip()
        pkey = f"person:{identifier}"
        if not identifier:
            return "done"
        if not self._target_allowed(
            self._cooldown_key(identifier, None), identifier
        ):
            self._save_retry_progress(match, add_done_key=pkey)
            return "done"
        try:
            info = gears_core.classify_identifier(identifier)
        except ValueError as exc:
            self._record_permanent_error(
                match, identifier, str(exc), "person", person.get("key")
            )
            self._save_retry_progress(match, add_done_key=pkey)
            return "done"
        if info["search_type"] != "person":
            self._save_retry_progress(match, add_done_key=pkey)
            return "done"
        self._log(
            f"Checking NCD for {label} {identifier} from email "
            f"'{str(match.get('subject') or '')[:80]}'."
        )
        result, outcome = self._run_search_target(
            match,
            identifier,
            info["search_type"],
            info["identifier_type"],
            None,
            reuse_billable_id,
        )
        if outcome == "pending":
            return "pending"
        if outcome != "ok" or not result:
            self._save_retry_progress(match, add_done_key=pkey)
            return "done"
        self._save_retry_progress(match, clear_billable=True)

        owned = self._person_owned_vrns(result)
        matched = [vrn for vrn in vrns if vrn in owned]
        if not matched:
            self._record_success(match, identifier, None, result)
            self._set_cooldown(self._cooldown_key(identifier, None))
            self._save_retry_progress(match, add_done_key=pkey)
            return "done"

        for vrn in matched:
            vkey = self._cooldown_key(vrn, None)
            if not self._target_allowed(vkey, vrn):
                matched_vrns.add(vrn)
                self._save_retry_progress(
                    match,
                    add_matched_vrns=[vrn],
                    clear_billable=True,
                )
                continue
            try:
                vinfo = gears_core.classify_identifier(vrn)
            except ValueError as exc:
                self._record_permanent_error(
                    match, vrn, str(exc), "vehicle", "VRN"
                )
                matched_vrns.add(vrn)
                self._save_retry_progress(
                    match,
                    add_matched_vrns=[vrn],
                    clear_billable=True,
                )
                continue
            if vinfo["search_type"] != "vehicle":
                continue
            self._log(f"Checking VRN {vrn} under {label} {identifier}.")
            vehicle_result, vehicle_outcome = self._run_search_target(
                match,
                vrn,
                vinfo["search_type"],
                vinfo["identifier_type"],
                None,
                None,
            )
            if vehicle_outcome == "pending":
                # The person check is already paid for; on retry let the
                # remaining VRNs run through the vehicle target path.
                self._save_retry_progress(match, add_done_key=pkey)
                return "pending"
            if vehicle_outcome == "ok" and vehicle_result:
                self._record_success(match, vrn, None, vehicle_result)
                self._set_cooldown(vkey)
            matched_vrns.add(vrn)
            self._save_retry_progress(
                match, add_matched_vrns=[vrn], clear_billable=True
            )
        self._save_retry_progress(match, add_done_key=pkey)
        return "done"

    def _process_vehicle_target(
        self,
        match,
        vrn,
        reuse_billable_id,
        matched_vrns,
    ):
        vkey = f"vrn:{vrn}"
        if not self._target_allowed(self._cooldown_key(vrn, None), vrn):
            self._save_retry_progress(match, add_done_key=vkey)
            return "done"
        try:
            info = gears_core.classify_identifier(vrn)
        except ValueError as exc:
            self._record_permanent_error(
                match, vrn, str(exc), "vehicle", "VRN"
            )
            self._save_retry_progress(match, add_done_key=vkey)
            return "done"
        if info["search_type"] != "vehicle":
            self._save_retry_progress(match, add_done_key=vkey)
            return "done"
        self._log(
            f"Checking NCD for VRN {vrn} from email "
            f"'{str(match.get('subject') or '')[:80]}'."
        )
        result, outcome = self._run_search_target(
            match,
            vrn,
            info["search_type"],
            info["identifier_type"],
            None,
            reuse_billable_id,
        )
        if outcome == "pending":
            return "pending"
        if outcome == "ok" and result:
            self._record_success(match, vrn, None, result)
            self._set_cooldown(self._cooldown_key(vrn, None))
        self._save_retry_progress(match, add_done_key=vkey)
        return "done"

    def _process_match(self, match):
        entry_id = match.get("entry_id")
        retry = (self.config.get("pending_retries") or {}).get(entry_id)
        if retry:
            try:
                if float(retry.get("next_ts") or 0) > _now():
                    return "pending"
            except (TypeError, ValueError):
                pass
        done_keys = set((retry or {}).get("done_keys") or [])
        matched_vrns = set((retry or {}).get("matched_vrns") or [])
        reuse_billable_id = (retry or {}).get("billable_action_id")

        persons, vrns = self._match_checked_items(match)
        if not persons and not vrns:
            self._log(
                f"Skipped email '{str(match.get('subject') or '')[:80]}': "
                "no checkable identifier."
            )
            self._mark_processed(entry_id)
            self._persist()
            return "done"

        self.processing = True
        try:
            for person in persons:
                pkey = f"person:{person.get('value')}"
                if pkey in done_keys:
                    continue
                outcome = self._process_person_target(
                    match,
                    person,
                    vrns,
                    reuse_billable_id,
                    matched_vrns,
                )
                reuse_billable_id = None
                if outcome == "pending":
                    history_store.mark_email_reply_held(entry_id)
                    return "pending"
                done_keys.add(pkey)
            for vrn in vrns:
                if vrn in matched_vrns:
                    continue
                vkey = f"vrn:{vrn}"
                if vkey in done_keys:
                    continue
                outcome = self._process_vehicle_target(
                    match,
                    vrn,
                    reuse_billable_id,
                    matched_vrns,
                )
                reuse_billable_id = None
                if outcome == "pending":
                    history_store.mark_email_reply_held(entry_id)
                    return "pending"
                done_keys.add(vkey)
            if entry_id:
                history_store.refresh_email_reply_status(entry_id)
            self._mark_processed(entry_id)
            self._persist()
            return "done"
        finally:
            self.processing = False

    def _run_cycle(self):
        if not self._baseline_ready:
            baseline = self._initial_baseline()
            if baseline is None:
                self._stop.set()
                return
            with self._lock:
                self.config["last_received_ts"] = baseline
            self._persist()
            self._baseline_ready = True

        if self._stop.is_set():
            return

        # Leaving the catch-up baseline behind means the ordinary scan loop
        # is now running. Do not leave the UI stuck on "checking catch-up".
        if self.status in ("starting", "scanning_catchup", "error"):
            self.status = "running"

        # Keep the login fresh even before an email arrives, so the next
        # request is not blocked on a manual login.
        if self._token_valid():
            if self.status in ("starting", "awaiting_login"):
                self.status = "running"
        else:
            self.status = "awaiting_login"
            self._ensure_login()
            if self._stop.is_set():
                return

        scan_start = _now()
        now = _now()
        with self._lock:
            deep_scan = self._deep_scan_once
            self._deep_scan_once = False
            if not deep_scan and now - self._last_deep_scan >= DEEP_SCAN_INTERVAL_SECONDS:
                deep_scan = True
            if deep_scan:
                self._last_deep_scan = now
            until_ts = self._force_until
            self._force_until = None
            watermark = self.config.get("last_received_ts") or scan_start
        try:
            watermark = float(watermark)
        except (TypeError, ValueError):
            watermark = scan_start
        lookback = DEEP_SCAN_LOOKBACK_SECONDS if deep_scan else SCAN_LOOKBACK_SECONDS
        scan_since = (
            max(0.0, watermark)
            if until_ts is not None
            else max(0.0, watermark - lookback)
        )
        scan_ok = True
        try:
            matches = scan_emails(
                scan_since,
                self.config,
                ignore_processed=self._ignore_processed_once,
                until_ts=until_ts,
            )
        except Exception as exc:
            scan_ok = False
            self.last_scan_ok = False
            message = str(exc) or exc.__class__.__name__
            self.last_error = message
            self.status = "error"
            if getattr(self, "_last_scan_error", None) != message:
                self._log(message)
                self._last_scan_error = message
            matches = []
        else:
            self.last_scan_ok = True
            self._last_scan_error = None
            if self.status == "error":
                self.status = "running"
            if not (self.config.get("pending_retries") or {}):
                self.last_error = None
        self.last_scan = _format_time(_now())
        if deep_scan and scan_ok and not matches:
            self._log("Scan complete. No new mail.")

        all_done = True
        for match in matches:
            if self._stop.is_set():
                all_done = False
                break
            outcome = self._process_match(match)
            if outcome == "done":
                history_store.upsert_checked_email(match)
            elif outcome == "pending":
                all_done = False
            elif outcome == "stop":
                all_done = False
                break

        self._ignore_processed_once = False

        if scan_ok:
            with self._lock:
                if all_done:
                    target = min(scan_start, until_ts) if until_ts is not None else scan_start
                else:
                    floor = self._pending_floor()
                    target = min(scan_start, floor - 1) if floor else scan_start
                self.config["last_received_ts"] = target
            self._persist()

        poll = max(10, int(self.config.get("poll_seconds", 10)))
        for _ in range(poll):
            if (
                self._stop.is_set()
                or self._scan_now.is_set()
                or self._manual_event.is_set()
            ):
                break
            self._stop.wait(1)
        self._scan_now.clear()

    def _thread_main(self):
        self.status = "running"
        self._log("Email monitor started.")
        try:
            while not self._stop.is_set():
                try:
                    if self._manual_event.is_set() and self._manual_queue:
                        self._run_manual_cycle()
                    else:
                        self._run_cycle()
                except Exception as exc:
                    self.status = "error"
                    self.last_scan_ok = False
                    self.last_error = str(exc) or exc.__class__.__name__
                    self._log(f"Monitor error: {self.last_error}")
                    self._persist()
                    self._stop.wait(30)
        finally:
            if self.status != "error":
                self.status = "stopped"
            self._persist()


MONITOR = EmailMonitor()
