#!/usr/bin/env python3
"""Search GEARS exploration data by NRIC.

The request shapes are reproduced from the captured GraphQL traffic.
The bearer token is obtained automatically from the cached GEARS login
(see gears_token.py), which can fill the Okta form and read the OTP from
Outlook; if that fails, the script asks for the token manually.
"""

import getpass
import json
import sys

import requests

try:
    from gears_token import get_authorization
except Exception:
    get_authorization = None

GRAPHQL_URL = "https://www.gears.com.sg/api/graphql"

HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "en-GB,en-US;q=0.9,en;q=0.8",
    "Content-Type": "application/json",
    "DNT": "1",
    "Origin": "https://www.gears.com.sg",
    "Priority": "u=1, i",
    "Referer": "https://www.gears.com.sg/exploration",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Sec-CH-UA": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
}

SEARCH_MUTATION = """mutation BillExplorationSearch($vrn: String, $nric: String) {
  billExplorationSearch(vrn: $vrn, nric: $nric)
}"""

# Complete claim / accident-report selection matching the GEARS exploration
# history detail and expandable rows.
CLAIM_RECORD_FIELDS = """
      id
      referenceCode
      type
      status
      paidAccess
      isStatusUpdateAllowed
      specializations {
        mapping_Claim_Accident {
          isLateReported
          id
          __typename
        }
        mapping_Claim_Motor_Checklist {
          anyInjuredPersons
          anyOtherVehicleDamage
          id
          __typename
        }
        mapping_Claim_Cause {
          detailedCircumstances
          id
          __typename
        }
        mapping_Claim_Handling {
          clientSystemCreateDateOffset
          id
          __typename
        }
        mapping_Claim_Category {
          categoryEnumIdentifier
          categoryEnumValueId
          id
          __typename
        }
        mapping_Claim_Amounts {
          identifier
          amount
          id
          __typename
        }
        mapping_Claim_Event {
          eventDateOffset
          id
          __typename
        }
        mapping_Claim_Insurer {
          insurer
          id
          __typename
        }
        id
        __typename
      }
      policy {
        referenceCode
        specializations {
          mapping_Policy_Insurer {
            insurer
            id
            __typename
          }
          id
          __typename
        }
        objects {
          specializations {
            mapping_Object_Motor_Vehicle {
              makeNotInEnum
              make
              makeDescription
              model
              type
              id
              __typename
            }
            mapping_Object_Motor_VehicleRegistration {
              number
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
      persons {
        links {
          mapping_ClaimPerson {
            specializations {
              mapping_ClaimPerson_PartySide {
                partySide
                id
                __typename
              }
              mapping_ClaimPerson_Function {
                enumIdentifier
                enumValueId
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
      objects {
        links {
          mapping_ClaimObject {
            roleEnumIdentifier
            roleEnumValueId
            id
            __typename
            specializations {
              mapping_ClaimObject_Motor_Liability {
                liabilityCode
                liabilityPercent
                id
                __typename
              }
              id
              __typename
            }
          }
          id
          __typename
        }
        id
        __typename
      }
      versions {
        submissionDate
        id
        __typename
      }
      matchedReports {
        id
        referenceCode
        paidAccess
        isStatusUpdateAllowed
        policy {
          referenceCode
          objects {
            specializations {
              mapping_Object_Motor_VehicleRegistration {
                number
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
      billableActions {
        id
        identity {
          insurerEntity {
            insurer {
              insurerCode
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
"""


class AuthError(RuntimeError):
    """The API rejected the Authorization token."""

