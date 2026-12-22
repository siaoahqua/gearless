#!/usr/bin/env python3
"""Shared GEARS search/token logic for the CLI and the local web app."""

import os
import re
import shutil
import sys
import threading
import time
from datetime import datetime, timedelta

import requests

from gears_nric_search import (
    CLAIM_RECORD_FIELDS,
    HEADERS,
    PERSON_QUERIES,
    SEARCH_MUTATION,
    GRAPHQL_URL,
    AuthError,
    extract_billable_action_id,
)
from gears_token import (
    CACHE_FILE,
    CONFIG_FILE,
    DATA_DIR,
    OUTLOOK_LOCK,
    PROFILE_DIR,
    _is_valid,
    _load_cache,
    _load_config,
    _load_credentials,
    _mask_email,
    _save_config,
    _save_credentials,
    get_authorization,
    get_authorization_browser,
)
from insurer_names import INSURER_NAMES

CHROME_PATHS = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
)
EDGE_PATHS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)
OUTLOOK_PATHS = (
    r"C:\Program Files\Microsoft Office\root\Office16\OUTLOOK.EXE",
    r"C:\Program Files (x86)\Microsoft Office\root\Office16\OUTLOOK.EXE",
)

NATIONAL_ID_WEIGHTS = (2, 7, 6, 5, 4, 3, 2)
NATIONAL_ID_OFFSETS = {
    "S": 0,
    "T": 4,
    "F": 0,
    "G": 4,
    "M": 3,
}
NATIONAL_ID_CHECK_LETTERS = {
    "S": "JZIHGFEDCBA",
    "T": "JZIHGFEDCBA",
    "F": "XWUTRQPNMLK",
    "G": "XWUTRQPNMLK",
    "M": "XWUTRQPNJLK",
}
VRN_WEIGHTS = (9, 4, 5, 4, 3, 2)
VRN_CHECK_LETTERS = "AZYXUTSRPMLKJHGEDCB"

# Only one billable GEARS search may run at a time. This keeps the email
# monitor and a manual search from racing each other on the same account.
SEARCH_LOCK = threading.Lock()

UEN_LOCAL_COMPANY_RE = re.compile(r"^(19|20)\d{2}\d{5}[A-Z]$")
UEN_BUSINESS_RE = re.compile(r"^\d{8}[A-Z]$")
UEN_OTHER_RE = re.compile(r"^[TSR]\d{2}[A-Z]{2}\d{4}[A-Z]$")
WORKPASS_RE = re.compile(r"^\d{9}$")

VEHICLE_QUERIES = [
    (
        "explorationVehicle: details",
        """query explorationVehicle($vrn: String, $billableActionID: Long) {
  exploreVehicle(vrn: $vrn, billableActionID: $billableActionID) {
    vrn
    type
    makeNotInEnum
    make
    makeDescription
    model
    modifyDateUtc
    id
    __typename
  }
}""",
    ),
    (
        "explorationVehicle: owner and NCD",
        """query explorationVehicle($vrn: String, $billableActionID: Long) {
  exploreVehicle(vrn: $vrn, billableActionID: $billableActionID) {
    owner {
      policyObject {
        specializations {
          mapping_PolicyObject_NoClaimsDiscount {
            identifier
            coefficient
            protection
            id
            __typename
          }
          id
          __typename
        }
        id
        __typename
      }
      policy {
        effectiveDateOffset
        expirationDateOffset
        specializations {
          mapping_Policy_Insurer {
            insurer
            id
            __typename
          }
          id
          __typename
        }
        id
        __typename
      }
      id
      __typename
    }
    id
    __typename
  }
}""",
    ),
    (
        "explorationVehicle: accident statistics",
        """query explorationVehicle($vrn: String, $billableActionID: Long) {
  exploreVehicle(vrn: $vrn, billableActionID: $billableActionID) {
    adhocStatistics {
      accidents {
        total
        startDate
        endDate
        id
        __typename
      }
      id
      __typename
    }
    id
    __typename
  }
}""",
    ),
    (
        "explorationVehicle: claimed amounts statistics",
        """query explorationVehicle($vrn: String, $billableActionID: Long) {
  exploreVehicle(vrn: $vrn, billableActionID: $billableActionID) {
    statistics {
      totalClaimedAmountsWhereTheVehicleWasInvolvedAsFirstPartyVehicle
      startDate
      endDate
      id
      __typename
    }
    id
    __typename
  }
}""",
    ),
    (
        "explorationVehicle: policies",
        """query explorationVehicle($vrn: String, $billableActionID: Long) {
  exploreVehicle(vrn: $vrn, billableActionID: $billableActionID) {
    policies {
      id
      referenceCode
      creationChannel
      modifyDateUtc
      effectiveDateOffset
      expirationDateOffset
      specializations {
        mapping_Policy_Insurer {
          insurer
          id
          __typename
        }
        mapping_Policy_Handling {
          policyRemarks
          id
          __typename
        }
        mapping_Policy_Motor {
          type
          id
          __typename
        }
        id
        __typename
      }
      objects {
        id
        links {
          mapping_PolicyObject {
            specializations {
              mapping_PolicyObject_NoClaimsDiscount {
                identifier
                coefficient
                protection
                id
                __typename
              }
              mapping_PolicyObject_Motor_TerminationReason {
                policyObjectTerminationReason
                id
                __typename
              }
              id
              __typename
            }
            id
            __typename
          }
          id
          __typename
        }
        specializations {
          mapping_Object_Motor_VehicleRegistration {
            number
            id
            __typename
          }
          mapping_Object_Motor_Vehicle {
            make
            model
            type
            id
            __typename
          }
          id
          __typename
        }
        id
        __typename
      }
      persons {
        links {
          mapping_PolicyPerson {
            roleEnumIdentifier
            roleEnumValueId
            id
            __typename
          }
          id
          __typename
        }
        specializations {
          mapping_Person_Gears {
            name
            id
            __typename
          }
          mapping_Person_NationalIdentifier {
            nationalIdentifier
            id
            __typename
          }
          id
          __typename
        }
        id
        __typename
      }
      id
      __typename
    }
    id
    __typename
  }
}""",
    ),
    (
        "explorationVehicle: claims",
        """query explorationVehicle($vrn: String, $billableActionID: Long) {
  exploreVehicle(vrn: $vrn, billableActionID: $billableActionID) {
    claims {"""
        + CLAIM_RECORD_FIELDS
        + """    }
    id
    __typename
  }
}""",
    ),
]


def normalize_identifier(value):
    return re.sub(r"[\s-]+", "", str(value or "")).upper()


def national_id_check_letter(digits, series):
    total = sum(
        int(digit) * weight for digit, weight in zip(digits, NATIONAL_ID_WEIGHTS)
    )
    total += NATIONAL_ID_OFFSETS[series]
    return NATIONAL_ID_CHECK_LETTERS[series][total % 11]


def nric_check_letter(digits, series):
    return national_id_check_letter(digits, series)


def classify_national_id(value):
    match = re.fullmatch(r"([STFGM])(\d{7})([A-Z])", value)
    if not match:
        return None
    series, digits, check_letter = match.groups()
    if national_id_check_letter(digits, series) != check_letter:
        return None
    return "NRIC" if series in ("S", "T") else "FIN"


def is_valid_nric(value):
    return classify_national_id(value) is not None


def vrn_check_letter(prefix, digits):
    letters = prefix[-2:]
    if len(letters) == 1:
        letter_values = [0, ord(letters) - 64]
    else:
        letter_values = [ord(letters[0]) - 64, ord(letters[1]) - 64]
    number_values = [int(digit) for digit in digits.zfill(4)]
    total = sum(
        value * weight
        for value, weight in zip(letter_values + number_values, VRN_WEIGHTS)
    )
    return VRN_CHECK_LETTERS[total % 19]


def is_valid_vrn(value):
    match = re.fullmatch(r"([A-Z]{1,3})(\d{1,4})([A-Z])", value)
    if not match:
        return False
    prefix, digits, check_letter = match.groups()
    return vrn_check_letter(prefix, digits) == check_letter


