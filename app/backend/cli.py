#!/usr/bin/env python3
"""gearless command line.

Examples:
    python cli.py login --email you@example.com
    python cli.py run
    python cli.py history list --review
    python cli.py history show 12
    python cli.py status

The short forms -login, -start/-a, -status and -history also work, so
``python cli.py -a -start`` is the same as ``python cli.py run``.
"""

from __future__ import annotations

import argparse
import getpass
import json
import re
import sys
import time
from datetime import datetime

import email_monitor
import gears_core
import gears_token
import history_store

VERSION = "0.1"

MONITOR = email_monitor.MONITOR


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _now_text():
    return datetime.now().strftime("%H:%M:%S")


def _fail(message, code=1):
    print(f"error: {message}", file=sys.stderr)
    return code


def _identifier_type(item):
    value = item.get("identifier_type")
    if value:
        return value
    try:
        info = gears_core.classify_identifier(str(item.get("nric") or ""))
        return info.get("identifier_type") or "-"
    except Exception:
        return "-"


def _format_time(value):
    """Format an ISO timestamp in the local timezone."""
    if not value:
        return "-"
    try:
        parsed = datetime.fromisoformat(str(value))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone()
        return parsed.strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return str(value)


def _truncate(text, width):
    text = " ".join(str(text or "").split())
    if width <= 0 or len(text) <= width:
        return text
    return text[: max(1, width - 3)].rstrip() + "..."


def _print_table(headers, rows):
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(str(cell)))
    line = "  ".join(
        str(header).ljust(widths[index]) for index, header in enumerate(headers)
    )
    print(line.rstrip())
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print(
            "  ".join(
                str(cell).ljust(widths[index]) for index, cell in enumerate(row)
            ).rstrip()
        )


def _token_info():
    return gears_core.get_status(
        history_count=history_store.count_searches()
    )["token"]


def _saved_credentials():
    try:
        return gears_core.load_credentials()
    except Exception:
        return None


def _prompt_otp():
    print("A one-time code was sent to your email.", file=sys.stderr)
    try:
        code = input("One-time code: ").strip()
    except EOFError as exc:
        raise RuntimeError("No console available for the one-time code.") from exc
    if not re.fullmatch(r"\d{4,10}", code):
        raise RuntimeError("Enter the numeric code from the email.")
    return code


def _login_with(credentials, otp_mode="auto", browser=False):
    gears_token.get_authorization(
        force=True,
        credentials=credentials,
        prompt_otp=_prompt_otp,
        otp_mode=otp_mode,
        browser=browser,
    )
    return _token_info()


def _resolve_credentials(args, saved):
    """Return (email, password, save) or None."""
    email = (getattr(args, "email", None) or "").strip()
    password = getattr(args, "password", None) or ""

    if email and password:
        return email, password, True

    if email:
        if saved and saved[0].lower() == email.lower():
            return saved[0], saved[1], False
        password = getpass.getpass(f"Password for {email}: ")
        if not password:
            return None
        return email, password, True

    if saved:
        if password:
            return saved[0], password, True
        return saved[0], saved[1], False

    if password:
        if not sys.stdin:
            return None
        email = input("Email: ").strip()
        if not email:
            return None
        return email, password, True

    if not sys.stdin:
        return None
    print("No saved GEARS credentials. Enter them once to store them.", file=sys.stderr)
    email = input("Email: ").strip()
    if not email:
        return None
    password = getpass.getpass("Password: ")
    if not password:
        return None
    return email, password, True


# ---------------------------------------------------------------------------
# login / logout / status
# ---------------------------------------------------------------------------


def cmd_login(args):
    info = _token_info()
    if info["valid"] and not args.force:
        print(f"Already logged in; token {info['expires_display']}.")
        print("Use --force to refresh it.")
        return 0

    saved = _saved_credentials()
    resolved = _resolve_credentials(args, saved)
    if not resolved:
        return _fail("email and password are required.")

    email, password, save = resolved

    print(f"Logging in as {email}...", flush=True)
    try:
        token = _login_with((email, password), args.otp, args.browser)
    except Exception as exc:
        return _fail(f"login failed: {exc}")

    if save:
        gears_core.save_credentials(email, password)
        MONITOR.update_gears_email(email)

    print(f"Logged in; token {token['expires_display']}.")
    return 0


