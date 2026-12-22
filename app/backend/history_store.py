#!/usr/bin/env python3
"""Local SQLite history for GEARS searches."""

import json
import sqlite3
from datetime import datetime, timedelta

from gears_token import DATA_DIR

DB_FILE = DATA_DIR / "history.db"
MAX_ROWS = 200


def _connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_FILE, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with _connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS searches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nric TEXT NOT NULL,
                search_type TEXT,
                identifier_type TEXT,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                status TEXT NOT NULL,
                billable_action_id TEXT,
                result_json TEXT,
                error TEXT,
                source TEXT,
                email_subject TEXT,
                email_received TEXT
            )
            """
        )
        columns = [
            row[1]
            for row in connection.execute("PRAGMA table_info(searches)")
        ]
        for name in (
            "search_type",
            "identifier_type",
            "source",
            "email_subject",
            "email_received",
            "email_entry_id",
        ):
            if name not in columns:
                connection.execute(
                    f"ALTER TABLE searches ADD COLUMN {name} TEXT"
                )
        if "manual_complete" not in columns:
            connection.execute(
                "ALTER TABLE searches ADD COLUMN manual_complete INTEGER NOT NULL DEFAULT 0"
            )
        if "dismissed" not in columns:
            connection.execute(
                "ALTER TABLE searches ADD COLUMN dismissed INTEGER NOT NULL DEFAULT 0"
            )
        connection.execute(
            "UPDATE searches SET dismissed = 0 WHERE manual_complete = 1"
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS email_replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                search_id INTEGER,
                entry_id TEXT,
                to_address TEXT,
                subject TEXT,
                body TEXT,
                source_subject TEXT,
                source_received TEXT,
                vrn TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                sent_at TEXT,
                error TEXT
            )
            """
        )
        reply_columns = [
            row[1]
            for row in connection.execute("PRAGMA table_info(email_replies)")
        ]
        for name in ("template_id", "template_name"):
            if name not in reply_columns:
                connection.execute(
                    f"ALTER TABLE email_replies ADD COLUMN {name} TEXT"
                )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_email_replies_status
            ON email_replies (status, id)
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS email_reply_searches (
                reply_id INTEGER NOT NULL,
                search_id INTEGER NOT NULL,
                PRIMARY KEY (reply_id, search_id)
            )
            """
        )
        connection.execute(
            """
            INSERT OR IGNORE INTO email_reply_searches (reply_id, search_id)
            SELECT id, search_id FROM email_replies
            WHERE search_id IS NOT NULL
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS checked_emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id TEXT,
                subject TEXT,
                sender TEXT,
                received TEXT,
                received_ts REAL,
                match_json TEXT,
                status TEXT NOT NULL DEFAULT 'checked',
                checked_at TEXT NOT NULL,
                updated_at TEXT,
                sent_at TEXT
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sent_emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                to_address TEXT,
                subject TEXT,
                body TEXT,
                sent_at TEXT NOT NULL,
                checked_email_id INTEGER,
                reply_id INTEGER,
                source TEXT
            )
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_sent_emails_sent_at
            ON sent_emails (sent_at, id)
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS notification_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                title TEXT,
                message TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.commit()


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def add_search(
    identifier,
    search_type,
    status,
    result=None,
    error=None,
    started_at=None,
    identifier_type=None,
    source=None,
    email_subject=None,
    email_received=None,
    email_entry_id=None,
):
    started_at = started_at or _now()
    finished_at = _now()
    billable_action_id = None
    result_json = None
    if result:
        billable_action_id = result.get("billableActionID")
        identifier_type = identifier_type or result.get("identifier_type")
        result_json = json.dumps(result, ensure_ascii=False)

    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO searches
                (nric, search_type, identifier_type, started_at, finished_at,
                 status, billable_action_id, result_json, error,
                 source, email_subject, email_received, email_entry_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                identifier,
                search_type,
                identifier_type,
                started_at,
                finished_at,
                status,
                str(billable_action_id)
                if billable_action_id is not None
                else None,
                result_json,
                error,
                source,
                email_subject,
                email_received,
                email_entry_id,
            ),
        )
        connection.commit()
        row_id = cursor.lastrowid
        connection.execute(
            """
            DELETE FROM searches
            WHERE id NOT IN (
                SELECT id FROM searches ORDER BY id DESC LIMIT ?
            )
            """,
            (MAX_ROWS,),
        )
        connection.commit()
    return row_id


def list_searches(limit=100):
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT id, nric, search_type, identifier_type, started_at,
                   finished_at, status, billable_action_id, error,
                   source, email_subject, email_received, result_json,
                   manual_complete, dismissed
            FROM searches
            ORDER BY id DESC
            LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
    rows = [dict(row) for row in rows]
    parsed = {row["id"]: _parse_result(row) for row in rows}
    previous_by_id = _previous_ncd_by_id(rows, parsed)

    items = []
    for data in rows:
        result, summary = parsed[data["id"]]
        reasons = _review_reasons(
            data,
            summary,
            previous_by_id.get(data["id"]),
            _fallback_vrn(data, result),
        )
        data["manual_complete"] = bool(data.get("manual_complete"))
        data["dismissed"] = bool(data.get("dismissed"))
        is_email = (data.get("source") or "manual") == "email"
        data["issues"] = reasons
        data["needs_review"] = (
            is_email
            and bool(reasons)
            and not (data["manual_complete"] or data["dismissed"])
        )
        data["review_reason"] = reasons[0]["text"] if reasons else None
        data.pop("result_json", None)
        items.append(data)
    return items