def classify_identifier(value):
    """Return search type, identifier type, and normalized value."""
    normalized = normalize_identifier(value)
    if not normalized:
        raise ValueError("Enter an NRIC, FIN, UEN, Workpass or VRN.")

    national_type = classify_national_id(normalized)
    if national_type:
        return {
            "search_type": "person",
            "identifier_type": national_type,
            "normalized": normalized,
        }

    if is_valid_vrn(normalized):
        identifier_type = (
            "Commercial VRN" if normalized.startswith("G") else "VRN"
        )
        return {
            "search_type": "vehicle",
            "identifier_type": identifier_type,
            "normalized": normalized,
        }

    if UEN_LOCAL_COMPANY_RE.fullmatch(normalized) or UEN_OTHER_RE.fullmatch(
        normalized
    ):
        return {
            "search_type": "person",
            "identifier_type": "UEN",
            "normalized": normalized,
        }

    if UEN_BUSINESS_RE.fullmatch(normalized):
        # Business UEN and Work Permit numbers share this shape.
        return {
            "search_type": "person",
            "identifier_type": "UEN/Workpass",
            "normalized": normalized,
        }

    if WORKPASS_RE.fullmatch(normalized):
        return {
            "search_type": "person",
            "identifier_type": "Workpass",
            "normalized": normalized,
        }

    if re.fullmatch(r"[STFGM]\d{7}[A-Z]", normalized):
        raise ValueError(
            "Invalid NRIC/FIN checksum. Check the number and try again."
        )
    if re.fullmatch(r"[A-Z]{1,3}\d{1,4}[A-Z]", normalized):
        raise ValueError(
            "Invalid VRN checksum. Check the vehicle number and try again."
        )
    raise ValueError(
        "Enter a valid NRIC, FIN, UEN, Workpass or VRN."
    )


def detect_search_type(value):
    """Return ("person"|"vehicle", normalized) or raise ValueError."""
    info = classify_identifier(value)
    return info["search_type"], info["normalized"]


class ApiError(RuntimeError):
    """The GEARS GraphQL API returned an error."""


class SearchDataError(ApiError):
    """A data query failed after the billable search already succeeded.

    The billableActionID is carried so the caller can retry only the free
    data queries instead of charging for a second search.
    """

    def __init__(self, message, billable_action_id, auth=False):
        super().__init__(message)
        self.billable_action_id = billable_action_id
        self.auth = auth


def _progress(progress):
    return progress or (lambda message: print(message, file=sys.stderr))


def graphql_request(
    token,
    operation_name,
    variables,
    query,
    timeout=60,
    retries=0,
    notify=None,
):
    """POST one GraphQL operation.

    Read-only exploration queries can be retried safely. The billable
    BillExplorationSearch mutation must never be retried automatically,
    because an ambiguous timeout could otherwise charge twice.
    """
    headers = dict(HEADERS)
    headers["Authorization"] = token
    payload = {
        "operationName": operation_name,
        "variables": variables,
        "query": query,
    }

    attempts = max(0, int(retries or 0)) + 1
    last_error = None
    for attempt in range(attempts):
        try:
            response = requests.post(
                GRAPHQL_URL, json=payload, headers=headers, timeout=timeout
            )
        except requests.RequestException as exc:
            last_error = exc
            if attempt + 1 < attempts:
                delay = min(2 ** attempt, 10)
                if notify:
                    notify(
                        f"Network error ({exc}); retrying in {delay}s..."
                    )
                time.sleep(delay)
                continue
            raise ApiError(f"Request failed: {exc}") from exc

        status = response.status_code
        if status in (401, 403):
            raise AuthError(
                f"Authentication failed (HTTP {status}).\n"
                + response.text[:1000]
            )

        if status in (429, 500, 502, 503, 504) and attempt + 1 < attempts:
            delay = None
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    delay = float(retry_after)
                except ValueError:
                    delay = None
            if delay is None:
                delay = min(2 ** attempt, 10)
            delay = max(1.0, min(delay, 30.0))
            if notify:
                notify(f"HTTP {status}; retrying in {delay:.0f}s...")
            time.sleep(delay)
            continue

        try:
            body = response.json()
        except ValueError as exc:
            raise ApiError(
                f"HTTP {status} returned non-JSON: {response.text[:500]}"
            ) from exc

        if status != 200:
            raise ApiError(f"HTTP {status}: {str(body)[:1000]}")
        if body.get("errors"):
            raise ApiError("GraphQL errors: " + str(body["errors"])[:2000])
        return body

    raise ApiError(f"Request failed: {last_error}")


def _response_data(responses, label, root):
    for item in responses or []:
        if item.get("label") == label:
            data = (item.get("response") or {}).get("data") or {}
            return data.get(root) or {}
    return {}


def _as_list(value):
    if isinstance(value, dict):
        return [value]
    return value if isinstance(value, list) else []


def _parse_date(value):
    if not value:
        return None
    text = str(value)
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:10], fmt)
        except ValueError:
            continue
    return None


def _format_date(value):
    parsed = _parse_date(value)
    if parsed:
        return parsed.strftime("%d/%m/%Y")
    return str(value)[:10] if value else None


def _parse_local_datetime(value, assume_utc=False):
    """Parse GEARS date strings; convert UTC values to Singapore local."""
    text = str(value or "").strip()
    if not text:
        return None
    match = re.match(
        r"^(\d{2})/(\d{2})/(\d{4})"
        r"(?:T(\d{2}):(\d{2})(?::(\d{2}))?)?(.*)$",
        text,
    )
    if not match:
        parsed = _parse_date(text)
        return parsed
    day, month, year, hh, mm, ss, suffix = match.groups()
    try:
        parsed = datetime(
            int(year),
            int(month),
            int(day),
            int(hh or 0),
            int(mm or 0),
            int(ss or 0),
        )
    except ValueError:
        return None
    suffix = (suffix or "").strip()
    if assume_utc and (not suffix or suffix.upper() == "Z"):
        parsed = parsed + timedelta(hours=8)
    return parsed


def _format_local_date(value, assume_utc=False):
    parsed = _parse_local_datetime(value, assume_utc=assume_utc)
    if parsed:
        return parsed.strftime("%d/%m/%Y")
    return str(value)[:10] if value else None


def _format_local_datetime(value, assume_utc=False):
    parsed = _parse_local_datetime(value, assume_utc=assume_utc)
    if parsed:
        return parsed.strftime("%d/%m/%Y %H:%M")
    return str(value)[:16] if value else None


def _yes_no(value):
    if value is True:
        return "Yes"
    if value is False:
        return "No"
    return "-"


def _format_percent(value):
    if value is None:
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number.is_integer():
        return f"{int(number)} %"
    return f"{number:g} %"


def _format_number(value):
    if value is None:
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:g}"


def _format_currency(value):
    if value is None:
        return "-"
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return str(value)


def _latest_entry(entries):
    entries = _as_list(entries)
    if not entries:
        return {}
    return max(
        entries,
        key=lambda entry: _parse_date(entry.get("startDate"))
        or datetime.min,
    )


def _insurer_name(policy_specializations):
    mapping = (policy_specializations or {}).get("mapping_Policy_Insurer") or {}
    insurer = mapping.get("insurer") or {}
    if isinstance(insurer, dict):
        code = insurer.get("Name")
    else:
        code = str(insurer or "")
    if not code:
        return None
    return INSURER_NAMES.get(code, code)


def _ncd_entries(owner):
    policy_object = owner.get("policyObject") or {}
    specializations = policy_object.get("specializations") or {}
    return _as_list(
        specializations.get("mapping_PolicyObject_NoClaimsDiscount")
    )


def _ncd_by_name(entries, name):
    for entry in entries:
        identifier = entry.get("identifier") or {}
        if isinstance(identifier, dict) and identifier.get("Name") == name:
            return entry
    return {}