def cmd_logout(args):
    try:
        gears_core.sign_out()
    except Exception as exc:
        return _fail(str(exc))
    if args.all:
        gears_core.clear_credentials()
        print("Signed out; saved credentials removed.")
    else:
        print("Signed out. Saved credentials were kept.")
    return 0


def cmd_status(args):
    gears = gears_core.get_status(
        history_count=history_store.count_searches()
    )
    token = gears["token"]
    credentials = gears["credentials"]
    outlook = gears["outlook"]
    email = credentials.get("email_full") or credentials.get("email")

    payload = {
        "token": token,
        "credentials": {
            "configured": credentials["configured"],
            "email": email,
        },
        "outlook": outlook,
    }

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print("gearless " + VERSION)
    if token["valid"]:
        print(f"  auth key     valid | {token['expires_display']}")
    elif token["exists"]:
        print(f"  auth key     expired | {token['expires_display']}")
    else:
        print("  auth key     needed | run 'gearless login'")
    print(f"  credentials  {email or 'not saved'}")
    outlook_state = "installed" if outlook["installed"] else "not found"
    if outlook["installed"]:
        outlook_state += (
            " | COM ready" if outlook["com_available"] else " | COM unavailable"
        )
    print(f"  outlook      {outlook_state}")
    return 0


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------


def _new_logs(seen, quiet):
    logs = list(MONITOR.logs)
    if len(logs) < seen:
        seen = 0
    if not quiet:
        for entry in logs[seen:]:
            print(f"[{entry['time']}] {entry['message']}", flush=True)
    return len(logs)


def _monitor_login(otp_mode):
    """Called by the monitor thread when the token has expired."""
    saved = _saved_credentials()
    if not saved:
        print(
            f"[{_now_text()}] Login required but no saved credentials.",
            file=sys.stderr,
            flush=True,
        )
        return False
    print(f"\n[{_now_text()}] Token expired; logging in again.", flush=True)
    try:
        token = _login_with(saved, otp_mode)
    except Exception as exc:
        print(f"[{_now_text()}] Login failed: {exc}", file=sys.stderr, flush=True)
        return False
    print(f"[{_now_text()}] Login complete; token {token['expires_display']}.")
    return True


def _stream_monitor(quiet=False, seen=0):
    last_state = None
    try:
        while True:
            seen = _new_logs(seen, quiet)
            state = MONITOR.get_status()
            if state["status"] != last_state:
                last_state = state["status"]
                if not quiet:
                    print(f"[{_now_text()}] state: {last_state}", flush=True)
            if not state["running"] and state["status"] != "starting":
                if state["status"] == "error":
                    print(
                        f"monitor stopped with an error: {state.get('last_error')}",
                        file=sys.stderr,
                    )
                    return 1
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping...", flush=True)
        MONITOR.stop()
        _new_logs(seen, quiet)
        print("Stopped.", flush=True)
        return 0
    finally:
        try:
            MONITOR.stop()
        except Exception:
            pass
    print("Monitor stopped.", flush=True)
    return 0


def cmd_run(args):
    updates = {}
    if args.poll is not None:
        updates["poll_seconds"] = args.poll
    if args.cooldown is not None:
        updates["cooldown_seconds"] = args.cooldown
    if args.catch_up:
        updates["catch_up_policy"] = args.catch_up
    if updates:
        try:
            MONITOR.save_config(updates)
        except ValueError as exc:
            return _fail(str(exc))

    if not args.no_login and not _token_info()["valid"]:
        saved = _saved_credentials()
        if not saved:
            return _fail("no saved credentials; run 'gearless login' first.")
        try:
            token = _login_with(saved, args.otp)
        except Exception as exc:
            return _fail(f"login failed: {exc}")
        print(f"Token {token['expires_display']}.")

    if not args.no_login:
        MONITOR.configure_login_callback(lambda: _monitor_login(args.otp))
    else:
        MONITOR.configure_login_callback(None)

    status = MONITOR.start()
    seen = _new_logs(0, args.quiet)
    if not status["running"]:
        print(f"monitor did not start ({status['status']}).", file=sys.stderr)
        return 1

    config = status["config"]
    print(
        f"Automation running | poll {config.get('poll_seconds')}s | "
        f"catch-up {config.get('catch_up_policy')} | Ctrl+C to stop.",
        flush=True,
    )
    return _stream_monitor(args.quiet, seen)