def get_search(row_id):
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM searches WHERE id = ?", (row_id,)
        ).fetchone()
    if not row:
        return None
    data = dict(row)
    if data.get("result_json"):
        try:
            data["result"] = json.loads(data["result_json"])
        except ValueError:
            data["result"] = None
    data.pop("result_json", None)
    result = data.get("result")
    if isinstance(result, dict) and result.get("responses"):
        try:
            import gears_core

            result, changed = gears_core.enrich_stored_result(result)
            if changed:
                with _connect() as connection:
                    connection.execute(
                        "UPDATE searches SET result_json = ? WHERE id = ?",
                        (json.dumps(result, ensure_ascii=False), row_id),
                    )
                    connection.commit()
                data["result"] = result
            result["summary"] = gears_core.build_summary(
                result.get("search_type") or data.get("search_type") or "person",
                result.get("responses") or [],
                result.get("input") or data.get("nric") or "",
                result.get("identifier_type")
                or data.get("identifier_type")
                or "",
                focus_vrn=result.get("focus_vrn"),
            )
        except Exception:
            pass
    data["issues"] = review_reasons_for_search(row_id)
    return data


def review_reasons_for_search(row_id):
    """Review reasons for one stored search, including NCD history."""
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT id, nric, search_type, identifier_type, status, source,
                   error, result_json, manual_complete, dismissed
            FROM searches
            ORDER BY id DESC
            """
        ).fetchall()
    rows = [dict(row) for row in rows]
    parsed = {row["id"]: _parse_result(row) for row in rows}
    previous_by_id = _previous_ncd_by_id(rows, parsed)
    for row in rows:
        if row["id"] != row_id:
            continue
        result, summary = parsed[row_id]
        return _review_reasons(
            row,
            summary,
            previous_by_id.get(row_id),
            _fallback_vrn(row, result),
        )
    return []


def _reply_search_ids(connection, reply_id, fallback_search_id=None):
    rows = connection.execute(
        """
        SELECT search_id FROM email_reply_searches
        WHERE reply_id = ? ORDER BY rowid
        """,
        (reply_id,),
    ).fetchall()
    ids = [int(row[0]) for row in rows if row[0] is not None]
    if not ids and fallback_search_id is not None:
        ids = [int(fallback_search_id)]
    return ids


def _replies_linked_to_search(connection, row_id):
    found = {}
    rows = connection.execute(
        """
        SELECT r.id, r.status, r.search_id
        FROM email_replies r
        JOIN email_reply_searches l ON l.reply_id = r.id
        WHERE l.search_id = ?
        """,
        (row_id,),
    ).fetchall()
    for row in rows:
        found[row["id"]] = row
    rows = connection.execute(
        "SELECT id, status, search_id FROM email_replies WHERE search_id = ?",
        (row_id,),
    ).fetchall()
    for row in rows:
        found.setdefault(row["id"], row)
    results = []
    for reply_id, row in found.items():
        results.append(
            {
                "id": reply_id,
                "status": row["status"],
                "search_id": row["search_id"],
                "search_ids": _reply_search_ids(
                    connection, reply_id, row["search_id"]
                ),
            }
        )
    return results


def search_needs_review(search_id):
    """True when this stored search still needs a review decision."""
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT source, manual_complete, dismissed
            FROM searches WHERE id = ?
            """,
            (search_id,),
        ).fetchone()
    if not row:
        return False
    if (row["source"] or "manual") != "email":
        return False
    if row["manual_complete"] or row["dismissed"]:
        return False
    return bool(review_reasons_for_search(search_id))


def _reply_status_for_searches(search_ids):
    ids = [int(item) for item in search_ids if item is not None]
    if not ids:
        return None
    placeholders = ",".join("?" for _ in ids)
    with _connect() as connection:
        rows = connection.execute(
            f"SELECT id, dismissed FROM searches WHERE id IN ({placeholders})",
            ids,
        ).fetchall()
    existing = {row["id"]: row for row in rows}
    if not existing:
        return None
    if any(existing[search_id]["dismissed"] for search_id in existing):
        return "dismissed"
    if any(search_needs_review(search_id) for search_id in existing):
        return "held"
    return "pending"


def _set_reply_status(reply_id, status):
    with _connect() as connection:
        if status is None:
            connection.execute(
                "DELETE FROM email_replies WHERE id = ?", (reply_id,)
            )
        else:
            connection.execute(
                "UPDATE email_replies SET status = ? WHERE id = ?",
                (status, reply_id),
            )
        connection.commit()


