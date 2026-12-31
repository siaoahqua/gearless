#!/usr/bin/env python3
"""Get and cache the GEARS GraphQL Authorization header.

The GEARS web app logs in through Okta and stores the access token in
localStorage under "okta-token-storage". The app then sends:

    Authorization: Bearer <accessToken>

on GraphQL requests. This module opens a dedicated Chrome profile, fills
the login form when credentials are configured, reads the Okta one-time
code from classic Outlook (or asks for it), and caches the resulting
token.

Credentials come from GEARS_EMAIL / GEARS_PASSWORD, or from
%LOCALAPPDATA%\\GearsToken\\config.json. Use --save-credentials to store
the password encrypted with Windows DPAPI.

Only when the saved token has expired does it open the browser again.
If Okta's session or refresh token is still valid, the app renews
silently and no login is needed.
"""

import argparse
import base64
import getpass
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

START_URL = "https://www.gears.com.sg/accident-reports"
GRAPHQL_MARKER = "/api/graphql"
STORAGE_KEY = "okta-token-storage"
EXPIRY_SKEW_SECONDS = 60
OUTLOOK_LOCK = threading.Lock()

DEFAULT_OTP_SENDER_KEYWORDS = ("okta",)
DEFAULT_OTP_SUBJECT_KEYWORDS = ("one-time", "verification code", "verification", "otp")
OTP_CODE_PATTERN = re.compile(r"following code[^0-9]{0,80}(\d{6})", re.IGNORECASE)
OTP_FALLBACK_PATTERN = re.compile(r"\b(\d{6})\b")

GEARS_HOME_URL = "https://www.gears.com.sg/"
OKTA_BASE_URL = "https://shift-technology.okta.com"
OKTA_CLIENT_ID = "0oa8b4rf4tu999eoJ3l6"
OKTA_REDIRECT_URI = "https://www.gears.com.sg/implicit/callback"
OKTA_SCOPES = "openid profile email"
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)
_OKTA_SETTINGS_CACHE = {}
_BEFORE_BROWSER_LAUNCH = None


def set_before_browser_launch(callback):
    global _BEFORE_BROWSER_LAUNCH
    _BEFORE_BROWSER_LAUNCH = callback



def _data_dir():
    override = os.environ.get("GEARLESS_DATA_DIR") or os.environ.get(
        "GEARS_DATA_DIR"
    )
    if override:
        return Path(override)

    base = os.environ.get("LOCALAPPDATA")
    root = Path(base) if base else Path.home() / ".local" / "share"
    new_dir = root / "gearless"
    old_dir = root / "GearsToken"

    if not new_dir.exists() and old_dir.exists():
        try:
            old_dir.rename(new_dir)
        except OSError:
            # The old Chrome profile may be locked. Copy the small files
            # first, then try the profile separately.
            try:
                new_dir.mkdir(parents=True, exist_ok=True)
                for name in ("token.json", "config.json", "history.db"):
                    source = old_dir / name
                    if source.exists():
                        shutil.copy2(source, new_dir / name)
                profile = old_dir / "chrome-profile"
                if profile.exists():
                    shutil.copytree(profile, new_dir / "chrome-profile")
            except OSError:
                pass
    return new_dir


DATA_DIR = _data_dir()
CACHE_FILE = DATA_DIR / "token.json"
CONFIG_FILE = DATA_DIR / "config.json"
PROFILE_DIR = DATA_DIR / "chrome-profile"


