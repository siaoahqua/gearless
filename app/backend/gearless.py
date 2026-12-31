#!/usr/bin/env python3
"""Local web app for gearless NRIC/VRN searches.

Double-click gearless.exe (or run this file) and the app opens in the
default browser. All data stays on this Windows user's profile.
"""

import argparse
import atexit
import contextlib
import io
import logging
import queue
import secrets
import socket
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from flask import Flask, jsonify, render_template, request
from werkzeug.serving import make_server

import gears_core
import history_store
import email_monitor
from gears_token import DATA_DIR, _launch_context, set_before_browser_launch

APP_KEY = secrets.token_urlsafe(32)
BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
TEMPLATE_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
PORT_FILE = DATA_DIR / "app.port"
LOG_FILE = DATA_DIR / "app.log"
OTP_WAIT_SECONDS = 300

SITE_LOCK = threading.Lock()
SITE_WORKER = None
SITE_CONTEXT = None
SITE_READY = threading.Event()
SITE_STOP = threading.Event()
SITE_QUEUE = queue.Queue()
SITE_ERROR = []

DATA_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=str(LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

app = Flask(
    __name__,
    template_folder=str(TEMPLATE_DIR),
    static_folder=str(STATIC_DIR),
)
app.config["JSON_SORT_KEYS"] = False
logging.getLogger("werkzeug").disabled = True


class JobStream(io.TextIOBase):
    """Capture progress lines printed to stderr by the core modules."""

    def __init__(self, job):
        self.job = job
        self.buffer = ""

    def write(self, text):
        self.buffer += text
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            line = line.strip()
            if line:
                self.job.add_log(line)
        return len(text)

    def flush(self):
        if self.buffer.strip():
            self.job.add_log(self.buffer.strip())
            self.buffer = ""


class Job:
    def __init__(
        self,
        job_id,
        kind,
        identifier=None,
        search_type=None,
        identifier_type=None,
    ):
        self.id = job_id
        self.kind = kind
        self.identifier = identifier
        self.search_type = search_type
        self.identifier_type = identifier_type
        self.status = "queued"
        self.logs = []
        self.result = None
        self.error = None
        self.created_at = _now()
        self.started_at = None
        self.finished_at = None
        self.otp_event = threading.Event()
        self.otp_code = None
        self.lock = threading.Lock()

    def add_log(self, message):
        with self.lock:
            self.logs.append(
                {"time": datetime.now().strftime("%H:%M:%S"), "message": str(message)}
            )
            if len(self.logs) > 500:
                del self.logs[:-500]

    def snapshot(self):
        with self.lock:
            return {
                "id": self.id,
                "kind": self.kind,
                "identifier": self.identifier,
                "search_type": self.search_type,
                "identifier_type": self.identifier_type,
                "nric": self.identifier,
                "status": self.status,
                "logs": list(self.logs),
                "result": self.result,
                "error": self.error,
                "created_at": self.created_at,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
            }


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


JOBS = {}
CURRENT_JOB = None
JOB_LOCK = threading.Lock()
SERVER = None


def _otp_prompt(job):
    def prompt():
        job.status = "otp_required"
        job.add_log("Waiting for the OTP from the app...")
        job.otp_event.clear()
        if not job.otp_event.wait(OTP_WAIT_SECONDS):
            job.status = "running"
            raise RuntimeError("Timed out waiting for the OTP.")
        job.status = "running"
        code = job.otp_code
        job.otp_code = None
        return code

    return prompt


def _run_job(job, force_login=False):
    global CURRENT_JOB

    job.started_at = _now()
    job.status = "running"
    started_at = job.started_at
    stream = JobStream(job)
    try:
        with contextlib.redirect_stderr(stream):
            if job.kind == "search":
                result = gears_core.run_search_with_token(
                    job.identifier,
                    progress=job.add_log,
                    prompt_otp=_otp_prompt(job),
                    force_login=force_login,
                )
                job.result = result
                try:
                    search_id = history_store.add_search(
                        job.identifier,
                        job.search_type or "person",
                        "success",
                        result=result,
                        started_at=started_at,
                        identifier_type=job.identifier_type,
                        source="manual",
                    )
                    if search_id and isinstance(result, dict):
                        result["issues"] = (
                            history_store.review_reasons_for_search(search_id)
                        )
                except Exception:
                    logging.exception("Could not write history")
                job.status = "done"
            elif job.kind in ("login", "login_browser"):
                if (
                    job.kind == "login_browser"
                    or gears_core.get_login_mode() == "browser"
                ):
                    gears_core.get_authorization_browser(
                        force=True, prompt_otp=_otp_prompt(job)
                    )
                else:
                    gears_core.get_authorization(
                        force=True, prompt_otp=_otp_prompt(job)
                    )
                job.result = {"authorization_ready": True}
                job.status = "done"
            else:
                raise RuntimeError(f"Unknown job kind: {job.kind}")
    except Exception as exc:
        job.error = str(exc) or exc.__class__.__name__
        job.status = "error"
        job.add_log(f"ERROR: {job.error}")
        logging.exception("Job %s failed", job.id)
        if job.kind == "search" and job.identifier:
            try:
                history_store.add_search(
                    job.identifier,
                    job.search_type or "person",
                    "error",
                    error=job.error,
                    started_at=started_at,
                    identifier_type=job.identifier_type,
                    source="manual",
                )
            except Exception:
                logging.exception("Could not write history")
    finally:
        stream.flush()
        job.finished_at = _now()
        with JOB_LOCK:
            if CURRENT_JOB is job:
                CURRENT_JOB = None


def start_job(
    kind,
    identifier=None,
    search_type=None,
    identifier_type=None,
    force_login=False,
):
    global CURRENT_JOB

    with JOB_LOCK:
        if CURRENT_JOB is not None:
            snapshot = CURRENT_JOB.snapshot()
            if snapshot["status"] in ("queued", "running", "otp_required"):
                raise RuntimeError("Another job is already running.")
        finished = [
            job_id
            for job_id, existing in JOBS.items()
            if existing.status in ("done", "error")
        ]
        while len(JOBS) >= 20 and finished:
            JOBS.pop(finished.pop(0), None)
        job = Job(
            secrets.token_hex(8),
            kind,
            identifier=identifier,
            search_type=search_type,
            identifier_type=identifier_type,
        )
        JOBS[job.id] = job
        CURRENT_JOB = job
        thread = threading.Thread(
            target=_run_job, args=(job, force_login), daemon=True
        )
        thread.start()
    return job


def _start_email_monitor_login():
    try:
        job = start_job("login", force_login=True)
        email_monitor.MONITOR.login_job_id = job.id
        return True
    except RuntimeError:
        with JOB_LOCK:
            job = CURRENT_JOB
        email_monitor.MONITOR.login_job_id = job.id if job else None
        return False


def _email_monitor_login_status(job_id):
    job = JOBS.get(job_id)
    return job.snapshot() if job else None


def _site_injection(billable_action_id):
    return """
(() => {
  const originalFetch = window.fetch.bind(window);
  window.fetch = async function(input, init) {
    try {
      const request = input instanceof Request ? input : new Request(input, init);
      const clone = request.clone();
      const text = await clone.text();
      if (text) {
        const payload = JSON.parse(text);
        if (payload && payload.operationName === "BillExplorationSearch") {
          return new Response(
            JSON.stringify({data: {billExplorationSearch: __ID__}}),
            {status: 200, headers: {"Content-Type": "application/json"}}
          );
        }
      }
    } catch (error) {
      // Fall through to the real request.
    }
    return originalFetch(input, init);
  };
})();
""".replace("__ID__", str(int(billable_action_id)))


def _site_worker():
    global SITE_WORKER, SITE_CONTEXT
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            context = _launch_context(playwright, headless=False)
            SITE_CONTEXT = context
            SITE_READY.set()
            first = True

            while not SITE_STOP.is_set():
                try:
                    request = SITE_QUEUE.get(timeout=1)
                except queue.Empty:
                    try:
                        if not context.pages:
                            break
                    except Exception:
                        break
                    continue

                if request is None:
                    break
                identifier, search_type, billable_action_id = request
                try:
                    if first and context.pages:
                        page = context.pages[0]
                    else:
                        page = context.new_page()
                    first = False
                    page.add_init_script(_site_injection(billable_action_id))

                    if search_type == "vehicle":
                        url = (
                            "https://www.gears.com.sg/exploration/vehicle?vrn="
                            + quote(identifier)
                        )
                    else:
                        url = (
                            "https://www.gears.com.sg/exploration/person?ident="
                            + quote(identifier)
                        )

                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    page.bring_to_front()
                    lookup = page.locator('button:has-text("Lookup")').first
                    lookup.wait_for(state="visible", timeout=45000)
                    lookup.click()

                    try:
                        confirm = page.locator(
                            'button:has-text("Confirm purchase")'
                        ).first
                        confirm.wait_for(state="visible", timeout=8000)
                        confirm.click()
                    except Exception:
                        pass
                    page.wait_for_timeout(1500)
                except Exception as exc:
                    print(f"Could not open GEARS tab: {exc}", file=sys.stderr)

            try:
                context.close()
            except Exception:
                pass
    except Exception as exc:
        SITE_ERROR.append(str(exc) or exc.__class__.__name__)
        SITE_READY.set()
    finally:
        SITE_CONTEXT = None
        SITE_READY.clear()
        with SITE_LOCK:
            SITE_WORKER = None


def _close_site_browser():
    """Close the persistent GEARS browser before another browser launch."""
    with SITE_LOCK:
        worker = SITE_WORKER
    if worker is None or worker is threading.current_thread() or not worker.is_alive():
        return
    SITE_STOP.set()
    SITE_QUEUE.put(None)
    worker.join(timeout=15)


set_before_browser_launch(_close_site_browser)


def start_site_launch(identifier, search_type, billable_action_id):
    global SITE_WORKER
    with SITE_LOCK:
        if SITE_WORKER is None or not SITE_WORKER.is_alive():
            SITE_READY.clear()
            SITE_ERROR.clear()
            SITE_STOP.clear()
            SITE_WORKER = threading.Thread(target=_site_worker, daemon=True)
            SITE_WORKER.start()

    if not SITE_READY.wait(timeout=60):
        raise RuntimeError("Timed out opening the GEARS site window.")
    if SITE_ERROR:
        raise RuntimeError(SITE_ERROR[0])

    SITE_QUEUE.put((identifier, search_type, billable_action_id))
    return {
        "ok": True,
        "message": (
            "Opened GEARS in the gearless Chrome window using existing "
            f"billableActionID {billable_action_id}."
        ),
    }


@app.before_request
def _check_key():
    if not request.path.startswith("/api/"):
        return None
    if request.path == "/api/health":
        return None
    if request.headers.get("X-App-Key") != APP_KEY:
        return jsonify({"error": "Unauthorized"}), 401
    return None


@app.route("/")
def index():
    return render_template("index.html", app_key=APP_KEY)


@app.route("/api/health")
def health():
    return jsonify({"ok": True})


@app.route("/favicon.ico")
def favicon():
    return "", 204


@app.route("/api/quit", methods=["POST"])
def quit_app():
    payload = request.get_json(silent=True) or {}
    force = bool(payload.get("force")) or request.args.get("force", "").lower() in (
        "1",
        "true",
        "yes",
    )
    if not force:
        with JOB_LOCK:
            if CURRENT_JOB is not None and CURRENT_JOB.status in (
                "queued",
                "running",
                "otp_required",
            ):
                return (
                    jsonify(
                        {
                            "error": "A job is running. Wait for it to finish, then quit."
                        }
                    ),
                    409,
                )
        if email_monitor.MONITOR.processing:
            return (
                jsonify(
                    {
                        "error": "An automation NCD check is running. Wait for it to finish, then quit."
                    }
                ),
                409,
            )

    def stop():
        time.sleep(0.2)
        if SERVER is not None:
            SERVER.shutdown()

    threading.Thread(target=stop, daemon=True).start()
    return jsonify({"ok": True})


@app.route("/api/status")
def status():
    try:
        history_count = history_store.count_searches()
    except Exception:
        logging.exception("Could not count history")
        history_count = 0
    payload = gears_core.get_status(history_count=history_count)
    try:
        payload["history_stats"] = history_store.stats()
    except Exception:
        logging.exception("Could not build history statistics")
        payload["history_stats"] = {}
    return jsonify(payload)


@app.route("/api/check-outlook")
def check_outlook():
    return jsonify(gears_core.check_outlook())


@app.route("/api/outlook/addresses")
def outlook_addresses():
    try:
        addresses = email_monitor.list_outlook_addresses()
    except Exception as exc:
        return jsonify({"addresses": [], "error": str(exc)})
    return jsonify({"addresses": addresses})


@app.route("/api/outlook/folders")
def outlook_folders():
    try:
        folders = email_monitor.list_outlook_folders()
    except Exception as exc:
        return jsonify({"folders": [], "error": str(exc)})
    return jsonify({"folders": folders})


@app.route("/api/outlook/sync", methods=["POST"])
def outlook_sync():
    result = gears_core.sync_outlook()
    if result.get("ok"):
        email_monitor.MONITOR.scan_now()
    return jsonify(result)


@app.route("/api/search", methods=["POST"])
def search():
    payload = request.get_json(silent=True) or {}
    identifier = str(
        payload.get("identifier") or payload.get("nric") or ""
    ).strip()
    if not identifier:
        return jsonify({"error": "NRIC or VRN is required."}), 400
    if len(identifier) > 30:
        return jsonify({"error": "NRIC/VRN is too long."}), 400
    try:
        info = gears_core.classify_identifier(identifier)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    try:
        job = start_job(
            "search",
            identifier=info["normalized"],
            search_type=info["search_type"],
            identifier_type=info["identifier_type"],
        )
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409
    return jsonify(
        {
            "job_id": job.id,
            "search_type": info["search_type"],
            "identifier_type": info["identifier_type"],
            "identifier": info["normalized"],
        }
    )


@app.route("/api/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    kind = "login_browser" if payload.get("browser") else "login"
    try:
        job = start_job(kind, force_login=True)
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409
    return jsonify({"job_id": job.id})


@app.route("/api/login-mode", methods=["POST"])
def login_mode():
    payload = request.get_json(silent=True) or {}
    try:
        mode = gears_core.set_login_mode(payload.get("mode"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "mode": mode})


def _move_replied_email(entry_id):
    """Move the checked email that was used to send a reply, if enabled."""
    entry_id = str(entry_id or "").strip()
    if not entry_id:
        return None
    try:
        config = email_monitor._load_monitor_config()
        new_entry_id = email_monitor.move_email_to_folder(entry_id, config)
    except Exception as exc:
        logging.warning("Could not move the replied email: %s", exc)
        return None
    if new_entry_id and new_entry_id != entry_id:
        try:
            history_store.update_email_entry_id(entry_id, new_entry_id)
        except Exception:
            logging.exception("Could not update the moved email EntryID")
    return new_entry_id


@app.route("/api/send-email", methods=["POST"])
def send_email():
    payload = request.get_json(silent=True) or {}
    to_address = str(payload.get("to") or "").strip()
    subject = str(payload.get("subject") or "").strip()
    body = str(payload.get("body") or "")
    if not to_address or "@" not in to_address:
        return jsonify({"error": "Enter a valid recipient email."}), 400
    if not body.strip():
        return jsonify({"error": "The email is empty."}), 400
    checked_email_id = payload.get("checked_email_id")
    try:
        checked_email_id = (
            int(checked_email_id) if checked_email_id is not None else None
        )
    except (TypeError, ValueError):
        checked_email_id = None
    checked_email = (
        history_store.get_checked_email(checked_email_id)
        if checked_email_id is not None
        else None
    )
    source_entry_id = (checked_email or {}).get("entry_id")
    try:
        email_monitor.send_email_reply(
            {
                "to_address": to_address,
                "subject": subject,
                "body": body,
            }
        )
    except Exception as exc:
        logging.exception("Could not send the email")
        return jsonify({"error": str(exc)}), 400
    sent_item = None
    try:
        sent_item = history_store.add_sent_email(
            to_address=to_address,
            subject=subject,
            body=body,
            checked_email_id=checked_email_id,
            source="compose",
        )
        if checked_email_id is not None:
            history_store.update_checked_email_status(
                checked_email_id, "sent"
            )
    except Exception:
        logging.exception("Could not store the sent email")
    _move_replied_email(source_entry_id)
    return jsonify({"ok": True, "item": sent_item})


def _checked_email_draft(item):
    sender = str(item.get("sender") or "")
    subject = str(item.get("subject") or "")
    if subject.lower().startswith("re:"):
        reply_subject = subject
    elif subject:
        reply_subject = "RE: " + subject
    else:
        reply_subject = "RE: NCD CHECK"
    entry_id = item.get("entry_id") or ""
    templates, default_template = email_monitor.MONITOR.get_reply_templates()
    template = default_template
    latest = (
        history_store.get_latest_email_reply(entry_id) if entry_id else None
    )
    if latest and latest.get("template_id"):
        found = next(
            (
                entry
                for entry in templates
                if entry.get("id") == latest.get("template_id")
            ),
            None,
        )
        if found:
            template = found
    search_ids = history_store.get_search_ids_for_email(entry_id)
    body = None
    if search_ids and template:
        body, _label = email_monitor.render_reply_for_search_ids(
            search_ids, template, recipient=sender
        )
    if not body and latest:
        body = latest.get("body")
    return {
        "to": sender,
        "subject": reply_subject,
        "body": body or "",
        "template_id": template.get("id") if template else "default",
        "template_name": (template.get("name") if template else "Default template"),
    }


@app.route("/api/email-template/render", methods=["POST"])
def email_template_render():
    payload = request.get_json(silent=True) or {}
    result = payload.get("result")
    checked_email_id = payload.get("checked_email_id")
    template_id = str(payload.get("template_id") or "").strip()
    templates, default_template = email_monitor.MONITOR.get_reply_templates()
    template = next(
        (item for item in templates if item.get("id") == template_id),
        default_template,
    )
    if template is None:
        return jsonify({"error": "Template not found."}), 404
    if not isinstance(result, dict):
        if checked_email_id is not None:
            try:
                checked = history_store.get_checked_email(
                    int(checked_email_id)
                )
            except (TypeError, ValueError):
                checked = None
            if not checked:
                return jsonify({"error": "Email not found."}), 404
            entry_id = checked.get("entry_id") or ""
            if not template_id and entry_id:
                latest = history_store.get_latest_email_reply(entry_id)
                if latest and latest.get("template_id"):
                    found = next(
                        (
                            entry
                            for entry in templates
                            if entry.get("id") == latest.get("template_id")
                        ),
                        None,
                    )
                    if found:
                        template = found
            search_ids = history_store.get_search_ids_for_email(entry_id)
            body = None
            if search_ids:
                body, _label = email_monitor.render_reply_for_search_ids(
                    search_ids,
                    template,
                    recipient=checked.get("sender") or "",
                )
            if not body and entry_id:
                latest = history_store.get_latest_email_reply(entry_id)
                if latest:
                    body = latest.get("body")
            if not body:
                return jsonify({"error": "Could not render this template."}), 400
            return jsonify(
                {
                    "ok": True,
                    "body": body,
                    "template_id": template.get("id"),
                    "template_name": template.get("name"),
                }
            )
        return jsonify({"error": "No check result to render."}), 400
    search_type = result.get("search_type") or "person"
    identifier = str(
        result.get("input")
        or result.get("identifier")
        or result.get("nric")
        or ""
    ).strip()
    identifier_type = result.get("identifier_type") or ""
    focus_vrn = result.get("focus_vrn")
    if focus_vrn or search_type == "vehicle":
        section = {
            "kind": "vehicle",
            "vrn": str(focus_vrn or identifier).upper(),
            "identifier": identifier,
            "identifier_type": identifier_type,
            "result": result,
        }
    else:
        section = {
            "kind": "person",
            "vrn": None,
            "identifier": identifier,
            "identifier_type": identifier_type,
            "result": result,
        }
    body = email_monitor.render_reply_for_sections(
        [section],
        template,
        recipient=payload.get("recipient") or "",
    )
    if not body:
        return jsonify({"error": "Could not render this template."}), 400
    return jsonify(
        {
            "ok": True,
            "body": body,
            "template_id": template.get("id"),
            "template_name": template.get("name"),
        }
    )


@app.route("/api/open-in-gears", methods=["POST"])
def open_in_gears():
    payload = request.get_json(silent=True) or {}
    identifier = str(payload.get("identifier") or "").strip()
    search_type = str(payload.get("search_type") or "").strip()
    raw_billable = payload.get("billableActionID")

    if not identifier:
        return jsonify({"error": "Identifier is required."}), 400
    try:
        info = gears_core.classify_identifier(identifier)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    detected_type = info["search_type"]
    normalized = info["normalized"]
    if search_type not in ("person", "vehicle"):
        search_type = detected_type
    if search_type != detected_type:
        return jsonify({"error": "Identifier type does not match."}), 400
    try:
        billable_action_id = int(raw_billable)
    except (TypeError, ValueError):
        return jsonify({"error": "A valid billableActionID is required."}), 400
    if billable_action_id <= 0:
        return jsonify({"error": "A valid billableActionID is required."}), 400

    with JOB_LOCK:
        if CURRENT_JOB is not None and CURRENT_JOB.status in (
            "queued",
            "running",
            "otp_required",
        ):
            return jsonify({"error": "Wait for the current job to finish."}), 409

    try:
        result = start_site_launch(
            normalized, search_type, billable_action_id
        )
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409
    except Exception as exc:
        logging.exception("Could not open the GEARS site")
        return jsonify({"error": str(exc)}), 500
    return jsonify(result)


@app.route("/api/sign-out", methods=["POST"])
def sign_out():
    with JOB_LOCK:
        if CURRENT_JOB is not None and CURRENT_JOB.status in (
            "queued",
            "running",
            "otp_required",
        ):
            return (
                jsonify({"error": "A job is running. Wait for it to finish."}),
                409,
            )
    if email_monitor.MONITOR.processing:
        return (
            jsonify(
                {
                    "error": "An NCD check is running. Wait for it to finish, then sign out."
                }
            ),
            409,
        )
    try:
        gears_core.sign_out()
    except Exception as exc:
        return jsonify({"error": str(exc)}), 409
    return jsonify({"ok": True})


@app.route("/api/job/<job_id>")
def job(job_id):
    job = JOBS.get(job_id)
    if not job:
        return jsonify({"error": "Job not found."}), 404
    return jsonify(job.snapshot())


@app.route("/api/otp", methods=["POST"])
def otp():
    payload = request.get_json(silent=True) or {}
    job = JOBS.get(str(payload.get("job_id", "")))
    code = str(payload.get("code", "")).strip()
    if not job:
        return jsonify({"error": "Job not found."}), 404
    if job.status != "otp_required":
        return jsonify({"error": "This job is not waiting for an OTP."}), 400
    if not code:
        return jsonify({"error": "OTP is required."}), 400
    job.otp_code = code
    job.otp_event.set()
    return jsonify({"ok": True})


@app.route("/api/email-monitor/status")
def email_monitor_status():
    return jsonify(email_monitor.MONITOR.get_status())


@app.route("/api/email-monitor/config", methods=["POST"])
def email_monitor_config():
    payload = request.get_json(silent=True) or {}
    try:
        status = email_monitor.MONITOR.save_config(payload)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(status)


@app.route("/api/email-monitor/start", methods=["POST"])
def email_monitor_start():
    try:
        status = email_monitor.MONITOR.start()
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(status)


@app.route("/api/email-monitor/stop", methods=["POST"])
def email_monitor_stop():
    return jsonify(email_monitor.MONITOR.stop())


@app.route("/api/email-monitor/test", methods=["POST"])
def email_monitor_test():
    payload = request.get_json(silent=True) or {}
    try:
        result = email_monitor.MONITOR.test_email(
            payload.get("subject", ""),
            payload.get("body", ""),
            payload.get("to", ""),
            payload.get("cc", ""),
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(result)


@app.route("/api/email-monitor/catch-up", methods=["POST"])
def email_monitor_catch_up():
    payload = request.get_json(silent=True) or {}
    try:
        status = email_monitor.MONITOR.choose_catch_up(
            str(payload.get("choice", ""))
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(status)


@app.route("/api/email-monitor/reprocess", methods=["POST"])
def email_monitor_reprocess():
    payload = request.get_json(silent=True) or {}
    try:
        start = payload.get("start")
        end = payload.get("end")
        if start and end:
            start_ts = datetime.fromisoformat(
                str(start).replace("Z", "+00:00")
            ).timestamp()
            end_ts = datetime.fromisoformat(
                str(end).replace("Z", "+00:00")
            ).timestamp()
            status = email_monitor.MONITOR.reprocess_range(start_ts, end_ts)
        else:
            status = email_monitor.MONITOR.reprocess(payload.get("hours", 24))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(status)


@app.route("/api/email-monitor/preview", methods=["POST"])
def email_monitor_preview():
    payload = request.get_json(silent=True) or {}
    try:
        start_ts = datetime.fromisoformat(
            str(payload.get("start", "")).replace("Z", "+00:00")
        ).timestamp()
        end_ts = datetime.fromisoformat(
            str(payload.get("end", "")).replace("Z", "+00:00")
        ).timestamp()
        matches = email_monitor.preview_emails(start_ts, end_ts)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"matches": matches})


@app.route("/api/email-monitor/process-selected", methods=["POST"])
def email_monitor_process_selected():
    payload = request.get_json(silent=True) or {}
    try:
        status = email_monitor.MONITOR.process_selected(
            payload.get("matches") or []
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(status)


@app.route("/api/email-monitor/scan-now", methods=["POST"])
def email_monitor_scan_now():
    try:
        status = email_monitor.MONITOR.scan_now()
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(status)


@app.route("/api/email-monitor/login", methods=["POST"])
def email_monitor_login():
    try:
        job = start_job("login", force_login=True)
        email_monitor.MONITOR.login_job_id = job.id
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409
    return jsonify({"job_id": job.id})


@app.route("/api/email-replies")
def email_replies():
    items = history_store.list_email_replies("pending", limit=50)
    return jsonify({"items": items, "pending": len(items)})


@app.route("/api/checked-emails")
def checked_emails():
    items = history_store.list_checked_emails(limit=200)
    return jsonify({"items": items})


@app.route("/api/sent-emails")
def sent_emails():
    items = history_store.list_sent_emails(limit=200)
    return jsonify({"items": items})


@app.route("/api/checked-emails/<int:row_id>", methods=["DELETE"])
def checked_email_delete(row_id):
    if not history_store.delete_checked_email(row_id):
        return jsonify({"error": "Email not found."}), 404
    return jsonify({"ok": True})


@app.route("/api/sent-emails/<int:row_id>", methods=["DELETE"])
def sent_email_delete(row_id):
    if not history_store.delete_sent_email(row_id):
        return jsonify({"error": "Email not found."}), 404
    return jsonify({"ok": True})


@app.route("/api/checked-emails/<int:row_id>")
def checked_email_detail(row_id):
    item = history_store.get_checked_email(row_id)
    if not item:
        return jsonify({"error": "Email not found."}), 404
    return jsonify({"item": item, "draft": _checked_email_draft(item)})


@app.route("/api/checked-emails/<int:row_id>/sent", methods=["POST"])
def checked_email_sent(row_id):
    if not history_store.update_checked_email_status(row_id, "sent"):
        return jsonify({"error": "Email not found."}), 404
    return jsonify({"ok": True, "item": history_store.get_checked_email(row_id)})


@app.route("/api/checked-emails/<int:row_id>/recheck", methods=["POST"])
def checked_email_recheck(row_id):
    item = history_store.get_checked_email(row_id)
    if not item:
        return jsonify({"error": "Email not found."}), 404
    match = item.get("match") or {}
    if not match.get("entry_id") and item.get("entry_id"):
        match["entry_id"] = item.get("entry_id")
    try:
        email_monitor.MONITOR.process_selected([match])
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    history_store.update_checked_email_status(row_id, "checked")
    return jsonify({"ok": True})


@app.route("/api/checked-emails/recheck-all", methods=["POST"])
def checked_email_recheck_all():
    items = history_store.list_checked_emails(limit=500)
    matches = []
    for item in items:
        match = item.get("match") or {}
        if not match.get("entry_id") and item.get("entry_id"):
            match["entry_id"] = item.get("entry_id")
        if match:
            matches.append((item["id"], match))
    if not matches:
        return jsonify({"ok": True, "count": 0})
    try:
        email_monitor.MONITOR.process_selected([match for _, match in matches])
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    for row_id, _ in matches:
        history_store.update_checked_email_status(row_id, "checked")
    return jsonify({"ok": True, "count": len(matches)})


@app.route("/api/checked-emails/<int:row_id>/complete", methods=["POST"])
def checked_email_complete(row_id):
    if not history_store.update_checked_email_status(row_id, "completed"):
        return jsonify({"error": "Email not found."}), 404
    return jsonify({"ok": True, "item": history_store.get_checked_email(row_id)})


@app.route("/api/checked-emails/<int:row_id>/dismiss", methods=["POST"])
def checked_email_dismiss(row_id):
    if not history_store.update_checked_email_status(row_id, "dismissed"):
        return jsonify({"error": "Email not found."}), 404
    return jsonify({"ok": True, "item": history_store.get_checked_email(row_id)})


@app.route("/api/email-replies/<int:reply_id>/send", methods=["POST"])
def email_reply_send(reply_id):
    reply = history_store.get_email_reply(reply_id)
    if not reply:
        return jsonify({"error": "Reply not found."}), 404
    if reply.get("status") != "pending":
        return jsonify({"error": "This reply is no longer pending."}), 400
    payload = request.get_json(silent=True) or {}
    body = str(payload.get("body") or reply.get("body") or "")
    if not body.strip():
        return jsonify({"error": "The reply is empty."}), 400
    history_store.update_email_reply(reply_id, body=body)
    reply = history_store.get_email_reply(reply_id) or reply
    try:
        email_monitor.send_email_reply({**reply, "body": body})
    except Exception as exc:
        logging.exception("Could not send the email reply")
        history_store.mark_email_reply_error(reply_id, str(exc))
        return jsonify({"error": str(exc)}), 400
    history_store.mark_email_reply_sent(reply_id)
    try:
        history_store.add_sent_email(
            to_address=reply.get("to_address") or "",
            subject=reply.get("subject") or "",
            body=body,
            checked_email_id=history_store.get_checked_email_id_by_entry_id(
                reply.get("entry_id")
            ),
            reply_id=reply_id,
            source="reply",
        )
    except Exception:
        logging.exception("Could not store the sent reply")
    if reply.get("entry_id"):
        history_store.mark_checked_email_sent(
            reply.get("entry_id"),
            reply.get("source_subject"),
            reply.get("to_address"),
        )
    _move_replied_email(reply.get("entry_id"))
    return jsonify({"ok": True, "item": history_store.get_email_reply(reply_id)})


@app.route("/api/email-replies/<int:reply_id>/render", methods=["POST"])
def email_reply_render(reply_id):
    reply = history_store.get_email_reply(reply_id)
    if not reply:
        return jsonify({"error": "Reply not found."}), 404
    if reply.get("status") != "pending":
        return jsonify({"error": "This reply is no longer pending."}), 400
    payload = request.get_json(silent=True) or {}
    template_id = str(payload.get("template_id") or "").strip()
    templates, default_template = email_monitor.MONITOR.get_reply_templates()
    template = next(
        (item for item in templates if item.get("id") == template_id),
        None,
    )
    if template is None and not template_id:
        template = default_template
    if template is None:
        return jsonify({"error": "Template not found."}), 404
    search_ids = history_store.get_email_reply_search_ids(reply_id)
    body, label = email_monitor.render_reply_for_search_ids(
        search_ids, template, recipient=reply.get("to_address") or ""
    )
    if not body:
        return jsonify({"error": "No stored result for this reply."}), 400
    history_store.update_email_reply(
        reply_id,
        body=body,
        template_id=template.get("id"),
        template_name=template.get("name"),
        vrn=label,
    )
    return jsonify({"ok": True, "item": history_store.get_email_reply(reply_id)})


@app.route("/api/email-replies/<int:reply_id>/body", methods=["PUT"])
def email_reply_update_body(reply_id):
    reply = history_store.get_email_reply(reply_id)
    if not reply:
        return jsonify({"error": "Reply not found."}), 404
    if reply.get("status") != "pending":
        return jsonify({"error": "This reply is no longer pending."}), 400
    payload = request.get_json(silent=True) or {}
    body = str(payload.get("body") or "")
    history_store.update_email_reply(reply_id, body=body)
    return jsonify({"ok": True, "item": history_store.get_email_reply(reply_id)})


@app.route("/api/email-replies/<int:reply_id>", methods=["DELETE"])
def email_reply_dismiss(reply_id):
    reply = history_store.get_email_reply(reply_id)
    if not reply:
        return jsonify({"error": "Reply not found."}), 404
    history_store.dismiss_email_reply(reply_id)
    return jsonify({"ok": True})


@app.route("/api/credentials", methods=["GET"])
def get_credentials():
    status = gears_core.get_status(history_count=history_store.count_searches())
    credentials = dict(status["credentials"])
    saved = gears_core.load_credentials()
    if saved:
        credentials["email_full"] = saved[0]
        credentials["password"] = saved[1]
    return jsonify(credentials)


@app.route("/api/credentials", methods=["POST"])
def save_credentials():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email", "")).strip()
    password = str(payload.get("password", ""))
    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400
    if "@" not in email:
        return jsonify({"error": "Enter a valid email address."}), 400
    try:
        gears_core.save_credentials(email, password)
        email_monitor.MONITOR.update_gears_email(email)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    return jsonify(
        {"ok": True, "email": gears_core._mask_email(email)}
    )


@app.route("/api/credentials", methods=["DELETE"])
def delete_credentials():
    gears_core.clear_credentials()
    return jsonify({"ok": True})


@app.route("/api/history")
def history():
    return jsonify({"items": history_store.list_searches()})


@app.route("/api/history/<int:row_id>")
def history_item(row_id):
    item = history_store.get_search(row_id)
    if not item:
        return jsonify({"error": "History entry not found."}), 404
    result = item.get("result")
    if result and not result.get("summary"):
        result["summary"] = gears_core.build_summary(
            result.get("search_type") or item.get("search_type") or "person",
            result.get("responses") or [],
            result.get("input")
            or result.get("nric")
            or item.get("nric")
            or "",
            result.get("identifier_type")
            or item.get("identifier_type")
            or "",
            focus_vrn=result.get("focus_vrn"),
        )
    return jsonify(item)


@app.route("/api/history/<int:row_id>", methods=["DELETE"])
def history_delete(row_id):
    if not history_store.delete_search(row_id):
        return jsonify({"error": "History entry not found."}), 404
    return jsonify({"ok": True})


@app.route("/api/history/<int:row_id>/complete", methods=["POST"])
def history_complete(row_id):
    if not history_store.complete_search(row_id):
        return jsonify({"error": "History entry not found."}), 404
    return jsonify({"ok": True})


@app.route("/api/history/<int:row_id>/dismiss", methods=["POST"])
def history_dismiss(row_id):
    if not history_store.dismiss_search(row_id):
        return jsonify({"error": "History entry not found."}), 404
    return jsonify({"ok": True})


@app.route("/api/history", methods=["DELETE"])
def history_clear():
    history_store.clear_searches()
    return jsonify({"ok": True})


def _find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _existing_instance():
    try:
        port = int(PORT_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    try:
        import requests

        response = requests.get(
            f"http://127.0.0.1:{port}/api/health", timeout=1.5
        )
        if response.status_code == 200 and response.json().get("ok"):
            return port
    except Exception:
        return None
    return None


def _cleanup_port_file():
    try:
        PORT_FILE.unlink()
    except OSError:
        pass


def run_app(port=None, open_browser=True):
    global SERVER

    existing = _existing_instance()
    if existing:
        if open_browser:
            webbrowser.open(f"http://127.0.0.1:{existing}/")
        print(f"Already running at http://127.0.0.1:{existing}/")
        return 0

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        history_store.init_db()
    except Exception:
        logging.exception("Could not open the history database")
        try:
            if history_store.DB_FILE.exists():
                history_store.DB_FILE.replace(
                    history_store.DB_FILE.with_name(
                        history_store.DB_FILE.name + ".corrupt"
                    )
                )
            history_store.init_db()
        except Exception:
            logging.exception("Could not recreate the history database")
    port = port or _find_free_port()
    PORT_FILE.write_text(str(port), encoding="utf-8")
    atexit.register(_cleanup_port_file)

    url = f"http://127.0.0.1:{port}/"
    print(f"gearless app running at {url}")
    print("Use the Quit button in the app to stop the server.")

    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    SERVER = make_server("127.0.0.1", port, app, threaded=True)
    email_monitor.MONITOR.configure_login_callback(
        _start_email_monitor_login,
        _email_monitor_login_status,
    )
    email_monitor.MONITOR.start_if_enabled()
    SERVER.serve_forever()
    return 0


def main():
    parser = argparse.ArgumentParser(description="gearless local web app")
    parser.add_argument("--port", type=int, help="Fixed port (default: random)")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the browser automatically.",
    )
    args = parser.parse_args()

    try:
        return run_app(port=args.port, open_browser=not args.no_browser)
    except Exception:
        details = traceback.format_exc()
        logging.exception("Fatal app error")
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                0,
                "The gearless app could not start.\n\n"
                f"{details[-1500:]}\n\nLog: {LOG_FILE}",
                "gearless",
                0x10,
            )
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