def _friendly_vehicle_type(name):
    mapping = {
        "PrivateCar": "Private motor cars",
        "Motorcycle": "Motorcycles and scooters",
        "Commercial": "Light goods vehicles",
        "CommercialVehicle": "Light goods vehicles",
        "GoodsVehicle": "Light goods vehicles",
        "Taxi": "Taxi",
    }
    return mapping.get(name, name or "Unknown")


def classify_vrn_type(vrn):
    """Classify a Singapore vehicle registration by its letter prefix."""
    value = normalize_identifier(vrn)
    match = re.match(r"^([A-Z]+)", value)
    if not match:
        return None
    prefix = match.group(1)

    if prefix == "TP":
        return "Traffic Police motorcycles"
    if prefix == "LTA":
        return "LTA motorcycles"

    if prefix == "A" or (len(prefix) == 2 and prefix[0] == "A"):
        return "Motorcycles and scooters"
    if prefix.startswith("F"):
        return "Motorcycles and scooters"

    if prefix.startswith("TR"):
        return "Trailers"
    if prefix.startswith("G"):
        return "Light goods vehicles"
    if prefix.startswith("Y"):
        return "Heavy goods vehicles (max 2 axles)"
    if prefix.startswith("X"):
        return "Heavy goods vehicles (more than 2 axles)"
    if prefix.startswith("W"):
        return "Tractors and engineering plant"

    if prefix == "E" or (len(prefix) == 2 and prefix[0] == "E"):
        return "Private motor cars"
    if prefix == "S":
        return "Private motor cars"
    if len(prefix) == 2 and prefix[0] == "S":
        if prefix in ("SB", "SC", "SE", "SF"):
            return "Private motor cars"
        if "J" <= prefix[1] <= "Y":
            return "Private motor cars"
        return None
    if len(prefix) == 3 and prefix[0] == "S":
        second, third = prefix[1], prefix[2]
        if second == "B":
            return "Private motor cars"
        if second == "C":
            if third == "A" or "E" <= third <= "R" or "U" <= third <= "Z":
                return "Private motor cars"
            return None
        if second == "D":
            if third in ("A", "B") or "D" <= third <= "Z":
                return "Private motor cars"
            return None
        if second in ("F", "G"):
            return "Private motor cars"
        if second in ("J", "K", "L", "N", "O", "P", "Q", "R", "S"):
            return "Private motor cars"
        if second == "M":
            if third == "A" or "C" <= third <= "Z":
                return "Private motor cars"
            return None
        if second == "T":
            if third in ("A", "B", "D") or "F" <= third <= "Z":
                return "Private motor cars"
            return None
        if second in ("V", "W", "X", "Y"):
            return "Private motor cars"
    return None


def _friendly_claim_type(name):
    mapping = {
        "ReportOnly": "Report only",
        "Insurance": "Insurance",
        "OwnDamage": "Own damage",
        "Own Damage": "Own damage",
        "ThirdParty": "Third party",
        "FirstParty": "First party",
        "Theft": "Theft",
        "Fire": "Fire",
        "Windscreen": "Windscreen",
        "Flood": "Flood",
    }
    text = str(name or "").strip()
    if text in mapping:
        return mapping[text]
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    return text.replace("_", " ").strip().capitalize()


def _name_value(value):
    if isinstance(value, dict):
        return value.get("Name") or value.get("name")
    if isinstance(value, list):
        for item in value:
            name = _name_value(item)
            if name:
                return name
    return value