# ---------------------------------------------------------------------------
# history
# ---------------------------------------------------------------------------


def _history_row(item):
    status = str(item.get("status") or "?")
    if item.get("needs_review"):
        status = "needs review"
    elif status == "success":
        status = "ok"
    return [
        item.get("id"),
        _format_time(item.get("finished_at") or item.get("started_at")),
        item.get("nric") or "-",
        _identifier_type(item),
        "Email" if item.get("source") == "email" else "Manual",
        status,
        _truncate(item.get("review_reason") or "", 46),
    ]


def cmd_history_list(args):
    items = history_store.list_searches(limit=max(1, args.limit))
    if args.review:
        items = [item for item in items if item.get("needs_review")]
    if args.json:
        print(json.dumps(items, indent=2, ensure_ascii=False, default=str))
        return 0
    if not items:
        print("No history entries." if not args.review else "Nothing needs review.")
        return 0
    _print_table(
        ["ID", "WHEN", "IDENTIFIER", "TYPE", "SOURCE", "STATUS", "REVIEW"],
        [_history_row(item) for item in items],
    )
    return 0


def cmd_history_show(args):
    item = history_store.get_search(args.id)
    if not item:
        return _fail(f"history entry {args.id} not found.")
    stats = history_store.stats()
    review = next(
        (row for row in stats["review_items"] if row["id"] == args.id), None
    )
    result = item.get("result") or {}
    summary = result.get("summary") or {}
    if not summary and result.get("responses"):
        try:
            summary = gears_core.build_summary(
                result.get("search_type") or item.get("search_type") or "person",
                result.get("responses") or [],
                result.get("input")
                or result.get("nric")
                or item.get("nric")
                or "",
                result.get("identifier_type")
                or item.get("identifier_type")
                or "",
            )
            result["summary"] = summary
        except Exception:
            summary = {}

    if args.json:
        payload = dict(item)
        payload["review_reasons"] = [
            reason["text"] for reason in (review or {}).get("reasons", [])
        ]
        print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
        return 0

    status = str(item.get("status") or "?")
    if review:
        status = "needs review"
    print(
        f"#{item['id']}  {item.get('nric') or '-'}  "
        f"{_identifier_type(item)}  "
        f"{'Email' if item.get('source') == 'email' else 'Manual'}  {status}"
    )
    when = _format_time(item.get("finished_at") or item.get("started_at"))
    subject = item.get("email_subject")
    print(f"{when}" + (f"  |  {subject}" if subject else ""))
    if item.get("error"):
        print(f"error: {item['error']}")
    if review:
        print("\nReview:")
        for reason in review.get("reasons", []):
            print(f"  - {reason['text']}")

    if summary:
        print(f"\n{summary.get('title') or 'Result'}")
        for field in summary.get("fields") or []:
            print(f"  {field.get('label') or '-'}: {field.get('value') or '-'}")
        for group in summary.get("vehicle_groups") or []:
            print(f"\n{group.get('type') or 'Vehicles'}:")
            for vehicle in group.get("vehicles") or []:
                print(
                    "  {vrn}  {insurer}  NCD {current} -> {renewal}  "
                    "protection {protection}".format(
                        vrn=vehicle.get("vrn") or "-",
                        insurer=vehicle.get("insurer") or "-",
                        current=vehicle.get("currentNcd") or "-",
                        renewal=vehicle.get("renewalNcd") or "-",
                        protection=vehicle.get("protection") or "-",
                    )
                )
    elif not item.get("error"):
        print("\nNo stored summary. Use --json for the raw result.")
    return 0


def cmd_history_clear(args):
    if not args.yes:
        return _fail("refusing to clear history without --yes.")
    total = history_store.count_searches()
    history_store.clear_searches()
    print(f"Cleared {total} history entr{'y' if total == 1 else 'ies'}.")
    return 0