def refresh_email_reply_status(entry_id):
    """Recompute held/pending for the open reply of one source email."""
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT id, status, search_id FROM email_replies
            WHERE entry_id = ? AND status IN ('pending', 'held')
            ORDER BY id DESC LIMIT 1
            """,
            (entry_id,),
        ).fetchone()
        if not row:
            return None
        search_ids = _reply_search_ids(connection, row["id"], row["search_id"])
    status = _reply_status_for_searches(search_ids)
    _set_reply_status(row["id"], status)
    return status


def mark_email_reply_held(entry_id):
    """Keep a partially processed email's reply out of Mailing."""
    with _connect() as connection:
        connection.execute(
            """
            UPDATE email_replies SET status = 'held'
            WHERE entry_id = ? AND status = 'pending'
            """,
            (entry_id,),
        )
        connection.commit()


def delete_search(row_id):
    with _connect() as connection:
        cursor = connection.execute(
            "DELETE FROM searches WHERE id = ?", (row_id,)
        )
        linked = _replies_linked_to_search(connection, row_id)
        remaining = []
        for reply in linked:
            connection.execute(
                """
                DELETE FROM email_reply_searches
                WHERE reply_id = ? AND search_id = ?
                """,
                (reply["id"], row_id),
            )
            ids = _reply_search_ids(
                connection, reply["id"], reply["search_id"]
            )
            ids = [item for item in ids if item != int(row_id)]
            if not ids:
                connection.execute(
                    "DELETE FROM email_replies WHERE id = ?", (reply["id"],)
                )
                continue
            connection.execute(
                """
                UPDATE email_replies SET search_id = ?
                WHERE id = ? AND search_id = ?
                """,
                (ids[0], reply["id"], row_id),
            )
            if reply["status"] in ("pending", "held"):
                remaining.append((reply["id"], ids))
        connection.commit()
    for reply_id, ids in remaining:
        _set_reply_status(reply_id, _reply_status_for_searches(ids))
    return cursor.rowcount > 0


def complete_search(row_id):
    with _connect() as connection:
        cursor = connection.execute(
            "UPDATE searches SET manual_complete = 1, dismissed = 0 WHERE id = ?",
            (row_id,),
        )
        linked = _replies_linked_to_search(connection, row_id)
        connection.commit()
    for reply in linked:
        if reply["status"] != "held":
            continue
        status = _reply_status_for_searches(reply["search_ids"])
        _set_reply_status(reply["id"], status)
    return cursor.rowcount > 0


def dismiss_search(row_id):
    with _connect() as connection:
        cursor = connection.execute(
            "UPDATE searches SET dismissed = 1, manual_complete = 0 WHERE id = ?",
            (row_id,),
        )
        linked = _replies_linked_to_search(connection, row_id)
        for reply in linked:
            if reply["status"] in ("held", "pending"):
                connection.execute(
                    """
                    UPDATE email_replies SET status = 'dismissed'
                    WHERE id = ?
                    """,
                    (reply["id"],),
                )
        connection.commit()
    return cursor.rowcount > 0


def clear_searches():
    with _connect() as connection:
        connection.execute("DELETE FROM searches")
        connection.execute("DELETE FROM email_replies")
        connection.execute("DELETE FROM email_reply_searches")
        connection.execute("DELETE FROM checked_emails")
        connection.execute("DELETE FROM sent_emails")
        connection.commit()


def count_searches():
    with _connect() as connection:
        row = connection.execute("SELECT COUNT(*) FROM searches").fetchone()
    return int(row[0]) if row else 0


# ---------------------------------------------------------------------------
# Pending email replies
# ---------------------------------------------------------------------------


def get_open_email_reply(entry_id):
    """Return the pending/held reply for a source email, with its links."""
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT * FROM email_replies
            WHERE entry_id = ? AND status IN ('pending', 'held')
            ORDER BY id DESC LIMIT 1
            """,
            (entry_id,),
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        data["search_ids"] = _reply_search_ids(
            connection, row["id"], row["search_id"]
        )
    return data


def upsert_email_reply(
    entry_id,
    to_address,
    subject,
    body,
    search_ids=None,
    primary_search_id=None,
    source_subject=None,
    source_received=None,
    vrn=None,
    status="pending",
    template_id=None,
    template_name=None,
):
    """Create or update the single reply for a source email.

    A source email can produce several checks, so every search id is linked
    to the same reply and the body covers all of them.
    """
    ids = []
    for value in search_ids or []:
        if value is None:
            continue
        value = int(value)
        if value not in ids:
            ids.append(value)
    primary = (
        primary_search_id
        if primary_search_id is not None
        else (ids[0] if ids else None)
    )
    now = _now()
    with _connect() as connection:
        existing = None
        if entry_id:
            existing = connection.execute(
                """
                SELECT id FROM email_replies
                WHERE entry_id = ? AND status IN ('pending', 'held')
                ORDER BY id DESC LIMIT 1
                """,
                (entry_id,),
            ).fetchone()
        if existing:
            reply_id = existing["id"]
            connection.execute(
                """
                UPDATE email_replies
                SET search_id = ?, to_address = ?, subject = ?, body = ?,
                    source_subject = ?, source_received = ?, vrn = ?,
                    status = ?, error = NULL, template_id = ?,
                    template_name = ?
                WHERE id = ?
                """,
                (
                    primary,
                    to_address,
                    subject,
                    body,
                    source_subject,
                    source_received,
                    vrn,
                    status,
                    template_id,
                    template_name,
                    reply_id,
                ),
            )
            connection.execute(
                "DELETE FROM email_reply_searches WHERE reply_id = ?",
                (reply_id,),
            )
        else:
            cursor = connection.execute(
                """
                INSERT INTO email_replies
                    (search_id, entry_id, to_address, subject, body,
                     source_subject, source_received, vrn, status,
                     created_at, template_id, template_name)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    primary,
                    entry_id,
                    to_address,
                    subject,
                    body,
                    source_subject,
                    source_received,
                    vrn,
                    status,
                    now,
                    template_id,
                    template_name,
                ),
            )
            reply_id = cursor.lastrowid
        for search_id in ids:
            connection.execute(
                """
                INSERT OR IGNORE INTO email_reply_searches
                    (reply_id, search_id)
                VALUES (?, ?)
                """,
                (reply_id, search_id),
            )
        connection.commit()
        return reply_id