def _as_items(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _vehicle_make(vehicle):
    vehicle = vehicle or {}
    make = vehicle.get("make")
    if isinstance(make, dict):
        make = make.get("Name") or make.get("name")
    return (
        make
        or vehicle.get("makeDescription")
        or vehicle.get("makeNotInEnum")
        or "-"
    )


def _vehicle_model(vehicle):
    model = (vehicle or {}).get("model")
    if not model:
        return "-"
    text = str(model)
    if "___" in text:
        text = text.split("___", 1)[0]
    return text.strip() or "-"


def _vehicle_type_label(vehicle, vrn=""):
    vehicle_type = (vehicle or {}).get("type")
    if isinstance(vehicle_type, dict):
        vehicle_type = vehicle_type.get("Name") or vehicle_type.get("name")
    if vehicle_type:
        return _friendly_vehicle_type(vehicle_type)
    return classify_vrn_type(vrn) or "-"


def _vehicle_info(vehicle):
    return str(_vehicle_make(vehicle)), str(_vehicle_model(vehicle))


def _person_name_and_nric(person):
    specializations = (person or {}).get("specializations") or {}
    name = (specializations.get("mapping_Person_Gears") or {}).get("name")
    nric = None
    for entry in _as_items(
        specializations.get("mapping_Person_NationalIdentifier")
    ):
        if isinstance(entry, dict) and entry.get("nationalIdentifier"):
            nric = str(entry.get("nationalIdentifier")).strip()
            break
    return (
        str(name).strip() if name else None,
        nric,
    )


def _vehicle_from_policy(policy):
    for obj in _as_items((policy or {}).get("objects")):
        specializations = (obj or {}).get("specializations") or {}
        vehicle = specializations.get("mapping_Object_Motor_Vehicle") or {}
        registrations = _as_items(
            specializations.get("mapping_Object_Motor_VehicleRegistration")
        )
        registrations = [
            reg for reg in registrations if isinstance(reg, dict)
        ]
        if vehicle or registrations:
            return vehicle, registrations
    return {}, []


def _claim_person_entries(claim):
    entries = []
    for person in _as_items((claim or {}).get("persons")):
        name, nric = _person_name_and_nric(person)
        links = ((person or {}).get("links") or {}).get(
            "mapping_ClaimPerson"
        )
        for link in _as_items(links):
            specializations = (link or {}).get("specializations") or {}
            side_value = (
                specializations.get("mapping_ClaimPerson_PartySide") or {}
            ).get("partySide")
            side = None
            if isinstance(side_value, dict):
                side = side_value.get("Name") or side_value.get("name")
            elif side_value:
                side = str(side_value)
            functions = []
            for function in _as_items(
                specializations.get("mapping_ClaimPerson_Function")
            ):
                if not isinstance(function, dict):
                    continue
                functions.append(
                    (
                        function.get("enumIdentifier"),
                        function.get("enumValueId"),
                    )
                )
            entries.append(
                {
                    "name": name,
                    "nric": nric,
                    "side": side,
                    "functions": functions,
                }
            )
    return entries


def _category_label(category_value):
    return {
        1: "Own Damage",
        2: "Third Party",
        3: "Bodily Injury",
        4: "Windscreen",
        5: "Fire/Theft",
        6: "Loss Amount",
    }.get(category_value)


def _friendly_claim_status(status):
    text = str(status or "-").strip()
    if text == "Closed":
        return "Close"
    return text


def _claim_details(claims):
    details = []
    seen = set()
    for claim in claims or []:
        status = _name_value(claim.get("status"))
        claim_type_name = _name_value(claim.get("type"))
        record_type = (
            "accident_report"
            if str(claim_type_name or "") == "ReportOnly"
            else "claim"
        )
        specializations = claim.get("specializations") or {}
        event = (specializations.get("mapping_Claim_Event") or {}).get(
            "eventDateOffset"
        )
        claim_insurer_code = _name_value(
            (specializations.get("mapping_Claim_Insurer") or {}).get(
                "insurer"
            )
        )
        policy = claim.get("policy") or {}
        policy_insurer_code = _name_value(
            (
                (policy.get("specializations") or {}).get(
                    "mapping_Policy_Insurer"
                )
                or {}
            ).get("insurer")
        )
        insurer_code = policy_insurer_code or claim_insurer_code

        category_mapping = specializations.get("mapping_Claim_Category") or {}
        if isinstance(category_mapping, list):
            category_mapping = category_mapping[0] if category_mapping else {}
        category_value = category_mapping.get("categoryEnumValueId")
        try:
            category_value = int(category_value)
        except (TypeError, ValueError):
            category_value = None
        category = _category_label(category_value)

        entries = _claim_person_entries(claim)
        parties = {
            entry.get("side") for entry in entries if entry.get("side")
        }
        party_labels = {
            "FirstParty": "First party",
            "ThirdParty": "Third party",
        }
        party = ", ".join(
            sorted(party_labels.get(name, name) for name in parties)
        )

        driver_name = None
        driver_ic = None
        for entry in entries:
            if entry.get("side") != "FirstParty":
                continue
            is_driver = any(
                identifier == "MotorClaimPersonFunction"
                and str(value) == "3"
                for identifier, value in entry.get("functions") or []
            )
            if is_driver:
                driver_name = entry.get("name") or driver_name
                driver_ic = entry.get("nric") or driver_ic
                if driver_name or driver_ic:
                    break

        owner_name = None
        owner_nric = None
        for person in _as_items(policy.get("persons")):
            links = ((person or {}).get("links") or {}).get(
                "mapping_PolicyPerson"
            )
            is_owner = False
            for link in _as_items(links):
                if not isinstance(link, dict):
                    continue
                if (
                    link.get("roleEnumIdentifier") == "PersonFunction"
                    and str(link.get("roleEnumValueId")) == "1"
                ):
                    is_owner = True
                    break
            if is_owner:
                owner_name, owner_nric = _person_name_and_nric(person)
                break

        vehicle, registrations = _vehicle_from_policy(policy)
        vehicle_vrn = None
        for registration in registrations:
            number = registration.get("number")
            if number:
                vehicle_vrn = str(number).strip()
                break
        make, model = _vehicle_info(vehicle)
        vehicle_type = _vehicle_type_label(vehicle, vehicle_vrn or "")

        incurred_amount = None
        for amount_entry in _as_items(
            specializations.get("mapping_Claim_Amounts")
        ):
            if not isinstance(amount_entry, dict):
                continue
            identifier = amount_entry.get("identifier")
            if isinstance(identifier, dict):
                amount_name = identifier.get("Name")
            else:
                amount_name = identifier
            if amount_name == "ValueClaimed":
                incurred_amount = amount_entry.get("amount")
                break

        handling_date = (
            specializations.get("mapping_Claim_Handling") or {}
        ).get("clientSystemCreateDateOffset")
        handling_parsed = _parse_local_datetime(handling_date)
        claim_year = (
            str(handling_parsed.year) if handling_parsed else "-"
        )

        submission_date = None
        submission_parsed = None
        for version in _as_items(claim.get("versions")):
            if not isinstance(version, dict):
                continue
            raw = version.get("submissionDate")
            parsed = _parse_local_datetime(raw, assume_utc=True)
            if raw and (
                submission_parsed is None
                or (parsed and parsed > submission_parsed)
            ):
                submission_parsed = parsed
                submission_date = raw
        submission_display = (
            _format_local_datetime(submission_date, assume_utc=True) or "-"
        )

        liability_code = None
        liability_percent = None
        for obj in _as_items(claim.get("objects")):
            for link in _as_items(
                ((obj or {}).get("links") or {}).get("mapping_ClaimObject")
            ):
                specializations_obj = (link or {}).get("specializations") or {}
                liability = (
                    specializations_obj.get(
                        "mapping_ClaimObject_Motor_Liability"
                    )
                    or {}
                )
                if liability:
                    liability_code = (
                        liability_code
                        or _name_value(liability.get("liabilityCode"))
                    )
                    if liability_percent is None:
                        liability_percent = liability.get("liabilityPercent")

        matched_reports = []
        for report in _as_items(claim.get("matchedReports")):
            if not isinstance(report, dict) or not report.get(
                "referenceCode"
            ):
                continue
            report_vehicles = []
            for obj in _as_items(
                (report.get("policy") or {}).get("objects")
            ):
                for registration in _as_items(
                    ((obj or {}).get("specializations") or {}).get(
                        "mapping_Object_Motor_VehicleRegistration"
                    )
                ):
                    if isinstance(registration, dict) and registration.get(
                        "number"
                    ):
                        report_vehicles.append(
                            str(registration["number"]).strip()
                        )
            matched_reports.append(
                {
                    "reference": str(report.get("referenceCode")),
                    "vehicle": ", ".join(report_vehicles) or "-",
                }
            )

        purchased_by = []
        for action in _as_items(claim.get("billableActions")):
            identity = (action or {}).get("identity") or {}
            insurer_code = _name_value(
                ((identity.get("insurerEntity") or {}).get("insurer") or {}).get(
                    "insurerCode"
                )
            )
            if insurer_code:
                name = INSURER_NAMES.get(insurer_code, insurer_code)
                if name not in purchased_by:
                    purchased_by.append(name)

        accident = specializations.get("mapping_Claim_Accident") or {}
        checklist = (
            specializations.get("mapping_Claim_Motor_Checklist") or {}
        )
        cause = (specializations.get("mapping_Claim_Cause") or {}).get(
            "detailedCircumstances"
        )

        liability_percent_text = "-"
        if liability_percent is not None:
            try:
                number = float(liability_percent)
                liability_percent_text = (
                    f"{int(number)}%" if number.is_integer() else f"{number:g}%"
                )
            except (TypeError, ValueError):
                liability_percent_text = str(liability_percent)

        item = {
            "record_type": record_type,
            "reference": str(claim.get("referenceCode") or "-"),
            "claim_type": category or "-",
            "status": _friendly_claim_status(status),
            "date": _format_date(event) or "-",
            "amount": _format_currency(incurred_amount),
            "insurer": (
                INSURER_NAMES.get(insurer_code, insurer_code)
                if insurer_code
                else "-"
            ),
            "party": party or "-",
            "policy": str(policy.get("referenceCode") or "-"),
            "vehicle": vehicle_vrn or "-",
            "claim_year": claim_year,
            "submission_date": submission_display,
            "liability_code": str(
                liability_code if liability_code not in (None, "") else "-"
            ),
            "liability_percent": liability_percent_text,
            "circumstances": str(cause).strip() if cause else "-",
            "owner_name": owner_name or "-",
            "owner_nric": owner_nric or "-",
            "driver_name": driver_name or "-",
            "driver_ic": driver_ic or "-",
            "make": make,
            "model": model,
            "vehicle_type": vehicle_type,
            "late_report": _yes_no(accident.get("isLateReported")),
            "any_injured": _yes_no(checklist.get("anyInjuredPersons")),
            "any_other_vehicle_damage": _yes_no(
                checklist.get("anyOtherVehicleDamage")
            ),
            "matched_reports": matched_reports,
            "purchased_by": ", ".join(purchased_by) or "-",
            "persons": entries,
        }
        claim_id = claim.get("id")
        if claim_id is not None:
            key = ("id", claim_id)
        else:
            key = (
                item["reference"],
                item["claim_type"],
                item["date"],
                item["status"],
                record_type,
            )
        if key in seen:
            continue
        seen.add(key)
        details.append(item)

    def detail_date(item):
        parsed = _parse_date(item.get("date"))
        return parsed or datetime.min

    return sorted(details, key=detail_date, reverse=True)


def _policy_details(policies_response):
    details = []
    seen = set()
    for policy in _as_items((policies_response or {}).get("policies")):
        if not isinstance(policy, dict):
            continue
        specializations = policy.get("specializations") or {}
        reference = str(policy.get("referenceCode") or "-")
        insurer = _insurer_name(specializations) or "-"
        effective = _format_date(policy.get("effectiveDateOffset")) or "-"
        expiration = (
            _format_date(policy.get("expirationDateOffset")) or "-"
        )
        last_process = (
            _format_local_date(
                policy.get("modifyDateUtc"), assume_utc=True
            )
            or "-"
        )
        remarks = (
            (specializations.get("mapping_Policy_Handling") or {}).get(
                "policyRemarks"
            )
            or "-"
        )
        policy_type = _name_value(
            (specializations.get("mapping_Policy_Motor") or {}).get("type")
        ) or "-"
        owner_name = "-"
        owner_nric = "-"
        for person in _as_items(policy.get("persons")):
            links = ((person or {}).get("links") or {}).get(
                "mapping_PolicyPerson"
            )
            is_owner = any(
                isinstance(link, dict)
                and link.get("roleEnumIdentifier") == "PersonFunction"
                and str(link.get("roleEnumValueId")) == "1"
                for link in _as_items(links)
            )
            name, nric = _person_name_and_nric(person)
            if is_owner or owner_name == "-":
                if name:
                    owner_name = name
                if nric:
                    owner_nric = nric
            if is_owner:
                break
        vehicle = "-"
        cancellation_date = "-"
        ncd_entries = []
        for obj in _as_items(policy.get("objects")):
            obj_specializations = (obj or {}).get("specializations") or {}
            registrations = _as_items(
                obj_specializations.get(
                    "mapping_Object_Motor_VehicleRegistration"
                )
            )
            for registration in registrations:
                if isinstance(registration, dict) and registration.get(
                    "number"
                ):
                    if vehicle == "-":
                        vehicle = str(registration["number"]).strip()
            for link in _as_items(
                ((obj or {}).get("links") or {}).get("mapping_PolicyObject")
            ):
                link_specializations = (link or {}).get("specializations") or {}
                ncd_entries.extend(
                    _as_items(
                        link_specializations.get(
                            "mapping_PolicyObject_NoClaimsDiscount"
                        )
                    )
                )
                reason = _name_value(
                    (
                        link_specializations.get(
                            "mapping_PolicyObject_Motor_TerminationReason"
                        )
                        or {}
                    ).get("policyObjectTerminationReason")
                )
                if str(reason or "") == "Cancelled":
                    cancellation_date = (
                        _format_date(
                            (link or {}).get("expirationDateOffset")
                        )
                        or "Cancelled"
                    )
        current_ncd = _ncd_by_name(ncd_entries, "CurrentNcd")
        renewal_ncd = _ncd_by_name(ncd_entries, "RenewalNcd")
        protection = (
            "Yes"
            if current_ncd.get("protection")
            else ("No" if current_ncd else "-")
        )
        key = (reference, effective, expiration, vehicle, insurer)
        if key in seen:
            continue
        seen.add(key)
        details.append(
            {
                "reference": reference,
                "insurer": insurer,
                "effective": effective,
                "expiration": expiration,
                "vehicle": vehicle,
                "name": owner_name,
                "nric": owner_nric,
                "last_process": last_process,
                "current_ncd": _format_percent(
                    current_ncd.get("coefficient")
                ),
                "renewal_ncd": _format_percent(
                    renewal_ncd.get("coefficient")
                ),
                "protection": protection,
                "policy_type": policy_type,
                "cancellation_date": cancellation_date,
                "remark": str(remarks).strip() or "-",
            }
        )
    return details


def _accident_details(accidents_response):
    entries = (
        (accidents_response or {}).get("adhocStatistics") or {}
    ).get("accidents") or []
    details = []
    for entry in entries:
        start = _parse_date(entry.get("startDate"))
        end = _parse_date(entry.get("endDate"))
        total = entry.get("total")
        if start and end:
            span = round((end - start).days / 365.25)
            period = f"Last {span} years"
        else:
            period = "Accident report"
        details.append(
            {
                "period": period,
                "total": _format_number(total),
                "start": _format_date(entry.get("startDate")) or "-",
                "end": _format_date(entry.get("endDate")) or "-",
            }
        )
    return details


def _claim_amount_for_years(statistics, amount_field, years):
    candidates = []
    for entry in _as_list(statistics):
        if not isinstance(entry, dict):
            continue
        start = _parse_date(entry.get("startDate"))
        end = _parse_date(entry.get("endDate"))
        amount = entry.get(amount_field)
        if start and end and amount is not None:
            candidates.append((abs((end - start).days / 365.25 - years), amount))
    if not candidates:
        return None
    distance, value = min(candidates, key=lambda item: item[0])
    return value if distance <= 0.9 else None


def _accident_total_for_years(entries, years):
    candidates = []
    for entry in _as_list(entries):
        if not isinstance(entry, dict):
            continue
        start = _parse_date(entry.get("startDate"))
        end = _parse_date(entry.get("endDate"))
        if start and end:
            candidates.append(
                (abs((end - start).days / 365.25 - years), entry.get("total"))
            )
    if not candidates:
        return None
    distance, total = min(candidates, key=lambda item: item[0])
    return total if distance <= 0.9 else None


def _claim_info(claims, amount_field, statistics):
    return [
        {
            "label": "Total claim amount past 3 years",
            "value": _format_currency(
                _claim_amount_for_years(statistics, amount_field, 3)
            ),
        },
        {
            "label": "Total claim amount past 5 years",
            "value": _format_currency(
                _claim_amount_for_years(statistics, amount_field, 5)
            ),
        },
    ]


def _accident_stat_fields(accidents_entries):
    entries = _as_list(accidents_entries)
    return [
        {
            "label": "No. of accidents past 3 years",
            "value": _format_number(
                _accident_total_for_years(entries, 3)
            ),
        },
        {
            "label": "No. of accidents past 5 years",
            "value": _format_number(
                _accident_total_for_years(entries, 5)
            ),
        },
    ]


def _build_vehicle_summary(responses, identifier):
    details = _response_data(
        responses, "explorationVehicle: details", "exploreVehicle"
    )
    owner_response = _response_data(
        responses, "explorationVehicle: owner and NCD", "exploreVehicle"
    )
    accidents_response = _response_data(
        responses, "explorationVehicle: accident statistics", "exploreVehicle"
    )
    stats_response = _response_data(
        responses,
        "explorationVehicle: claimed amounts statistics",
        "exploreVehicle",
    )
    claims_response = _response_data(
        responses, "explorationVehicle: claims", "exploreVehicle"
    )
    policies_response = _response_data(
        responses, "explorationVehicle: policies", "exploreVehicle"
    )

    owner = owner_response.get("owner") or {}
    policy = owner.get("policy") or {}
    insurer = _insurer_name(policy.get("specializations"))
    effective = _format_date(policy.get("effectiveDateOffset"))
    expiration = _format_date(policy.get("expirationDateOffset"))

    insurer_value = insurer or "-"
    if insurer and (effective or expiration):
        insurer_value = (
            f"{insurer} ({effective or '-'}-{expiration or '-'})"
        )

    ncd_entries = _ncd_entries(owner)
    current_ncd = _ncd_by_name(ncd_entries, "CurrentNcd")
    renewal_ncd = _ncd_by_name(ncd_entries, "RenewalNcd")

    accident_entries = (
        accidents_response.get("adhocStatistics") or {}
    ).get("accidents") or []
    claim_fields = _claim_info(
        claims_response.get("claims") or [],
        "totalClaimedAmountsWhereTheVehicleWasInvolvedAsFirstPartyVehicle",
        stats_response.get("statistics") or [],
    )
    vrn_value = details.get("vrn") or identifier
    make, model = _vehicle_info(details)
    vehicle_type = _vehicle_type_label(
        {"type": details.get("type")}, vrn_value
    )
    last_update = _format_local_date(
        details.get("modifyDateUtc"), assume_utc=True
    )

    fields = [
        {"label": "VRN", "value": str(vrn_value or "-")},
        {"label": "Vehicle type", "value": vehicle_type or "-"},
        {"label": "Manufacturer", "value": make},
        {"label": "Model", "value": model},
        {"label": "Current Insurer", "value": insurer_value},
        {
            "label": "Current NCD",
            "value": _format_percent(current_ncd.get("coefficient")),
        },
        {
            "label": "Renewal NCD",
            "value": _format_percent(renewal_ncd.get("coefficient")),
        },
        {
            "label": "NCD Protection",
            "value": (
                "Yes"
                if current_ncd.get("protection")
                else ("No" if current_ncd else "-")
            ),
        },
        {"label": "Last Update", "value": last_update or "-"},
        *_accident_stat_fields(accident_entries),
        *claim_fields,
    ]
    return {
        "title": f"Vehicle {details.get('vrn') or identifier}",
        "fields": fields,
        "vehicle_groups": [],
        "claims": _claim_details(claims_response.get("claims") or []),
        "accidents": _accident_details(accidents_response),
        "policies": _policy_details(policies_response),
    }


def _build_person_summary(responses, identifier, identifier_type):
    name_response = _response_data(
        responses, "explorationPerson: name", "explorePerson"
    )
    vehicles_response = _response_data(
        responses, "explorationPerson: owned vehicles", "explorePerson"
    )
    claims_response = _response_data(
        responses, "explorationPerson: claims with status", "explorePerson"
    )
    stats_response = _response_data(
        responses,
        "explorationPerson: claimed amounts statistics",
        "explorePerson",
    )
    policies_response = _response_data(
        responses, "explorationPerson: policies", "explorePerson"
    )

    fields = [
        {"label": "Name", "value": name_response.get("name") or "-"},
        {"label": "Identifier", "value": identifier},
        {"label": "Type", "value": identifier_type or "Person"},
    ]

    groups = {}
    for item in vehicles_response.get("ownedVehicles") or []:
        vehicle = item.get("vehicle") or {}
        vehicle_type = vehicle.get("type")
        if isinstance(vehicle_type, dict):
            vehicle_type = vehicle_type.get("Name")
        vehicle_type = vehicle_type or "Unknown"
        group_type = (
            classify_vrn_type(vehicle.get("vrn"))
            or _friendly_vehicle_type(vehicle_type)
        )

        policy_specializations = (item.get("policy") or {}).get(
            "specializations"
        ) or {}
        insurer = _insurer_name(policy_specializations) or "-"
        ncd_entries = _ncd_entries(item)
        current_ncd = _ncd_by_name(ncd_entries, "CurrentNcd")
        renewal_ncd = _ncd_by_name(ncd_entries, "RenewalNcd")

        groups.setdefault(group_type, []).append(
            {
                "vrn": vehicle.get("vrn") or "-",
                "insurer": insurer,
                "currentNcd": _format_percent(
                    current_ncd.get("coefficient")
                ),
                "renewalNcd": _format_percent(
                    renewal_ncd.get("coefficient")
                ),
                "protection": (
                    "Yes"
                    if current_ncd.get("protection")
                    else ("No" if current_ncd else "-")
                ),
            }
        )

    order = {
        "Private motor cars": 0,
        "Motorcycles and scooters": 1,
        "Traffic Police motorcycles": 2,
        "LTA motorcycles": 3,
        "Light goods vehicles": 4,
        "Heavy goods vehicles (max 2 axles)": 5,
        "Heavy goods vehicles (more than 2 axles)": 6,
        "Tractors and engineering plant": 7,
        "Trailers": 8,
        "Unknown": 99,
    }
    vehicle_groups = []
    for vehicle_type in sorted(
        groups, key=lambda name: (order.get(name, 50), name)
    ):
        vehicle_groups.append(
            {
                "type": vehicle_type,
                "vehicles": groups[vehicle_type],
            }
        )

    fields.extend(
        _claim_info(
            claims_response.get("claims") or [],
            "totalClaimedAmountsWhereThePersonWasInvolvedAsFirstPartyVehicleOwner",
            stats_response.get("statistics") or [],
        )
    )
    return {
        "title": "Person",
        "fields": fields,
        "vehicle_groups": vehicle_groups,
        "claims": _claim_details(claims_response.get("claims") or []),
        "accidents": [],
        "policies": _policy_details(policies_response),
    }


def _build_focused_person_summary(
    responses, identifier, identifier_type, focus_vrn
):
    name_response = _response_data(
        responses, "explorationPerson: name", "explorePerson"
    )
    vehicles_response = _response_data(
        responses, "explorationPerson: owned vehicles", "explorePerson"
    )
    claims_response = _response_data(
        responses, "explorationPerson: claims with status", "explorePerson"
    )
    stats_response = _response_data(
        responses,
        "explorationPerson: claimed amounts statistics",
        "explorePerson",
    )
    accidents_response = _response_data(
        responses,
        "explorationVehicle: accident statistics",
        "exploreVehicle",
    )
    policies_response = _response_data(
        responses, "explorationPerson: policies", "explorePerson"
    )
    target = normalize_identifier(focus_vrn)
    fields = [
        {"label": "Name", "value": name_response.get("name") or "-"},
        {"label": "Identifier", "value": identifier},
        {"label": "Type", "value": identifier_type or "Person"},
        {"label": "VRN", "value": focus_vrn},
    ]

    target_item = None
    for item in vehicles_response.get("ownedVehicles") or []:
        vehicle = item.get("vehicle") or {}
        if normalize_identifier(vehicle.get("vrn")) == target:
            target_item = item
            break

    if not target_item:
        fields.append(
            {
                "label": "Result",
                "value": "VRN not found under this identifier",
            }
        )
        return {
            "title": f"Vehicle {focus_vrn}",
            "fields": fields,
            "vehicle_groups": [],
        }

    vehicle = target_item.get("vehicle") or {}
    vehicle_type = vehicle.get("type")
    if isinstance(vehicle_type, dict):
        vehicle_type = vehicle_type.get("Name")
    vehicle_type_label = _vehicle_type_label(vehicle, focus_vrn)
    make, model = _vehicle_info(vehicle)
    vehicle_description = " ".join(
        str(part)
        for part in (
            _friendly_vehicle_type(vehicle_type),
            make if make != "-" else None,
            model if model != "-" else None,
        )
        if part
    ) or "-"
    last_update = _format_local_date(
        vehicle.get("modifyDateUtc"), assume_utc=True
    )

    policy = target_item.get("policy") or {}
    insurer = _insurer_name(policy.get("specializations")) or "-"
    effective = _format_date(policy.get("effectiveDateOffset"))
    expiration = _format_date(policy.get("expirationDateOffset"))
    insurer_value = insurer
    if insurer != "-" and (effective or expiration):
        insurer_value = f"{insurer} ({effective or '-'}-{expiration or '-'})"

    ncd_entries = _ncd_entries(target_item)
    current_ncd = _ncd_by_name(ncd_entries, "CurrentNcd")
    renewal_ncd = _ncd_by_name(ncd_entries, "RenewalNcd")

    fields.extend(
        [
            {"label": "Vehicle", "value": vehicle_description},
            {"label": "Vehicle type", "value": vehicle_type_label or "-"},
            {"label": "Manufacturer", "value": make},
            {"label": "Model", "value": model},
            {"label": "Current Insurer", "value": insurer_value},
            {
                "label": "Current NCD",
                "value": _format_percent(current_ncd.get("coefficient")),
            },
            {
                "label": "Renewal NCD",
                "value": _format_percent(renewal_ncd.get("coefficient")),
            },
            {
                "label": "NCD Protection",
                "value": (
                    "Yes"
                    if current_ncd.get("protection")
                    else ("No" if current_ncd else "-")
                ),
            },
            {"label": "Last Update", "value": last_update or "-"},
        ]
    )
    fields.extend(
        _accident_stat_fields(
            (accidents_response.get("adhocStatistics") or {}).get("accidents")
        )
    )
    fields.extend(
        _claim_info(
            claims_response.get("claims") or [],
            "totalClaimedAmountsWhereThePersonWasInvolvedAsFirstPartyVehicleOwner",
            stats_response.get("statistics") or [],
        )
    )
    return {
        "title": f"Vehicle {focus_vrn}",
        "fields": fields,
        "vehicle_groups": [],
        "claims": _claim_details(claims_response.get("claims") or []),
        "accidents": _accident_details(accidents_response),
        "policies": _policy_details(policies_response),
    }


def build_summary(
    search_type,
    responses,
    identifier="",
    identifier_type="",
    focus_vrn=None,
):
    if not identifier_type and identifier:
        try:
            info = classify_identifier(identifier)
            identifier_type = info["identifier_type"]
            search_type = info["search_type"] or search_type
        except ValueError:
            pass
    if focus_vrn:
        return _build_focused_person_summary(
            responses, identifier, identifier_type, focus_vrn
        )
    if search_type == "vehicle":
        return _build_vehicle_summary(responses, identifier)
    return _build_person_summary(responses, identifier, identifier_type)


def run_search(
    identifier,
    token,
    search_type="person",
    identifier_type=None,
    progress=None,
    focus_vrn=None,
    billable_action_id=None,
):
    """Run a person or vehicle search and return every raw response.

    Pass billable_action_id to reuse an existing paid search and run only
    the free data queries. This is what retries do after a partial failure.
    """
    report = _progress(progress)
    identifier_type = identifier_type or (
        "NRIC" if search_type == "person" else "VRN"
    )
    report(f"Searching {identifier_type} {identifier}...")

    if search_type == "person":
        search_variables = {"vrn": "", "nric": identifier}
        operation_name = "explorationPerson"
        variable_name = "ident"
        query_set = PERSON_QUERIES
    elif search_type == "vehicle":
        search_variables = {"nric": "", "vrn": identifier}
        operation_name = "explorationVehicle"
        variable_name = "vrn"
        query_set = VEHICLE_QUERIES
    else:
        raise ValueError(f"Unknown search type: {search_type}")

    if billable_action_id is None:
        # This mutation is billable. Never retry it automatically: a lost
        # response could otherwise result in a second charge.
        search_body = graphql_request(
            token,
            "BillExplorationSearch",
            search_variables,
            SEARCH_MUTATION,
            retries=0,
            notify=report,
        )
        billable_action_id = extract_billable_action_id(search_body)
        if billable_action_id is None:
            raise ApiError(
                "Could not find billableActionID in the search response."
            )
        report(f"billableActionID: {billable_action_id}")
    else:
        search_body = {"data": {"billExplorationSearch": billable_action_id}}
        report(f"Reusing billableActionID: {billable_action_id}")

    responses = [
        {"label": "BillExplorationSearch", "response": search_body}
    ]
    for query_label, query in query_set:
        report(f"Fetching {query_label}...")
        try:
            body = graphql_request(
                token,
                operation_name,
                {variable_name: identifier, "billableActionID": billable_action_id},
                query,
                retries=2,
                notify=report,
            )
        except AuthError as exc:
            raise SearchDataError(
                str(exc), billable_action_id, auth=True
            ) from exc
        except ApiError as exc:
            message = str(exc)
            # Vehicle history queries are reconstructed from the site bundle.
            # If a field differs, skip that slice instead of failing the search.
            if any(
                marker in message
                for marker in (
                    "Cannot query field",
                    "Unknown field",
                    "not defined",
                    "Field ",
                )
            ):
                report(f"Skipped {query_label}: {message[:200]}")
                continue
            raise SearchDataError(
                message, billable_action_id, auth=False
            ) from exc
        responses.append({"label": query_label, "response": body})

    if search_type == "person" and focus_vrn:
        accident_query = next(
            (
                query
                for label, query in VEHICLE_QUERIES
                if label == "explorationVehicle: accident statistics"
            ),
            None,
        )
        if accident_query:
            report("Fetching vehicle accident statistics...")
            try:
                body = graphql_request(
                    token,
                    "explorationVehicle",
                    {
                        "vrn": focus_vrn,
                        "billableActionID": billable_action_id,
                    },
                    accident_query,
                    retries=2,
                    notify=report,
                )
                responses.append(
                    {
                        "label": "explorationVehicle: accident statistics",
                        "response": body,
                    }
                )
            except Exception as exc:
                report(
                    "Skipped vehicle accident statistics: "
                    f"{str(exc)[:200]}"
                )

    report("Search complete.")
    summary = build_summary(
        search_type,
        responses,
        identifier,
        identifier_type,
        focus_vrn=focus_vrn,
    )
    return {
        "input": identifier,
        "search_type": search_type,
        "identifier_type": identifier_type,
        "focus_vrn": focus_vrn,
        "billableActionID": billable_action_id,
        "responses": responses,
        "summary": summary,
    }


def refine_person_result(base_result, focus_vrn, progress=None):
    """Build a VRN-focused result from an already-paid person search.

    The person search billableActionID is reused, so no second billable
    search is charged. Only the free vehicle accident-statistics query is
    fetched for the requested VRN, and the focused summary is rebuilt.
    """
    report = _progress(progress)
    vrn = normalize_identifier(focus_vrn)
    result = dict(base_result or {})
    responses = list(result.get("responses") or [])
    billable_action_id = result.get("billableActionID")
    accident_query = next(
        (
            query
            for label, query in VEHICLE_QUERIES
            if label == "explorationVehicle: accident statistics"
        ),
        None,
    )
    if accident_query and billable_action_id is not None:
        cached = _load_cache()
        if cached and _is_valid(cached):
            report(f"Fetching vehicle accident statistics for {vrn}...")
            try:
                body = graphql_request(
                    cached["authorization"],
                    "explorationVehicle",
                    {"vrn": vrn, "billableActionID": billable_action_id},
                    accident_query,
                    retries=2,
                    notify=report,
                )
                responses.append(
                    {
                        "label": "explorationVehicle: accident statistics",
                        "response": body,
                    }
                )
            except Exception as exc:
                report(
                    "Skipped vehicle accident statistics: "
                    f"{str(exc)[:200]}"
                )
    summary = build_summary(
        "person",
        responses,
        result.get("input") or "",
        result.get("identifier_type") or "",
        focus_vrn=vrn,
    )
    result["focus_vrn"] = vrn
    result["responses"] = responses
    result["summary"] = summary
    return result


def enrich_stored_result(result, progress=None):
    """Backfill full claim and policy details into an older stored result.

    Older checks stored responses from the old queries. The paid
    billableActionID is reusable for the free data queries, so stale claim
    and policy responses can be refreshed without a new billable search.
    """
    if not isinstance(result, dict):
        return result, False
    responses = result.get("responses") or []
    billable_action_id = result.get("billableActionID")
    if not responses or billable_action_id is None:
        return result, False
    search_type = result.get("search_type") or "vehicle"
    identifier = result.get("input") or ""
    is_vehicle = search_type == "vehicle"
    operation = "explorationVehicle" if is_vehicle else "explorationPerson"
    variables = {
        ("vrn" if is_vehicle else "ident"): identifier,
        "billableActionID": billable_action_id,
    }
    query_set = VEHICLE_QUERIES if is_vehicle else PERSON_QUERIES
    claims_label = (
        "explorationVehicle: claims"
        if is_vehicle
        else "explorationPerson: claims with status"
    )
    policies_label = (
        "explorationVehicle: policies"
        if is_vehicle
        else "explorationPerson: policies"
    )

    claims_target = None
    claims = []
    for item in responses:
        if item.get("label") not in {
            "explorationVehicle: claims",
            "explorationPerson: claims",
            "explorationPerson: claims with status",
        }:
            continue
        root = (
            "exploreVehicle"
            if item.get("label") == "explorationVehicle: claims"
            else "explorePerson"
        )
        data = ((item.get("response") or {}).get("data") or {}).get(root) or {}
        claims_target = item
        claims = data.get("claims") or []
        break
    needs_claims = bool(claims_target) and any(
        "mapping_Claim_Cause"
        not in ((claim or {}).get("specializations") or {})
        for claim in claims
        if isinstance(claim, dict)
    )

    policies_target = None
    policies = []
    for item in responses:
        if item.get("label") not in {
            "explorationVehicle: policies",
            "explorationPerson: policies",
        }:
            continue
        root = (
            "exploreVehicle"
            if item.get("label") == "explorationVehicle: policies"
            else "explorePerson"
        )
        data = ((item.get("response") or {}).get("data") or {}).get(root) or {}
        policies_target = item
        policies = data.get("policies") or []
        break
    needs_policies = bool(policies_target) and any(
        isinstance(policy, dict)
        and (
            "modifyDateUtc" not in policy
            or any(
                "links" not in (obj or {})
                for obj in policy.get("objects") or []
            )
        )
        for policy in policies
    )

    if not needs_claims and not needs_policies:
        return result, False
    cache = _load_cache()
    if not (cache and _is_valid(cache)):
        return result, False
    token = cache["authorization"]
    report = _progress(progress)
    changed = False
    for label, target, needed in (
        (claims_label, claims_target, needs_claims),
        (policies_label, policies_target, needs_policies),
    ):
        if not needed or target is None:
            continue
        query = next(
            (query for query_label, query in query_set if query_label == label),
            None,
        )
        if not query:
            continue
        try:
            body = graphql_request(
                token,
                operation,
                variables,
                query,
                retries=1,
                notify=report,
            )
        except Exception:
            continue
        target["response"] = body
        changed = True
    return result, changed


def run_search_with_token(
    identifier,
    progress=None,
    prompt_otp=None,
    force_login=False,
    allow_login=True,
    focus_vrn=None,
    billable_action_id=None,
):
    """Serialise every billable search, then run it."""
    with SEARCH_LOCK:
        return _run_search_with_token_locked(
            identifier,
            progress=progress,
            prompt_otp=prompt_otp,
            force_login=force_login,
            allow_login=allow_login,
            focus_vrn=focus_vrn,
            billable_action_id=billable_action_id,
        )


def _run_search_with_token_locked(
    identifier,
    progress=None,
    prompt_otp=None,
    force_login=False,
    allow_login=True,
    focus_vrn=None,
    billable_action_id=None,
):
    report = _progress(progress)
    info = classify_identifier(identifier)
    search_type = info["search_type"]
    identifier_type = info["identifier_type"]
    normalized = info["normalized"]
    report(f"Detected {identifier_type}: {normalized}")
    report("Checking the authorization token...")
    if allow_login:
        token = ensure_authorization(force=force_login, prompt_otp=prompt_otp)
    else:
        cached = _load_cache()
        if not (cached and _is_valid(cached)):
            raise AuthError("Login required.")
        token = cached["authorization"]

    try:
        return run_search(
            normalized,
            token,
            search_type=search_type,
            identifier_type=identifier_type,
            progress=report,
            focus_vrn=focus_vrn,
            billable_action_id=billable_action_id,
        )
    except SearchDataError as exc:
        if exc.auth and allow_login:
            report("Token rejected mid-search; refreshing it...")
            token = ensure_authorization(force=True, prompt_otp=prompt_otp)
            return run_search(
                normalized,
                token,
                search_type=search_type,
                identifier_type=identifier_type,
                progress=report,
                focus_vrn=focus_vrn,
                billable_action_id=exc.billable_action_id,
            )
        raise
    except AuthError:
        if not allow_login:
            raise
        report("Token rejected by the API; refreshing it...")
        token = ensure_authorization(force=True, prompt_otp=prompt_otp)
        return run_search(
            normalized,
            token,
            search_type=search_type,
            identifier_type=identifier_type,
            progress=report,
            focus_vrn=focus_vrn,
            billable_action_id=billable_action_id,
        )


def sync_outlook():
    """Ask classic Outlook to run a send/receive cycle."""
    try:
        import pythoncom
        import win32com.client
    except Exception as exc:
        return {"ok": False, "error": f"pywin32 not available: {exc}"}

    pythoncom.CoInitialize()
    OUTLOOK_LOCK.acquire()
    try:
        outlook = win32com.client.Dispatch("Outlook.Application")
        namespace = outlook.GetNamespace("MAPI")
        try:
            sync_objects = namespace.SyncObjects
            started = 0
            for index in range(1, int(sync_objects.Count) + 1):
                try:
                    sync_objects.Item(index).Start()
                    started += 1
                except Exception:
                    continue
            if started:
                return {
                    "ok": True,
                    "message": f"Started {started} Outlook send/receive group(s).",
                }
        except Exception:
            pass
        try:
            namespace.SendAndReceive(False)
            return {"ok": True, "message": "Outlook Send/Receive started."}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        try:
            OUTLOOK_LOCK.release()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _format_expiry(expires_at):
    if not expires_at:
        return "unknown"
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(expires_at))
    remaining = int(expires_at - time.time())
    if remaining <= 0:
        return f"{stamp} (expired)"
    minutes = remaining // 60
    return f"{stamp} (in {minutes} min)"