def _jwt_exp(token):
    """Read the exp claim from a JWT without verifying it."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
        exp = data.get("exp")
        return int(exp) if exp else None
    except Exception:
        return None


def _normalize_expiry(value, token):
    if isinstance(value, (int, float)):
        value = int(value)
        # Okta normally uses seconds; tolerate milliseconds.
        if value > 10_000_000_000:
            value //= 1000
        return value
    return _jwt_exp(token)


def _token_info_from_storage(raw):
    """Parse localStorage["okta-token-storage"] into a cache record."""
    data = json.loads(raw)
    access = data.get("accessToken") or data.get("token") or {}
    token = access.get("accessToken")
    if not token:
        return None
    refresh = (data.get("refreshToken") or {}).get("refreshToken")
    return {
        "authorization": f"Bearer {token}",
        "access_token": token,
        "expires_at": _normalize_expiry(access.get("expiresAt"), token),
        "refresh_token": refresh,
        "source": "storage",
        "saved_at": int(time.time()),
    }


def _load_cache():
    try:
        with open(CACHE_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not data.get("authorization"):
        return None
    return data


def _is_valid(cached):
    if not cached or not cached.get("authorization"):
        return False
    expires_at = cached.get("expires_at")
    if not expires_at:
        token = cached.get("access_token")
        expires_at = _jwt_exp(token) if token else None
    if not expires_at:
        # No expiry information: let the API decide.
        return True
    return time.time() + EXPIRY_SKEW_SECONDS < int(expires_at)


def _save_cache(info):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "authorization": info["authorization"],
        "access_token": info.get("access_token"),
        "expires_at": info.get("expires_at"),
        "refresh_token": info.get("refresh_token"),
        "source": info.get("source"),
        "saved_at": int(time.time()),
    }
    tmp = CACHE_FILE.with_name(CACHE_FILE.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, CACHE_FILE)
    try:
        os.chmod(CACHE_FILE, 0o600)
    except OSError:
        pass
    return payload


def _load_config():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_config(config):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_name(CONFIG_FILE.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2)
    os.replace(tmp, CONFIG_FILE)
    try:
        os.chmod(CONFIG_FILE, 0o600)
    except OSError:
        pass


def _dpapi_encrypt(text):
    try:
        import win32crypt
    except Exception as exc:
        raise RuntimeError(
            "pywin32 is required to encrypt the password. "
            "Install it with: python -m pip install pywin32"
        ) from exc
    blob = win32crypt.CryptProtectData(
        text.encode("utf-8"), "GEARS login", None, None, None, 0
    )
    return base64.b64encode(blob).decode("ascii")


def _dpapi_decrypt(value):
    import win32crypt

    _description, data = win32crypt.CryptUnprotectData(
        base64.b64decode(value), None, None, None, 0
    )
    return data.decode("utf-8")


def _mask_email(email):
    if not email or "@" not in email:
        return email or ""
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        local = local[:1] + "*"
    else:
        local = local[0] + "*" * (len(local) - 2) + local[-1]
    return f"{local}@{domain}"


def _load_credentials(config=None):
    config = config if config is not None else _load_config()
    email = os.environ.get("GEARS_EMAIL") or config.get("email")
    password = os.environ.get("GEARS_PASSWORD")
    if not password:
        if config.get("password"):
            password = config["password"]
        elif config.get("password_dpapi"):
            try:
                password = _dpapi_decrypt(config["password_dpapi"])
            except Exception as exc:
                print(
                    f"Could not decrypt the saved password: {exc}",
                    file=sys.stderr,
                )
                password = None
    if email and password:
        return email, password
    return None


def _save_credentials(email, password):
    config = _load_config()
    config["email"] = email
    config["password_dpapi"] = _dpapi_encrypt(password)
    config.pop("password", None)
    _save_config(config)


def _keyword_list(value, default):
    if isinstance(value, str):
        return [value.lower()]
    if isinstance(value, (list, tuple)):
        return [str(item).lower() for item in value]
    return [str(item).lower() for item in default]


def _strip_html(raw):
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return html.unescape(text)


def _extract_otp_code(text):
    match = OTP_CODE_PATTERN.search(text)
    if match:
        return match.group(1)
    match = OTP_FALLBACK_PATTERN.search(text)
    return match.group(1) if match else None


class OtpError(RuntimeError):
    """The OTP could not be read from Outlook."""


USED_OTP_ENTRY_IDS = set()


def _move_okta_email_to_trash(item, namespace):
    """Best-effort move of a used Okta OTP mail to Deleted Items."""
    try:
        import email_monitor

        if not email_monitor.move_okta_email_to_trash_enabled():
            return
    except Exception:
        return
    try:
        trash = namespace.GetDefaultFolder(3)
        item.Move(trash)
        print("Moved Okta verification email to trash.", file=sys.stderr)
    except Exception as exc:
        print(
            f"Could not move Okta verification email to trash: {exc}",
            file=sys.stderr,
        )


def _outlook_epoch(value):
    """Convert an Outlook ReceivedTime to a local epoch.

    Outlook returns local wall-clock time but can attach a bogus UTC
    tzinfo. Using .timestamp() directly then shifts the value by the
    local UTC offset, which made old OTP emails look like they were in
    the future. Treat the wall-clock components as local time instead.
    """
    try:
        if getattr(value, "tzinfo", None) is not None:
            value = value.replace(tzinfo=None)
        return float(value.timestamp())
    except Exception:
        return float(time.mktime(value.timetuple()))


def _get_otp_from_outlook(
    since_ts, timeout=180, exclude_ids=None, config=None, poll_interval=2.0
):
    """Poll classic Outlook for the newest Okta one-time code."""
    try:
        import pythoncom
        import win32com.client
    except Exception as exc:
        raise OtpError(
            "pywin32 is required for Outlook access. "
            "Install it with: python -m pip install pywin32"
        ) from exc

    config = config if config is not None else _load_config()
    exclude_ids = exclude_ids or set()
    sender_keywords = _keyword_list(
        config.get("otp_sender_contains"), DEFAULT_OTP_SENDER_KEYWORDS
    )
    subject_keywords = _keyword_list(
        config.get("otp_subject_contains"), DEFAULT_OTP_SUBJECT_KEYWORDS
    )

    pythoncom.CoInitialize()
    OUTLOOK_LOCK.acquire()
    try:
        try:
            outlook = win32com.client.Dispatch("Outlook.Application")
            namespace = outlook.GetNamespace("MAPI")
        except Exception as exc:
            raise OtpError(f"Could not open classic Outlook: {exc}") from exc

        folders = []
        for folder_id, name in ((6, "Inbox"), (23, "Junk")):
            try:
                folders.append((name, namespace.GetDefaultFolder(folder_id)))
            except Exception:
                continue

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for folder_name, folder in folders:
                try:
                    items = folder.Items
                    items.Sort("[ReceivedTime]", True)
                    total = items.Count
                except Exception:
                    continue

                for index in range(1, min(total, 30) + 1):
                    try:
                        item = items.Item(index)
                        received_ts = _outlook_epoch(item.ReceivedTime)
                    except Exception:
                        continue
                    if received_ts < since_ts:
                        break

                    try:
                        entry_id = str(item.EntryID)
                    except Exception:
                        entry_id = ""
                    if entry_id and entry_id in exclude_ids:
                        continue

                    sender = " ".join(
                        str(getattr(item, attribute, "") or "")
                        for attribute in ("SenderName", "SenderEmailAddress")
                    ).lower()
                    subject = str(getattr(item, "Subject", "") or "").lower()

                    if sender_keywords and not any(
                        keyword in sender for keyword in sender_keywords
                    ):
                        continue
                    if subject_keywords and not any(
                        keyword in subject for keyword in subject_keywords
                    ):
                        continue

                    body = ""
                    try:
                        body = item.Body or ""
                    except Exception:
                        pass
                    if not body:
                        try:
                            body = _strip_html(item.HTMLBody or "")
                        except Exception:
                            body = ""

                    code = _extract_otp_code(body)
                    if code:
                        received_display = time.strftime(
                            "%Y-%m-%d %H:%M:%S", time.localtime(received_ts)
                        )
                        print(
                            f"Using OTP {code} from {folder_name} email "
                            f"received at {received_display}.",
                            file=sys.stderr,
                        )
                        _move_okta_email_to_trash(item, namespace)
                        return code, entry_id

            time.sleep(poll_interval)

        raise OtpError(
            "No matching OTP email appeared in classic Outlook. "
            "Check that classic Outlook is receiving the Okta mail."
        )
    finally:
        try:
            OUTLOOK_LOCK.release()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _kill_profile_browsers():
    """Close leftover Chrome/Edge processes still holding our profile."""
    if sys.platform != "win32":
        return
    profile = str(PROFILE_DIR).replace("'", "''")
    script = (
        "Get-CimInstance Win32_Process | "
        f"Where-Object {{ $_.CommandLine -like '*{profile}*' }} | "
        "ForEach-Object { & taskkill.exe /PID $_.ProcessId /T /F | Out-Null }"
    )
    try:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-Command",
                script,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except Exception:
        pass


def _try_launch_channels(playwright, kwargs, failures):
    for channel in ("msedge", "chrome"):
        try:
            return playwright.chromium.launch_persistent_context(
                channel=channel, **kwargs
            )
        except Exception as exc:
            first_line = (str(exc) or exc.__class__.__name__).splitlines()[0]
            failures.append(f"{channel}: {first_line[:250]}")
    return None


def _launch_context(playwright, headless):
    if _BEFORE_BROWSER_LAUNCH is not None:
        try:
            _BEFORE_BROWSER_LAUNCH()
        except Exception:
            pass
    kwargs = {
        "user_data_dir": str(PROFILE_DIR),
        "headless": headless,
        "viewport": {"width": 1280, "height": 900},
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--no-first-run",
            "--no-default-browser-check",
        ],
    }
    failures = []
    context = _try_launch_channels(playwright, kwargs, failures)
    if context is not None:
        return context
    # A crashed/previous app session can leave Chrome/Edge holding the
    # dedicated profile. Clear only processes using our profile, then retry.
    _kill_profile_browsers()
    context = _try_launch_channels(playwright, kwargs, failures)
    if context is not None:
        return context
    # Last resort: Playwright's bundled Chromium.
    try:
        return playwright.chromium.launch_persistent_context(**kwargs)
    except Exception as exc:
        first_line = (str(exc) or exc.__class__.__name__).splitlines()[0]
        failures.append(f"bundled: {first_line[:250]}")
        raise RuntimeError(
            "Could not start the GEARS browser. Close any leftover gearless "
            "browser window and try again. " + " | ".join(failures)
        ) from exc


class LoginError(RuntimeError):
    """The automatic login could not be completed."""


def _okta_settings():
    """Read the current Okta settings from the GEARS page, with defaults."""
    if _OKTA_SETTINGS_CACHE:
        return _OKTA_SETTINGS_CACHE
    settings = {
        "base_url": OKTA_BASE_URL,
        "client_id": OKTA_CLIENT_ID,
        "redirect_uri": OKTA_REDIRECT_URI,
    }
    try:
        response = requests.get(
            GEARS_HOME_URL,
            headers={"User-Agent": BROWSER_USER_AGENT},
            timeout=15,
        )
        text = response.text or ""
        match = re.search(r'clientId:\s*template\("([^"]+)"', text)
        if match:
            settings["client_id"] = match.group(1)
        match = re.search(r'authUri:\s*template\("([^"]+)"', text)
        if match:
            settings["base_url"] = match.group(1).rstrip("/")
        match = re.search(r'redirectUri:\s*corpTemplate\("([^"]+)"', text)
        if match:
            settings["redirect_uri"] = (
                match.group(1).rstrip("/") + "/implicit/callback"
            )
    except Exception as exc:
        print(f"Could not read GEARS auth settings: {exc}", file=sys.stderr)
    _OKTA_SETTINGS_CACHE.update(settings)
    return _OKTA_SETTINGS_CACHE


def _okta_headers():
    return {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": "https://www.gears.com.sg",
        "Referer": "https://www.gears.com.sg/",
        "User-Agent": BROWSER_USER_AGENT,
    }


def _okta_error(data, default="Login failed"):
    if not isinstance(data, dict):
        return default
    summary = (
        data.get("errorSummary")
        or data.get("error_description")
        or data.get("error")
        or default
    )
    causes = data.get("errorCauses") or []
    details = []
    for cause in causes[:2]:
        if isinstance(cause, dict):
            details.append(
                str(
                    cause.get("errorSummary")
                    or cause.get("message")
                    or cause
                )
            )
        else:
            details.append(str(cause))
    if details:
        summary = f"{summary} ({'; '.join(details)})"
    return str(summary)


def _okta_json(session, method, url, payload=None):
    try:
        response = session.request(
            method,
            url,
            json=payload,
            headers=_okta_headers(),
            timeout=30,
        )
    except requests.RequestException as exc:
        raise LoginError(f"Could not reach Okta: {exc}") from exc
    try:
        data = response.json()
    except ValueError as exc:
        raise LoginError(
            f"Okta returned HTTP {response.status_code}: {response.text[:300]}"
        ) from exc
    if response.status_code >= 400 or (
        isinstance(data, dict)
        and data.get("errorCode")
        and not data.get("status")
    ):
        raise LoginError(_okta_error(data))
    return data


def _find_email_factor(data):
    factors = (data.get("_embedded") or {}).get("factors") or []
    for factor in factors:
        if str(factor.get("factorType") or "").lower() != "email":
            continue
        verify = ((factor.get("_links") or {}).get("verify") or {}).get(
            "href"
        )
        if verify:
            return factor
    return None


def _request_email_code(session, data):
    state = data.get("stateToken")
    factor = _find_email_factor(data)
    if not factor:
        raise LoginError(
            "This account uses an MFA method that browserless login does "
            "not support. Use Browser login once."
        )
    verify_url = factor["_links"]["verify"]["href"]
    requested_at = time.time()
    response = _okta_json(
        session,
        "POST",
        verify_url,
        {"stateToken": state, "passCode": ""},
    )
    if response.get("status") == "SUCCESS" and response.get("sessionToken"):
        return response["sessionToken"], None, None
    if response.get("status") not in ("MFA_CHALLENGE", "MFA_REQUIRED"):
        raise LoginError(
            _okta_error(response, "Could not send the email code.")
        )
    state = response.get("stateToken") or state
    verify_url = (
        ((response.get("_links") or {}).get("verify") or {}).get("href")
        or verify_url
    )
    return None, state, (verify_url, requested_at)


def _direct_session_token(
    session, data, prompt_otp, config, otp_mode, otp_timeout
):
    status = data.get("status")
    if status == "SUCCESS" and data.get("sessionToken"):
        print("Login complete.", file=sys.stderr)
        return data["sessionToken"]
    if status not in ("MFA_REQUIRED", "MFA_CHALLENGE"):
        raise LoginError(_okta_error(data, f"Unexpected login state: {status}"))

    if status == "MFA_REQUIRED":
        print("Okta is asking for an email code.", file=sys.stderr)
        session_token, state, context = _request_email_code(session, data)
        if session_token:
            print("Login complete.", file=sys.stderr)
            return session_token
    else:
        state = data.get("stateToken")
        verify_url = (
            ((data.get("_links") or {}).get("verify") or {}).get("href")
        )
        if not state or not verify_url:
            raise LoginError("Okta did not provide an MFA verification link.")
        context = (verify_url, time.time())
        print("Okta is asking for a one-time code.", file=sys.stderr)

    verify_url, requested_at = context
    code = None
    if otp_mode in ("auto", "outlook"):
        try:
            print(
                "Looking for the Okta code in classic Outlook...",
                file=sys.stderr,
            )
            code, entry_id = _get_otp_from_outlook(
                since_ts=requested_at - 30,
                timeout=min(30, max(10, otp_timeout)),
                exclude_ids=USED_OTP_ENTRY_IDS,
                config=config,
            )
            if entry_id:
                USED_OTP_ENTRY_IDS.add(entry_id)
        except Exception as exc:
            print(f"Outlook OTP lookup failed: {exc}", file=sys.stderr)

    for _attempt in range(3):
        if not code:
            if prompt_otp is not None:
                code = prompt_otp()
            else:
                code = getpass.getpass("Enter the OTP sent to Outlook: ")
            code = (code or "").strip()
        if not code:
            raise LoginError("No OTP provided.")
        print("Checking the one-time code...", file=sys.stderr)
        response = _okta_json(
            session,
            "POST",
            verify_url,
            {"stateToken": state, "passCode": code},
        )
        if response.get("status") == "SUCCESS" and response.get(
            "sessionToken"
        ):
            print("Login complete.", file=sys.stderr)
            return response["sessionToken"]
        state = response.get("stateToken") or state
        verify_url = (
            ((response.get("_links") or {}).get("verify") or {}).get("href")
            or verify_url
        )
        print(
            "OTP rejected: "
            + _okta_error(response, "The one-time code was not accepted."),
            file=sys.stderr,
        )
        code = None

    raise LoginError("The one-time code was not accepted after several attempts.")


def _exchange_session_token(session, session_token):
    settings = _okta_settings()
    base = settings["base_url"].rstrip("/")
    state = secrets.token_urlsafe(16)
    nonce = secrets.token_urlsafe(16)
    params = {
        "client_id": settings["client_id"],
        "redirect_uri": settings["redirect_uri"],
        "response_type": "id_token token",
        "scope": OKTA_SCOPES,
        "state": state,
        "nonce": nonce,
        "prompt": "none",
        "sessionToken": session_token,
        "response_mode": "fragment",
    }
    try:
        response = session.get(
            f"{base}/oauth2/default/v1/authorize",
            params=params,
            headers={
                "User-Agent": BROWSER_USER_AGENT,
                "Accept": "text/html,application/xhtml+xml",
            },
            timeout=30,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise LoginError(f"Could not get the GEARS token: {exc}") from exc

    location = response.headers.get("Location", "")
    if not location:
        raise LoginError(
            "Okta did not return a token redirect "
            f"(HTTP {response.status_code}): {response.text[:300]}"
        )
    fragment = parse_qs(urlparse(location).fragment)
    if fragment.get("error"):
        raise LoginError(
            "Okta: "
            + str((fragment.get("error_description") or fragment["error"])[0])
        )
    returned_state = (fragment.get("state") or [None])[0]
    if returned_state and returned_state != state:
        raise LoginError("Okta returned an unexpected login state.")
    access_token = (fragment.get("access_token") or [None])[0]
    if not access_token:
        raise LoginError("Okta did not return an access token.")
    expires_at = _jwt_exp(access_token)
    if not expires_at:
        expires_in = (fragment.get("expires_in") or [None])[0]
        try:
            expires_at = int(time.time()) + int(expires_in)
        except (TypeError, ValueError):
            expires_at = int(time.time()) + 3600
    return {
        "authorization": f"Bearer {access_token}",
        "access_token": access_token,
        "expires_at": expires_at,
        "refresh_token": None,
        "source": "authn",
    }


def _direct_login(credentials, prompt_otp, config, otp_mode, otp_timeout):
    username, password = credentials
    settings = _okta_settings()
    base = settings["base_url"].rstrip("/")
    print(f"Logging in as {_mask_email(username)}...", file=sys.stderr)
    session = requests.Session()
    session.headers.update({"User-Agent": BROWSER_USER_AGENT})
    data = _okta_json(
        session,
        "POST",
        f"{base}/api/v1/authn",
        {"username": username, "password": password},
    )
    session_token = _direct_session_token(
        session,
        data,
        prompt_otp=prompt_otp,
        config=config,
        otp_mode=otp_mode,
        otp_timeout=otp_timeout,
    )
    info = _exchange_session_token(session, session_token)
    print("Browserless GEARS login complete.", file=sys.stderr)
    return info


def _read_token_info(page):
    try:
        raw = page.evaluate(
            f"localStorage.getItem({STORAGE_KEY!r}) || "
            f"sessionStorage.getItem({STORAGE_KEY!r})"
        )
    except Exception:
        return None
    if not raw:
        return None
    try:
        return _token_info_from_storage(raw)
    except Exception:
        return None


def _find_mfa_input(page):
    label = page.get_by_label(
        re.compile(r"multi-factor authentication code", re.IGNORECASE)
    )
    for index in range(label.count()):
        item = label.nth(index)
        try:
            if item.is_visible():
                return item
        except Exception:
            pass

    confirm = page.get_by_role("button", name=re.compile(r"^confirm$", re.IGNORECASE))
    confirm_visible = False
    for index in range(confirm.count()):
        try:
            if confirm.nth(index).is_visible():
                confirm_visible = True
                break
        except Exception:
            pass
    if not confirm_visible:
        return None

    email_input = page.locator('input[name="email"]')
    for index in range(email_input.count()):
        try:
            if email_input.nth(index).is_visible():
                return None
        except Exception:
            pass

    for selector in (
        'input[type="text"]',
        'input[type="tel"]',
        'input[inputmode="numeric"]',
        "input:not([type])",
    ):
        locator = page.locator(selector)
        for index in range(locator.count()):
            item = locator.nth(index)
            try:
                if item.is_visible():
                    return item
            except Exception:
                pass
    return None


def _find_email_factor_button(page):
    for pattern in (
        re.compile(r"get code by email", re.IGNORECASE),
        re.compile(r"^email$", re.IGNORECASE),
    ):
        locator = page.get_by_role("button", name=pattern)
        for index in range(locator.count()):
            item = locator.nth(index)
            try:
                if item.is_visible():
                    return item
            except Exception:
                pass
    return None


def _find_confirm_button(page):
    locator = page.get_by_role("button", name=re.compile(r"^confirm$", re.IGNORECASE))
    for index in range(locator.count()):
        item = locator.nth(index)
        try:
            if item.is_visible():
                return item
        except Exception:
            pass
    return None


def _visible_login_error(page):
    for pattern in (
        re.compile(r"invalid", re.IGNORECASE),
        re.compile(r"incorrect", re.IGNORECASE),
        re.compile(r"unable to", re.IGNORECASE),
        re.compile(r"authentication failed", re.IGNORECASE),
        re.compile(r"login failed", re.IGNORECASE),
    ):
        locator = page.get_by_text(pattern)
        for index in range(locator.count()):
            item = locator.nth(index)
            try:
                if item.is_visible():
                    return item.inner_text().strip()
            except Exception:
                pass
    return None


def _wait_for_mfa_or_token(page, timeout=45):
    deadline = time.monotonic() + timeout
    clicked_factor = False
    while time.monotonic() < deadline:
        info = _read_token_info(page)
        if info and _is_valid(info):
            return "token", None

        mfa_input = _find_mfa_input(page)
        if mfa_input:
            return "mfa", mfa_input

        if not clicked_factor:
            factor = _find_email_factor_button(page)
            if factor:
                factor.click()
                clicked_factor = True
                page.wait_for_timeout(1000)
                continue

        error = _visible_login_error(page)
        if error:
            raise LoginError(f"Login failed: {error[:200]}")

        page.wait_for_timeout(500)
    return "timeout", None


def _wait_for_token(page, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        info = _read_token_info(page)
        if info and _is_valid(info):
            return True
        error = _visible_login_error(page)
        if error:
            raise LoginError(f"OTP was rejected: {error[:200]}")
        page.wait_for_timeout(500)
    return False


def _perform_login(
    page,
    email,
    password,
    otp_mode="auto",
    otp_timeout=180,
    config=None,
    prompt_otp=None,
):
    print(f"Logging in as {_mask_email(email)}...", file=sys.stderr)

    page.locator('input[name="email"]').first.fill(email)
    page.locator('input[type="password"]').first.fill(password)

    login_button = page.get_by_role(
        "button", name=re.compile(r"^login$", re.IGNORECASE)
    ).first
    if login_button.count() == 0:
        login_button = page.locator('button[type="submit"]').first
    login_button.click()
    otp_requested_at = time.time()

    state, mfa_input = _wait_for_mfa_or_token(page, timeout=45)
    if state == "token":
        print("Login complete.", file=sys.stderr)
        return
    if state != "mfa":
        raise LoginError("Login did not reach the verification-code screen.")

    print("Okta is asking for a one-time code.", file=sys.stderr)
    code = None
    if otp_mode in ("auto", "outlook"):
        try:
            print("Looking for the Okta code in classic Outlook...", file=sys.stderr)
            code, entry_id = _get_otp_from_outlook(
                since_ts=otp_requested_at - 3,
                timeout=otp_timeout,
                exclude_ids=USED_OTP_ENTRY_IDS,
                config=config,
            )
            if entry_id:
                USED_OTP_ENTRY_IDS.add(entry_id)
        except Exception as exc:
            print(f"Outlook OTP lookup failed: {exc}", file=sys.stderr)

    info = _read_token_info(page)
    if info and _is_valid(info):
        print("Login complete.", file=sys.stderr)
        return

    if not code:
        if prompt_otp is not None:
            code = prompt_otp()
        else:
            code = getpass.getpass("Enter the OTP sent to Outlook: ")
        code = (code or "").strip()
        if code:
            print(f"Using manually entered OTP {code}.", file=sys.stderr)
    if not code:
        raise LoginError("No OTP provided.")

    try:
        if not mfa_input.is_visible():
            info = _read_token_info(page)
            if info and _is_valid(info):
                print("Login complete.", file=sys.stderr)
                return
    except Exception:
        pass

    mfa_input.fill(code)
    confirm = _find_confirm_button(page)
    if not confirm:
        raise LoginError("Could not find the Confirm button on the OTP screen.")
    confirm.click()

    if _wait_for_token(page, timeout=45):
        print("Login complete.", file=sys.stderr)
        return
    raise LoginError("The OTP was not accepted or the login did not complete.")


def _attempt_auto_login(
    page, credentials, otp_mode, otp_timeout, config, prompt_otp=None
):
    email, password = credentials
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        info = _read_token_info(page)
        if info and _is_valid(info):
            return

        email_input = page.locator('input[name="email"]')
        for index in range(email_input.count()):
            item = email_input.nth(index)
            try:
                visible = item.is_visible()
            except Exception:
                visible = False
            if visible:
                try:
                    _perform_login(
                        page,
                        email,
                        password,
                        otp_mode=otp_mode,
                        otp_timeout=otp_timeout,
                        config=config,
                        prompt_otp=prompt_otp,
                    )
                except Exception as exc:
                    print(f"Automatic login failed: {exc}", file=sys.stderr)
                    print(
                        "Complete the login manually in the Chrome window.",
                        file=sys.stderr,
                    )
                return

        try:
            page.wait_for_timeout(500)
        except Exception:
            time.sleep(0.5)


def _capture_with_browser(
    cdp_url=None,
    headless=False,
    timeout=600,
    auto_login=True,
    credentials=None,
    otp_mode="auto",
    otp_timeout=180,
    config=None,
    prompt_otp=None,
):
    """Open the site and return the Authorization value once it appears."""
    from playwright.sync_api import sync_playwright

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    state = {}
    playwright = sync_playwright().start()
    context = None
    owns_context = False

    try:
        if cdp_url:
            browser = playwright.chromium.connect_over_cdp(cdp_url)
            if browser.contexts:
                context = browser.contexts[0]
            else:
                context = browser.new_context()
            # Open a new tab so an existing tab is not navigated away.
            page = context.new_page()
        else:
            context = _launch_context(playwright, headless)
            owns_context = True
            page = context.pages[0] if context.pages else context.new_page()

        def on_request(request):
            if GRAPHQL_MARKER not in request.url:
                return
            try:
                headers = request.all_headers()
            except Exception:
                headers = request.headers
            auth = {key.lower(): value for key, value in headers.items()}.get(
                "authorization"
            )
            if auth:
                state.setdefault("authorization", auth)
                state.setdefault("source", "network")
                state.setdefault("saved_at", int(time.time()))

        page.on("request", on_request)

        try:
            page.goto(START_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception:
            # Okta redirects can interrupt the initial navigation.
            pass

        if cdp_url:
            print("Attached to Chrome at " + cdp_url, file=sys.stderr)
        else:
            print(f"Using Chrome profile: {PROFILE_DIR}", file=sys.stderr)

        if auto_login and credentials:
            try:
                _attempt_auto_login(
                    page,
                    credentials,
                    otp_mode,
                    otp_timeout,
                    config,
                    prompt_otp=prompt_otp,
                )
            except Exception as exc:
                if "closed" in (str(exc) or "").lower():
                    raise RuntimeError(
                        "The browser window was closed before login finished. "
                        "Try again."
                    ) from exc
                raise
        elif auto_login:
            print(
                "No saved credentials; log in manually in the Chrome window.",
                file=sys.stderr,
            )
        elif not headless:
            print(
                "Automatic login is disabled; log in manually in the Chrome window.",
                file=sys.stderr,
            )

        print(
            f"Waiting up to {timeout} seconds for a GEARS GraphQL token...",
            file=sys.stderr,
        )

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if state.get("authorization"):
                break
            try:
                closed = page.is_closed()
            except Exception:
                closed = True
            if closed:
                raise RuntimeError(
                    "The browser window was closed before a token was captured."
                )

            raw = None
            try:
                raw = page.evaluate(
                    f"localStorage.getItem({STORAGE_KEY!r}) || "
                    f"sessionStorage.getItem({STORAGE_KEY!r})"
                )
            except Exception:
                pass

            if raw:
                try:
                    info = _token_info_from_storage(raw)
                except Exception:
                    info = None
                if info and _is_valid(info):
                    for key, value in info.items():
                        state.setdefault(key, value)
                    break

            try:
                page.wait_for_timeout(1000)
            except Exception:
                time.sleep(1)

        if not state.get("authorization"):
            raise TimeoutError(
                f"No token captured within {timeout} seconds. "
                "Run again and complete the login in the Chrome window."
            )

        # Enrich a network-captured token with expiry/refresh details.
        try:
            raw = page.evaluate(
                f"localStorage.getItem({STORAGE_KEY!r}) || "
                f"sessionStorage.getItem({STORAGE_KEY!r})"
            )
            if raw:
                info = _token_info_from_storage(raw)
                if info and _is_valid(info):
                    state.update(info)
        except Exception:
            pass

        if not state.get("expires_at") and state.get("authorization"):
            token_value = state["authorization"]
            if token_value.lower().startswith("bearer "):
                token_value = token_value[7:].strip()
            state["expires_at"] = _jwt_exp(token_value)

        return state
    finally:
        if owns_context and context is not None:
            try:
                context.close()
            except Exception:
                pass
        try:
            playwright.stop()
        except Exception:
            pass


def get_authorization(
    force=False,
    cdp_url=None,
    headless=False,
    timeout=600,
    auto_login=True,
    otp_mode="auto",
    otp_timeout=180,
    credentials=None,
    prompt_otp=None,
    browser=False,
):
    """Return the Authorization header.

    The normal path is browserless:
    Okta password auth -> email code -> OAuth access token.

    Pass browser=True to force the older Chrome-window flow.
    """
    if not force:
        cached = _load_cache()
        if _is_valid(cached):
            return cached["authorization"]

    config = _load_config()
    if auto_login and credentials is None:
        credentials = _load_credentials(config)

    if auto_login and credentials and not browser:
        try:
            info = _direct_login(
                credentials,
                prompt_otp=prompt_otp,
                config=config,
                otp_mode=otp_mode,
                otp_timeout=otp_timeout,
            )
            return _save_cache(info)["authorization"]
        except LoginError as exc:
            print(f"Browserless login failed: {exc}", file=sys.stderr)
            raise
        except Exception as exc:
            raise LoginError(str(exc)) from exc

    info = _capture_with_browser(
        cdp_url=cdp_url,
        headless=headless,
        timeout=timeout,
        auto_login=auto_login,
        credentials=credentials,
        otp_mode=otp_mode,
        otp_timeout=otp_timeout,
        config=config,
        prompt_otp=prompt_otp,
    )
    saved = _save_cache(info)
    return saved["authorization"]


def get_authorization_browser(
    force=False,
    cdp_url=None,
    headless=False,
    timeout=600,
    auto_login=True,
    otp_mode="auto",
    otp_timeout=180,
    credentials=None,
    prompt_otp=None,
):
    """Force the old Chrome-window login flow (manual fallback)."""
    if not force:
        cached = _load_cache()
        if _is_valid(cached):
            return cached["authorization"]
    config = _load_config()
    if auto_login and credentials is None:
        credentials = _load_credentials(config)
    info = _capture_with_browser(
        cdp_url=cdp_url,
        headless=headless,
        timeout=timeout,
        auto_login=auto_login,
        credentials=credentials,
        otp_mode=otp_mode,
        otp_timeout=otp_timeout,
        config=config,
        prompt_otp=prompt_otp,
    )
    saved = _save_cache(info)
    return saved["authorization"]


def _format_expiry(expires_at):
    if not expires_at:
        return "unknown"
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(expires_at))
    remaining = int(expires_at - time.time())
    if remaining <= 0:
        return f"{stamp} (expired)"
    minutes = remaining // 60
    return f"{stamp} (in {minutes} min)"


def main():
    parser = argparse.ArgumentParser(
        description="Get the GEARS GraphQL Authorization token."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore the cached token and open the browser to capture a fresh one.",
    )
    parser.add_argument(
        "--print",
        dest="print_token",
        action="store_true",
        help="Print the Authorization value instead of a status line.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show cached token status without opening the browser.",
    )
    parser.add_argument(
        "--cdp",
        metavar="URL",
        help="Attach to an existing Chrome, e.g. http://localhost:9222.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run Chrome headless (only works when the profile is already logged in).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="Seconds to wait for the token (default: 600).",
    )
    parser.add_argument(
        "--save-credentials",
        action="store_true",
        help="Prompt for email/password and save them encrypted with Windows DPAPI.",
    )
    parser.add_argument(
        "--email",
        help="Email address to use when saving credentials.",
    )
    parser.add_argument(
        "--otp",
        choices=("auto", "outlook", "manual"),
        default="auto",
        help="How to obtain the OTP: auto (Outlook then manual), outlook, or manual.",
    )
    parser.add_argument(
        "--otp-timeout",
        type=int,
        default=180,
        help="Seconds to wait for the OTP email (default: 180).",
    )
    parser.add_argument(
        "--no-auto-login",
        action="store_true",
        help="Do not fill the login form automatically.",
    )
    args = parser.parse_args()

    if args.save_credentials:
        email = (args.email or input("Email: ")).strip()
        password = getpass.getpass("Password: ")
        if not email or not password:
            print("Email and password are required.", file=sys.stderr)
            return 1
        try:
            _save_credentials(email, password)
        except Exception as exc:
            print(f"Could not save credentials: {exc}", file=sys.stderr)
            return 1
        print(f"Saved credentials for {_mask_email(email)}.")
        print(f"Config: {CONFIG_FILE}")
        print("The password is encrypted with Windows DPAPI.")
        return 0

    if args.status:
        cached = _load_cache()
        if not cached:
            print("No cached token.")
            return 1
        state = "valid" if _is_valid(cached) else "expired"
        print(f"Cached token: {state}")
        print(f"Expires: {_format_expiry(cached.get('expires_at'))}")
        print(f"Source: {cached.get('source') or 'unknown'}")
        print(f"Cache: {CACHE_FILE}")
        print(f"Config: {CONFIG_FILE}")
        credentials = _load_credentials(_load_config())
        print(
            "Credentials: "
            + (
                _mask_email(credentials[0])
                if credentials
                else "not configured (manual login)"
            )
        )
        return 0

    try:
        token = get_authorization(
            force=args.force,
            cdp_url=args.cdp,
            headless=args.headless,
            timeout=args.timeout,
            auto_login=not args.no_auto_login,
            otp_mode=args.otp,
            otp_timeout=args.otp_timeout,
        )
    except Exception as exc:
        print(f"Could not get the token: {exc}", file=sys.stderr)
        return 1

    if args.print_token:
        print(token)
    else:
        cached = _load_cache() or {}
        print("Authorization token is ready.")
        print(f"Expires: {_format_expiry(cached.get('expires_at'))}")
        print(f"Cache: {CACHE_FILE}")
        print("Use --print to print the full Authorization value.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