def cmd_history(args):
    if not args.history_command:
        print("usage: gearless history {list,show,clear}")
        return 0
    handlers = {
        "list": cmd_history_list,
        "show": cmd_history_show,
        "clear": cmd_history_clear,
    }
    return handlers[args.history_command](args)


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------


def build_parser():
    parser = argparse.ArgumentParser(
        prog="gearless",
        description="gearless command line: login, automation, status, history.",
    )
    parser.add_argument("--version", action="version", version=f"gearless {VERSION}")
    subparsers = parser.add_subparsers(dest="command", metavar="command")

    login = subparsers.add_parser("login", help="log in to GEARS (OTP by email)")
    login.add_argument("--email", help="GEARS email; saved when a password is given")
    login.add_argument(
        "--password",
        help="password (prefer the prompt; flags are visible in the process list)",
    )
    login.add_argument(
        "--otp",
        choices=("auto", "outlook", "manual"),
        default="auto",
        help="where to get the one-time code (default: Outlook, then prompt)",
    )
    login.add_argument("--browser", action="store_true", help="use the browser fallback")
    login.add_argument("--force", action="store_true", help="refresh a valid token")
    login.set_defaults(func=cmd_login)

    logout = subparsers.add_parser("logout", help="remove the cached token")
    logout.add_argument(
        "--all", action="store_true", help="also remove saved credentials"
    )
    logout.set_defaults(func=cmd_logout)

    status = subparsers.add_parser("status", help="show login, history and monitor state")
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=cmd_status)

    run = subparsers.add_parser("run", help="run the email automation until Ctrl+C")
    run.add_argument("--poll", type=int, help="seconds between Outlook scans (saved)")
    run.add_argument(
        "--cooldown", type=int, help="seconds between checks per vehicle (saved)"
    )
    run.add_argument(
        "--catch-up",
        choices=("all", "24h", "7d", "now"),
        help="how far back to read mail when starting (saved)",
    )
    run.add_argument(
        "--otp",
        choices=("auto", "outlook", "manual"),
        default="auto",
        help="where to get the one-time code when re-login is needed",
    )
    run.add_argument(
        "--no-login",
        action="store_true",
        help="do not log in; fail open if the token expires",
    )
    run.add_argument("--quiet", action="store_true", help="only print state changes")
    run.set_defaults(func=cmd_run)

    history = subparsers.add_parser("history", help="inspect stored checks")
    history_sub = history.add_subparsers(
        dest="history_command", metavar="list|show|clear"
    )
    history_list = history_sub.add_parser("list", help="list stored checks")
    history_list.add_argument("--limit", type=int, default=20)
    history_list.add_argument("--review", action="store_true", help="only needs-review")
    history_list.add_argument("--json", action="store_true")
    history_list.set_defaults(func=cmd_history)

    history_show = history_sub.add_parser("show", help="show one stored check")
    history_show.add_argument("id", type=int)
    history_show.add_argument("--json", action="store_true")
    history_show.set_defaults(func=cmd_history)

    history_clear = history_sub.add_parser("clear", help="delete all stored checks")
    history_clear.add_argument("--yes", action="store_true")
    history_clear.set_defaults(func=cmd_history)

    history.set_defaults(func=cmd_history, history_command=None)
    return parser


def _normalize(argv):
    """Accept the short forms from the examples: -login, -a -start, -history."""
    if not argv:
        return argv
    first = argv[0].lower()
    if first in ("-login", "--login"):
        return ["login"] + argv[1:]
    if first in ("-logout", "--logout"):
        return ["logout"] + argv[1:]
    if first in ("-status", "--status"):
        return ["status"] + argv[1:]
    if first in ("-history", "--history"):
        return ["history"] + argv[1:]
    if first in ("-start", "--start", "-run", "start"):
        return ["run"] + argv[1:]
    if first in ("-a", "--automation"):
        rest = argv[1:]
        if rest and rest[0].lower() in ("-start", "--start", "-run", "start"):
            rest = rest[1:]
        return ["run"] + rest
    return argv


def main(argv=None):
    history_store.init_db()
    argv = _normalize(list(sys.argv[1:] if argv is None else argv))
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        return _fail(str(exc))


if __name__ == "__main__":
    sys.exit(main())