def get_login_mode():
    """Return 'browser' (default) or 'browserless'."""
    config = _load_config()
    mode = str(config.get("login_mode") or "browser").strip().lower()
    return mode if mode in ("browser", "browserless") else "browser"


def set_login_mode(mode):
    mode = str(mode or "").strip().lower()
    if mode not in ("browser", "browserless"):
        raise ValueError("Login mode must be browser or browserless.")
    config = _load_config()
    config["login_mode"] = mode
    _save_config(config)
    return mode


def ensure_authorization(force=False, prompt_otp=None):
    """Log in using the saved method; browser keeps Open in GEARS signed in."""
    if get_login_mode() == "browser":
        return get_authorization_browser(
            force=force, prompt_otp=prompt_otp
        )
    return get_authorization(force=force, prompt_otp=prompt_otp)


def get_status(history_count=0):
    cache = _load_cache()
    config = _load_config()
    credentials = _load_credentials(config)
    token_ok = bool(cache and _is_valid(cache))

    browser = None
    for name, paths in (("Chrome", CHROME_PATHS), ("Edge", EDGE_PATHS)):
        if any(os.path.exists(path) for path in paths):
            browser = name
            break

    outlook_installed = any(os.path.exists(path) for path in OUTLOOK_PATHS)
    try:
        import win32com.client  # noqa: F401

        outlook_com = True
    except Exception:
        outlook_com = False

    return {
        "token": {
            "valid": token_ok,
            "exists": bool(cache),
            "expires_at": cache.get("expires_at") if cache else None,
            "expires_display": _format_expiry(cache.get("expires_at") if cache else None),
            "source": cache.get("source") if cache else None,
        },
        "credentials": {
            "configured": bool(credentials),
            "email": _mask_email(credentials[0]) if credentials else None,
            "email_full": credentials[0] if credentials else None,
        },
        "browser": browser,
        "login_mode": get_login_mode(),
        "outlook": {
            "installed": outlook_installed,
            "com_available": outlook_com,
        },
        "paths": {
            "data_dir": str(DATA_DIR),
            "cache": str(CACHE_FILE),
            "config": str(CONFIG_FILE),
            "profile": str(PROFILE_DIR),
        },
        "history_count": history_count,
    }