PERSON_QUERIES = [
    (
        'explorationPerson: name',
        """query explorationPerson($ident: String, $billableActionID: Long) {
  explorePerson(ident: $ident, billableActionID: $billableActionID) {
    name
    modifyDateUtc
    id
    __typename
  }
}""",
    ),
    (
        'explorationPerson: owned vehicles',
        """query explorationPerson($ident: String, $billableActionID: Long) {
  explorePerson(ident: $ident, billableActionID: $billableActionID) {
    ownedVehicles {
      vehicle {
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
        'explorationPerson: accident statistics',
        """query explorationPerson($ident: String, $billableActionID: Long) {
  explorePerson(ident: $ident, billableActionID: $billableActionID) {
    adhocStatistics {
      accidents {
        asDriver
        startDate
        endDate
        asOwner
        asBoth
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
        'explorationPerson: claimed amounts statistics',
        """query explorationPerson($ident: String, $billableActionID: Long) {
  explorePerson(ident: $ident, billableActionID: $billableActionID) {
    statistics {
      totalClaimedAmountsWhereThePersonWasInvolvedAsFirstPartyVehicleOwner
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
        'explorationPerson: claims',
        """query explorationPerson($ident: String, $billableActionID: Long) {
  explorePerson(ident: $ident, billableActionID: $billableActionID) {
    claims {
      id
      referenceCode
      type
      status
      paidAccess
      isStatusUpdateAllowed
      specializations {
        mapping_Claim_Accident {
          isLateReported
          id
          __typename
        }
        mapping_Claim_Motor_Checklist {
          anyInjuredPersons
          anyOtherVehicleDamage
          id
          __typename
        }
        mapping_Claim_Cause {
          detailedCircumstances
          id
          __typename
        }
        mapping_Claim_Handling {
          clientSystemCreateDateOffset
          id
          __typename
        }
        mapping_Claim_Category {
          categoryEnumIdentifier
          categoryEnumValueId
          id
          __typename
        }
        mapping_Claim_Amounts {
          identifier
          amount
          id
          __typename
        }
        mapping_Claim_Event {
          eventDateOffset
          id
          __typename
        }
        mapping_Claim_Insurer {
          insurer
          id
          __typename
        }
        id
        __typename
      }
      policy {
        referenceCode
        specializations {
          mapping_Policy_Insurer {
            insurer
            id
            __typename
          }
          id
          __typename
        }
        objects {
          specializations {
            mapping_Object_Motor_Vehicle {
              makeNotInEnum
              make
              makeDescription
              model
              type
              id
              __typename
            }
            mapping_Object_Motor_VehicleRegistration {
              number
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
      persons {
        links {
          mapping_ClaimPerson {
            specializations {
              mapping_ClaimPerson_PartySide {
                partySide
                id
                __typename
              }
              mapping_ClaimPerson_Function {
                enumIdentifier
                enumValueId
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
      objects {
        links {
          mapping_ClaimObject {
            roleEnumIdentifier
            roleEnumValueId
            id
            __typename
            specializations {
              mapping_ClaimObject_Motor_Liability {
                liabilityCode
                liabilityPercent
                id
                __typename
              }
              id
              __typename
            }
          }
          id
          __typename
        }
        id
        __typename
      }
      versions {
        submissionDate
        id
        __typename
      }
      matchedReports {
        id
        referenceCode
        paidAccess
        isStatusUpdateAllowed
        policy {
          referenceCode
          objects {
            specializations {
              mapping_Object_Motor_VehicleRegistration {
                number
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
      billableActions {
        id
        identity {
          insurerEntity {
            insurer {
              insurerCode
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
    }
    id
    __typename
  }
}""",
    ),
    (
        'explorationPerson: policies',
        """query explorationPerson($ident: String, $billableActionID: Long) {
  explorePerson(ident: $ident, billableActionID: $billableActionID) {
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
        'explorationPerson: claims with status',
        """query explorationPerson($ident: String, $billableActionID: Long) {
  explorePerson(ident: $ident, billableActionID: $billableActionID) {
    claims {
      id
      referenceCode
      type
      status
      paidAccess
      isStatusUpdateAllowed
      specializations {
        mapping_Claim_Accident {
          isLateReported
          id
          __typename
        }
        mapping_Claim_Motor_Checklist {
          anyInjuredPersons
          anyOtherVehicleDamage
          id
          __typename
        }
        mapping_Claim_Cause {
          detailedCircumstances
          id
          __typename
        }
        mapping_Claim_Handling {
          clientSystemCreateDateOffset
          id
          __typename
        }
        mapping_Claim_Category {
          categoryEnumIdentifier
          categoryEnumValueId
          id
          __typename
        }
        mapping_Claim_Amounts {
          identifier
          amount
          id
          __typename
        }
        mapping_Claim_Event {
          eventDateOffset
          id
          __typename
        }
        mapping_Claim_Insurer {
          insurer
          id
          __typename
        }
        id
        __typename
      }
      policy {
        referenceCode
        specializations {
          mapping_Policy_Insurer {
            insurer
            id
            __typename
          }
          id
          __typename
        }
        objects {
          specializations {
            mapping_Object_Motor_Vehicle {
              makeNotInEnum
              make
              makeDescription
              model
              type
              id
              __typename
            }
            mapping_Object_Motor_VehicleRegistration {
              number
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
      persons {
        links {
          mapping_ClaimPerson {
            specializations {
              mapping_ClaimPerson_PartySide {
                partySide
                id
                __typename
              }
              mapping_ClaimPerson_Function {
                enumIdentifier
                enumValueId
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
      objects {
        links {
          mapping_ClaimObject {
            roleEnumIdentifier
            roleEnumValueId
            id
            __typename
            specializations {
              mapping_ClaimObject_Motor_Liability {
                liabilityCode
                liabilityPercent
                id
                __typename
              }
              id
              __typename
            }
          }
          id
          __typename
        }
        id
        __typename
      }
      versions {
        submissionDate
        id
        __typename
      }
      matchedReports {
        id
        referenceCode
        paidAccess
        isStatusUpdateAllowed
        policy {
          referenceCode
          objects {
            specializations {
              mapping_Object_Motor_VehicleRegistration {
                number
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
      billableActions {
        id
        identity {
          insurerEntity {
            insurer {
              insurerCode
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
    }
    id
    __typename
  }
}""",
    ),
]


def graphql(token, operation_name, variables, query):
    """POST one GraphQL operation and return the decoded JSON body."""
    headers = dict(HEADERS)
    headers["Authorization"] = token

    payload = {
        "operationName": operation_name,
        "variables": variables,
        "query": query,
    }

    try:
        response = requests.post(
            GRAPHQL_URL, json=payload, headers=headers, timeout=60
        )
    except requests.RequestException as exc:
        sys.exit(f"Request failed: {exc}")

    try:
        body = response.json()
    except ValueError:
        sys.exit(f"HTTP {response.status_code} (non-JSON response):\n{response.text}")

    if response.status_code in (401, 403):
        raise AuthError(
            f"Authentication failed (HTTP {response.status_code}).\n"
            + json.dumps(body, indent=2, ensure_ascii=False)
        )
    if response.status_code != 200:
        sys.exit(
            f"HTTP {response.status_code}:\n"
            + json.dumps(body, indent=2, ensure_ascii=False)
        )
    if body.get("errors"):
        print(
            "GraphQL errors:\n" + json.dumps(body["errors"], indent=2, ensure_ascii=False),
            file=sys.stderr,
        )
        sys.exit(1)
    return body


def extract_billable_action_id(body):
    value = (body.get("data") or {}).get("billExplorationSearch")
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value) if value.isdigit() else None
    if isinstance(value, dict):
        for key in ("billableActionID", "billableActionId", "id"):
            candidate = value.get(key)
            if isinstance(candidate, int):
                return candidate
            if isinstance(candidate, str) and candidate.isdigit():
                return int(candidate)
    return None


def search(token, nric, vrn=""):
    """Run the NRIC/VRN search and return the billableActionID."""
    body = graphql(
        token,
        "BillExplorationSearch",
        {"vrn": vrn, "nric": nric},
        SEARCH_MUTATION,
    )
    print("=== BillExplorationSearch ===")
    print(json.dumps(body, indent=2, ensure_ascii=False))
    print()

    billable_action_id = extract_billable_action_id(body)
    if billable_action_id is None:
        sys.exit("Could not find billableActionID in the search response.")
    return billable_action_id


def explore_person(token, nric, billable_action_id):
    """Run every explorationPerson slice and print each raw JSON response."""
    for label, query in PERSON_QUERIES:
        body = graphql(
            token,
            "explorationPerson",
            {"ident": nric, "billableActionID": billable_action_id},
            query,
        )
        print(f"=== {label} ===")
        print(json.dumps(body, indent=2, ensure_ascii=False))
        print()


def _get_token():
    """Use the cached/browser token, falling back to a manual paste."""
    if get_authorization is not None:
        try:
            return get_authorization()
        except Exception as exc:
            print(f"Could not get a token automatically: {exc}", file=sys.stderr)
    return getpass.getpass(
        'Authorization value (paste the whole "Bearer ..." string): '
    ).strip()


def main():
    nric = input("NRIC: ").strip().upper()
    if not nric:
        sys.exit("No NRIC provided.")

    token = _get_token()
    if not token:
        sys.exit("No token provided.")

    try:
        billable_action_id = search(token, nric)
        explore_person(token, nric, billable_action_id)
    except AuthError as exc:
        if get_authorization is None:
            sys.exit(str(exc))
        print("Token rejected; refreshing it from the browser...", file=sys.stderr)
        try:
            token = get_authorization(force=True)
        except Exception as refresh_exc:
            sys.exit(f"Could not refresh the token: {refresh_exc}")
        try:
            billable_action_id = search(token, nric)
            explore_person(token, nric, billable_action_id)
        except AuthError as retry_exc:
            sys.exit(str(retry_exc))


if __name__ == "__main__":
    main()