def add_email_reply(
    entry_id,
    to_address,
    subject,
    body,
    search_id=None,
    source_subject=None,
    source_received=None,
    vrn=None,
    status="pending",
):
    return upsert_email_reply(
        entry_id=entry_id,
        to_address=to_address,
        subject=subject,
        body=body,
        search_ids=[search_id] if search_id is not None else [],
        primary_search_id=search_id,
        source_subject=source_subject,
        source_received=source_received,
        vrn=vrn,
        status=status,
    )


def list_email_replies(status="pending", limit=50):
    with _connect() as connection:
        if status in ("pending", "sent", "dismissed", "error"):
            rows = connection.execute(
                """
                SELECT * FROM email_replies
                WHERE status = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (status, max(1, int(limit))),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM email_replies ORDER BY id DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
    return [dict(row) for row in rows]


def get_email_reply(reply_id):
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM email_replies WHERE id = ?", (reply_id,)
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        data["search_ids"] = _reply_search_ids(
            connection, row["id"], row["search_id"]
        )
    return data


def get_email_reply_search_ids(reply_id):
    with _connect() as connection:
        row = connection.execute(
            "SELECT id, search_id FROM email_replies WHERE id = ?", (reply_id,)
        ).fetchone()
        if not row:
            return []
        return _reply_search_ids(connection, row["id"], row["search_id"])


def update_email_reply(
    reply_id, body=None, template_id=None, template_name=None, vrn=None
):
    fields = []
    values = []
    if body is not None:
        fields.append("body = ?")
        values.append(body)
    if template_id is not None:
        fields.append("template_id = ?")
        values.append(template_id)
    if template_name is not None:
        fields.append("template_name = ?")
        values.append(template_name)
    if vrn is not None:
        fields.append("vrn = ?")
        values.append(vrn)
    if not fields:
        return get_email_reply(reply_id)
    values.append(reply_id)
    with _connect() as connection:
        connection.execute(
            f"UPDATE email_replies SET {', '.join(fields)} WHERE id = ?",
            values,
        )
        connection.commit()
    return get_email_reply(reply_id)


def mark_email_reply_sent(reply_id):
    with _connect() as connection:
        cursor = connection.execute(
            """
            UPDATE email_replies
            SET status = 'sent', sent_at = ?, error = NULL
            WHERE id = ?
            """,
            (_now(), reply_id),
        )
        connection.commit()
    return cursor.rowcount > 0


def mark_email_reply_error(reply_id, message):
    with _connect() as connection:
        cursor = connection.execute(
            "UPDATE email_replies SET error = ? WHERE id = ?",
            (str(message or "")[:1000], reply_id),
        )
        connection.commit()
    return cursor.rowcount > 0


def dismiss_email_reply(reply_id):
    with _connect() as connection:
        cursor = connection.execute(
            """
            UPDATE email_replies
            SET status = 'dismissed', error = NULL
            WHERE id = ?
            """,
            (reply_id,),
        )
        connection.commit()
    return cursor.rowcount > 0


def count_pending_replies():
    with _connect() as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM email_replies WHERE status = 'pending'"
        ).fetchone()
    return int(row[0]) if row else 0


# ---------------------------------------------------------------------------
# Review helpers
# ---------------------------------------------------------------------------


def _summary_fields(summary):
    fields = {}
    for field in (summary or {}).get("fields") or []:
        if isinstance(field, dict):
            fields[str(field.get("label") or "")] = str(
                field.get("value") or ""
            ).strip()
    return fields


def _parse_result(row):
    raw = row.get("result_json")
    if not raw:
        return {}, {}
    try:
        result = json.loads(raw)
    except ValueError:
        return {}, {}
    if not isinstance(result, dict):
        return {}, {}
    summary = result.get("summary") or {}
    if result.get("responses"):
        try:
            import gears_core

            summary = gears_core.build_summary(
                result.get("search_type")
                or row.get("search_type")
                or "person",
                result.get("responses") or [],
                result.get("input") or row.get("nric") or "",
                result.get("identifier_type")
                or row.get("identifier_type")
                or "",
                focus_vrn=result.get("focus_vrn"),
            )
        except Exception:
            pass
    return result, summary


def _to_float(value):
    text = (
        str(value or "")
        .replace("$", "")
        .replace(",", "")
        .replace("%", "")
        .strip()
    )
    if text in ("", "-"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _norm_vrn(value):
    return str(value or "").strip().upper().replace(" ", "")


def _vehicle_ncds(summary, fallback_vrn=None):
    fields = _summary_fields(summary)
    groups = summary.get("vehicle_groups") or []
    vehicles = []
    if "Current NCD" in fields:
        vehicles.append(
            {
                "vrn": fields.get("VRN") or fallback_vrn or "-",
                "label": fields.get("Vehicle")
                or fields.get("VRN")
                or fallback_vrn
                or "Vehicle",
                "current": fields.get("Current NCD") or "-",
                "renewal": fields.get("Renewal NCD") or "-",
                "insurer": fields.get("Current Insurer") or "-",
                "protection": fields.get("NCD Protection") or "-",
            }
        )
    for group in groups:
        group_type = group.get("type") or "Vehicle"
        for vehicle in group.get("vehicles") or []:
            vehicles.append(
                {
                    "vrn": vehicle.get("vrn") or "-",
                    "label": f"{group_type} {vehicle.get('vrn') or ''}".strip(),
                    "current": vehicle.get("currentNcd") or "-",
                    "renewal": vehicle.get("renewalNcd") or "-",
                    "insurer": vehicle.get("insurer") or "-",
                    "protection": vehicle.get("protection") or "-",
                }
            )
    return vehicles


def _fallback_vrn(row, result):
    if row.get("search_type") == "vehicle" or (
        isinstance(result, dict) and result.get("search_type") == "vehicle"
    ):
        return row.get("nric")
    return None


def _previous_ncd_by_id(rows, parsed):
    previous = {}
    last = {}
    for row in reversed(rows):
        row_id = row["id"]
        result, summary = parsed[row_id]
        previous[row_id] = dict(last)
        for vehicle in _vehicle_ncds(
            summary, _fallback_vrn(row, result)
        ):
            vrn = _norm_vrn(vehicle.get("vrn"))
            current = _to_float(vehicle.get("current"))
            if vrn and vrn != "-" and current is not None:
                last[vrn] = current
    return previous


def _review_reasons(
    row, summary, previous_ncd=None, fallback_vrn=None
):
    reasons = []

    def add(kind, text):
        text = str(text or "").strip()
        if text and not any(item["text"] == text for item in reasons):
            reasons.append({"kind": kind, "text": text})

    if row.get("status") != "success":
        add("error", (row.get("error") or "Check failed")[:300])
        return reasons
    if not row.get("result_json"):
        add("missing", "No stored result was saved.")
        return reasons
    if not summary:
        add("missing", "The GEARS result was empty.")
        return reasons

    fields = _summary_fields(summary)
    groups = summary.get("vehicle_groups") or []
    focused = (
        "VRN" in fields
        or "Vehicle" in fields
        or str(summary.get("title") or "").startswith("Vehicle")
    )

    if fields.get("Result"):
        add("missing", fields["Result"])
    if fields.get("Name") == "-":
        add("missing", "Person name was not returned.")
    if "Current NCD" in fields and fields.get("Current NCD") in ("", "-"):
        add("missing", "No NCD record was returned.")
    if "Name" in fields and not groups and not focused:
        add("missing", "No owned vehicles were returned.")

    vehicles = _vehicle_ncds(summary, fallback_vrn)
    if groups:
        missing = [
            vehicle["vrn"]
            for vehicle in vehicles
            if _to_float(vehicle.get("current")) is None
        ]
        if missing:
            add(
                "missing",
                "No NCD record for "
                + ", ".join(missing)
                + ".",
            )

    for vehicle in vehicles:
        vrn = vehicle.get("vrn") or "vehicle"
        current = _to_float(vehicle.get("current"))
        renewal = _to_float(vehicle.get("renewal"))
        if current is not None and previous_ncd:
            previous = _to_float(previous_ncd.get(_norm_vrn(vrn)))
            if previous is not None and current < previous:
                add(
                    "ncd",
                    f"NCD decreased from {previous:g}% to {current:g}% "
                    f"for {vrn} since the previous check.",
                )
        if (
            current is not None
            and renewal is not None
            and renewal < current
        ):
            add(
                "ncd",
                f"Renewal NCD ({renewal:g}%) is lower than current "
                f"NCD ({current:g}%) for {vrn}.",
            )

    accidents = _to_float(fields.get("No. of accidents past 3 years"))
    if accidents is not None and accidents > 0:
        add(
            "claims",
            f"{int(accidents)} accident"
            f"{'' if int(accidents) == 1 else 's'} in the past 3 years.",
        )
    claim_amount = _to_float(
        fields.get("Claim amount past 3 years")
        or fields.get("Total claim amount past 3 years")
    )
    if claim_amount is not None and claim_amount > 0:
        add(
            "claims",
            f"Claims totaling ${claim_amount:,.2f} in the past 3 years.",
        )

    if not fields and not groups:
        add("missing", "The GEARS result was empty.")
    return reasons


def _review_context(summary):
    fields = _summary_fields(summary)
    context = []
    for label in (
        "Name",
        "Identifier",
        "Type",
        "VRN",
        "Vehicle",
        "Vehicle type",
        "Current Insurer",
        "Current NCD",
        "Renewal NCD",
        "NCD Protection",
        "Claim types",
        "No. of accidents past 3 years",
        "Total claim amount past 3 years",
        "Claim amount past 3 years",
    ):
        value = fields.get(label)
        if value and value != "-":
            context.append({"label": label, "value": value})
    return context


def _review_vehicles(
    summary, previous_ncd=None, fallback_vrn=None
):
    vehicles = []
    for vehicle in _vehicle_ncds(summary, fallback_vrn):
        vrn = vehicle.get("vrn") or "-"
        current = _to_float(vehicle.get("current"))
        renewal = _to_float(vehicle.get("renewal"))
        attention = current is None or (
            renewal is not None
            and current is not None
            and renewal < current
        )
        if previous_ncd and current is not None:
            previous = _to_float(
                previous_ncd.get(_norm_vrn(vrn))
            )
            if previous is not None and current < previous:
                attention = True
        vehicles.append(
            {
                "vrn": vrn,
                "type": vehicle.get("label") or "-",
                "insurer": vehicle.get("insurer") or "-",
                "currentNcd": vehicle.get("current") or "-",
                "renewalNcd": vehicle.get("renewal") or "-",
                "protection": vehicle.get("protection") or "-",
                "attention": attention,
            }
        )
    return vehicles


def stats():
    """Dashboard-friendly counts and structured review items."""
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT id, nric, search_type, identifier_type, started_at,
                   finished_at, status, source, email_subject, error,
                   result_json, manual_complete, dismissed
            FROM searches
            ORDER BY id DESC
            """
        ).fetchall()

    rows = [dict(row) for row in rows]
    parsed = {row["id"]: _parse_result(row) for row in rows}

    # Previous NCD per VRN, from older rows to newer rows.
    previous_by_id = _previous_ncd_by_id(rows, parsed)

    today = datetime.now().strftime("%Y-%m-%d")
    total = len(rows)
    success = errors = checked = needs_review = 0
    today_total = today_success = email_total = manual_total = 0
    last_success = None
    review_items = []
    recent = []
    now = datetime.now().astimezone()
    hourly = [0] * 24

    for row in rows:
        row_id = row["id"]
        result, summary = parsed[row_id]
        fallback_vrn = _fallback_vrn(row, result)
        manual_complete = bool(row.get("manual_complete"))
        dismissed = bool(row.get("dismissed"))
        reasons = (
            []
            if manual_complete or dismissed
            else _review_reasons(
                row,
                summary,
                previous_by_id.get(row_id),
                fallback_vrn,
            )
        )
        started = str(row.get("started_at") or "")
        time_value = row.get("finished_at") or started
        is_email = row.get("source") == "email"

        if row.get("status") == "success":
            success += 1
            if is_email and reasons:
                needs_review += 1
            else:
                checked += 1
        else:
            errors += 1
            if is_email and not (manual_complete or dismissed):
                needs_review += 1

        if started.startswith(today):
            today_total += 1
            if row.get("status") == "success":
                today_success += 1

        if is_email:
            email_total += 1
        else:
            manual_total += 1

        if row.get("status") == "success" and last_success is None:
            last_success = time_value

        if row.get("source") == "email":
            try:
                moment = datetime.fromisoformat(str(started))
                if moment.tzinfo is None:
                    moment = moment.astimezone()
                age = (now - moment).total_seconds()
                if 0 <= age < 24 * 3600:
                    hourly[23 - int(age // 3600)] += 1
            except (TypeError, ValueError):
                pass

        if is_email and reasons and len(review_items) < 20:
            vehicles = _review_vehicles(
                summary,
                previous_by_id.get(row_id),
                fallback_vrn,
            )
            for vehicle in vehicles:
                if vehicle["vrn"] in ("-", "") and row.get("nric"):
                    vehicle["vrn"] = row["nric"]
            fields = _summary_fields(summary)
            identifier_type = row.get("identifier_type") or fields.get(
                "Type"
            )
            if not identifier_type and (
                row.get("search_type") == "vehicle"
                or (result or {}).get("search_type") == "vehicle"
            ):
                identifier_type = "VRN"
            review_items.append(
                {
                    "id": row_id,
                    "nric": row.get("nric"),
                    "identifier_type": identifier_type,
                    "time": time_value,
                    "source": row.get("source") or "manual",
                    "email_subject": row.get("email_subject"),
                    "status": row.get("status"),
                    "reason": reasons[0]["text"],
                    "reasons": reasons,
                    "severity": reasons[0]["kind"],
                    "context": _review_context(summary),
                    "vehicles": vehicles,
                    "summary_title": (summary or {}).get("title") or "",
                }
            )

        if len(recent) < 8:
            recent.append(
                {
                    "id": row_id,
                    "nric": row.get("nric"),
                    "identifier_type": row.get("identifier_type"),
                    "time": time_value,
                    "status": row.get("status"),
                    "source": row.get("source") or "manual",
                    "email_subject": row.get("email_subject"),
                    "needs_review": is_email and bool(reasons),
                    "review_reason": reasons[0]["text"]
                    if reasons
                    else None,
                    "issues": reasons,
                    "manual_complete": manual_complete,
                    "dismissed": dismissed,
                }
            )

    return {
        "total": total,
        "success": success,
        "errors": errors,
        "checked": checked,
        "needs_review": needs_review,
        "today_total": today_total,
        "today_success": today_success,
        "email_total": email_total,
        "manual_total": manual_total,
        "last_success": last_success,
        "review_items": review_items,
        "review_total": needs_review,
        "recent": recent,
        "automation_hourly": [
            {
                "hour": (now - timedelta(hours=23 - index)).strftime("%H"),
                "count": count,
            }
            for index, count in enumerate(hourly)
        ],
    }

# ---------------------------------------------------------------------------
# Checked emails and notification events
# ---------------------------------------------------------------------------


def upsert_checked_email(match, status=None, reset_status=False):
    entry_id = str((match or {}).get("entry_id") or "").strip() or None
    now = _now()
    subject = str((match or {}).get("subject") or "")
    sender = str((match or {}).get("from") or "")
    received = str((match or {}).get("received") or "")
    received_ts = (match or {}).get("received_ts")
    try:
        received_ts = float(received_ts) if received_ts is not None else None
    except (TypeError, ValueError):
        received_ts = None
    try:
        match_json = json.dumps(match or {}, ensure_ascii=False)
    except (TypeError, ValueError):
        match_json = "{}"
    with _connect() as connection:
        existing = None
        if entry_id:
            existing = connection.execute(
                """
                SELECT id, status FROM checked_emails
                WHERE entry_id = ? ORDER BY id DESC LIMIT 1
                """,
                (entry_id,),
            ).fetchone()
        if existing:
            row_id = existing["id"]
            new_status = existing["status"]
            if status is not None and (
                reset_status
                or existing["status"] not in ("sent", "completed", "dismissed")
            ):
                new_status = status
            connection.execute(
                """
                UPDATE checked_emails
                SET subject = ?, sender = ?, received = ?, received_ts = ?,
                    match_json = ?, status = ?, checked_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    subject,
                    sender,
                    received,
                    received_ts,
                    match_json,
                    new_status,
                    now,
                    now,
                    row_id,
                ),
            )
        else:
            cursor = connection.execute(
                """
                INSERT INTO checked_emails
                    (entry_id, subject, sender, received, received_ts,
                     match_json, status, checked_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry_id,
                    subject,
                    sender,
                    received,
                    received_ts,
                    match_json,
                    status or "checked",
                    now,
                    now,
                ),
            )
            row_id = cursor.lastrowid
        connection.commit()
    return row_id


def _checked_email_row(row):
    data = dict(row)
    try:
        data["match"] = json.loads(data.get("match_json") or "{}")
    except ValueError:
        data["match"] = {}
    data.pop("match_json", None)
    return data


def list_checked_emails(limit=200):
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT * FROM checked_emails
            ORDER BY checked_at DESC, id DESC LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
    return [_checked_email_row(row) for row in rows]


def get_checked_email(row_id):
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM checked_emails WHERE id = ?", (row_id,)
        ).fetchone()
    return _checked_email_row(row) if row else None


def delete_checked_email(row_id):
    with _connect() as connection:
        cursor = connection.execute(
            "DELETE FROM checked_emails WHERE id = ?", (row_id,)
        )
        connection.commit()
    return cursor.rowcount > 0


def delete_sent_email(row_id):
    with _connect() as connection:
        cursor = connection.execute(
            "DELETE FROM sent_emails WHERE id = ?", (row_id,)
        )
        connection.commit()
    return cursor.rowcount > 0


def update_checked_email_status(row_id, status):
    now = _now()
    sent_at = now if status == "sent" else None
    with _connect() as connection:
        if sent_at:
            cursor = connection.execute(
                """
                UPDATE checked_emails
                SET status = ?, updated_at = ?, sent_at = ?
                WHERE id = ?
                """,
                (status, now, sent_at, row_id),
            )
        else:
            cursor = connection.execute(
                """
                UPDATE checked_emails
                SET status = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, now, row_id),
            )
        connection.commit()
    return cursor.rowcount > 0


def add_sent_email(
    to_address,
    subject,
    body,
    checked_email_id=None,
    reply_id=None,
    source=None,
):
    """Store an email sent through gearless for History > Emails."""
    now = _now()

    def _optional_int(value):
        if value is None:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO sent_emails
                (to_address, subject, body, sent_at,
                 checked_email_id, reply_id, source)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(to_address or "").strip(),
                str(subject or ""),
                str(body or ""),
                now,
                _optional_int(checked_email_id),
                _optional_int(reply_id),
                str(source or "").strip() or None,
            ),
        )
        row_id = cursor.lastrowid
        connection.commit()
    return get_sent_email(row_id)


def get_sent_email(row_id):
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM sent_emails WHERE id = ?", (row_id,)
        ).fetchone()
    return dict(row) if row else None


def list_sent_emails(limit=200):
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT * FROM sent_emails
            ORDER BY sent_at DESC, id DESC LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
    return [dict(row) for row in rows]


def get_checked_email_id_by_entry_id(entry_id):
    entry_id = str(entry_id or "").strip()
    if not entry_id:
        return None
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT id FROM checked_emails
            WHERE entry_id = ? ORDER BY id DESC LIMIT 1
            """,
            (entry_id,),
        ).fetchone()
    return int(row["id"]) if row else None


def update_email_entry_id(old_entry_id, new_entry_id):
    """Keep history links working when Outlook changes an EntryID on move."""
    old = str(old_entry_id or "").strip()
    new = str(new_entry_id or "").strip()
    if not old or not new or old == new:
        return False
    with _connect() as connection:
        rows = connection.execute(
            "SELECT id, match_json FROM checked_emails WHERE entry_id = ?",
            (old,),
        ).fetchall()
        for row in rows:
            try:
                match = json.loads(row["match_json"] or "{}")
            except ValueError:
                match = {}
            if isinstance(match, dict):
                if not match.get("entry_id") or match.get("entry_id") == old:
                    match["entry_id"] = new
                if match.get("id") == old:
                    match["id"] = new
                try:
                    match_json = json.dumps(match, ensure_ascii=False)
                except (TypeError, ValueError):
                    match_json = row["match_json"]
            else:
                match_json = row["match_json"]
            connection.execute(
                """
                UPDATE checked_emails
                SET entry_id = ?, match_json = ?
                WHERE id = ?
                """,
                (new, match_json, row["id"]),
            )
        connection.execute(
            "UPDATE searches SET email_entry_id = ? WHERE email_entry_id = ?",
            (new, old),
        )
        connection.execute(
            "UPDATE email_replies SET entry_id = ? WHERE entry_id = ?",
            (new, old),
        )
        connection.commit()
    return True


def mark_checked_email_sent(entry_id, subject=None, sender=None):
    entry_id = str(entry_id or "").strip()
    now = _now()
    with _connect() as connection:
        if entry_id:
            cursor = connection.execute(
                """
                UPDATE checked_emails
                SET status = 'sent', updated_at = ?, sent_at = ?
                WHERE entry_id = ?
                """,
                (now, now, entry_id),
            )
        else:
            cursor = connection.execute(
                """
                UPDATE checked_emails
                SET status = 'sent', updated_at = ?, sent_at = ?
                WHERE subject = ? AND sender = ?
                """,
                (now, now, subject or "", sender or ""),
            )
        connection.commit()
    return cursor.rowcount > 0

def get_search_ids_for_email(entry_id):
    entry_id = str(entry_id or "").strip()
    if not entry_id:
        return []
    ids = []
    with _connect() as connection:
        rows = connection.execute(
            "SELECT id FROM searches WHERE email_entry_id = ? ORDER BY id ASC",
            (entry_id,),
        ).fetchall()
        for row in rows:
            if int(row[0]) not in ids:
                ids.append(int(row[0]))
        rows = connection.execute(
            """
            SELECT l.search_id FROM email_reply_searches l
            JOIN email_replies r ON r.id = l.reply_id
            WHERE r.entry_id = ? ORDER BY r.id ASC, l.rowid ASC
            """,
            (entry_id,),
        ).fetchall()
        for row in rows:
            if row[0] is not None and int(row[0]) not in ids:
                ids.append(int(row[0]))
    return ids


def get_latest_email_reply(entry_id):
    entry_id = str(entry_id or "").strip()
    if not entry_id:
        return None
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT * FROM email_replies
            WHERE entry_id = ? ORDER BY id DESC LIMIT 1
            """,
            (entry_id,),
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        data["search_ids"] = _reply_search_ids(
            connection, row["id"], row["search_id"]
        )
    return data

def backfill_stored_results():
    """Refresh stale claim/policy responses for older stored checks."""
    try:
        import gears_core
    except Exception:
        return 0
    try:
        with _connect() as connection:
            rows = connection.execute(
                """
                SELECT id, result_json FROM searches
                WHERE result_json IS NOT NULL ORDER BY id ASC
                """
            ).fetchall()
    except Exception:
        return 0
    updated = 0
    for row in rows:
        try:
            result = json.loads(row["result_json"])
        except Exception:
            continue
        try:
            result, changed = gears_core.enrich_stored_result(result)
        except Exception:
            continue
        if not changed:
            continue
        try:
            with _connect() as connection:
                connection.execute(
                    "UPDATE searches SET result_json = ? WHERE id = ?",
                    (json.dumps(result, ensure_ascii=False), row["id"]),
                )
                connection.commit()
            updated += 1
        except Exception:
            continue
    return updated