def save_credentials(email, password):
    _save_credentials(email, password)


def load_credentials():
    """Return the saved (email, password) pair, or None."""
    return _load_credentials(_load_config())


def clear_credentials():
    config = _load_config()
    config.pop("email", None)
    config.pop("password", None)
    config.pop("password_dpapi", None)
    _save_config(config)


def check_outlook():
    """Read-only check that classic Outlook can see its default inbox."""
    try:
        import pythoncom
        import win32com.client
    except Exception as exc:
        return {"ok": False, "error": f"pywin32 not available: {exc}"}

    pythoncom.CoInitialize()
    OUTLOOK_LOCK.acquire()
    try:
        outlook = win32com.client.Dispatch("Outlook.Application")
        namespace = outlook.GetNamespace("MAPI")
        inbox = namespace.GetDefaultFolder(6)
        store = str(getattr(inbox.Store, "DisplayName", "") or "")
        return {
            "ok": True,
            "store": _mask_email(store) if "@" in store else store,
            "items": int(inbox.Items.Count),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        try:
            OUTLOOK_LOCK.release()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def sign_out():
    """Remove the bearer token and the dedicated browser session."""
    for path in (
        CACHE_FILE,
        CACHE_FILE.with_name(CACHE_FILE.name + ".tmp"),
    ):
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    if PROFILE_DIR.exists():
        try:
            shutil.rmtree(PROFILE_DIR)
        except OSError as exc:
            raise RuntimeError(
                "Close the gearless Chrome window and try again."
            ) from exc
