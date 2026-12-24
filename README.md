# gearless

Third party client for GEARS.

gearless is a Windows desktop client for GEARS, the NCD and vehicle exploration portal used by general insurance intermediaries and insurers. It is aimed at users who already have a GEARS account and carry out NCD or vehicle-history checks as part of their normal work. It is not a public lookup service: there is no central gearless backend, and every lookup is authenticated with the user's own GEARS/Okta session and sent directly from the PC to GEARS.

The main workflow is a single lookup. The user enters an NRIC, FIN, UEN, Workpass number or VRN in the Search screen. gearless validates the identifier locally, signs in if needed, sends the same GEARS GraphQL search and exploration requests the website sends, and presents the response as a structured report: current insurer and policy period, current and renewal NCD with protection, owned vehicles, accident counts and claim totals and records. The raw JSON returned by GEARS is kept alongside the summary. Every result is saved in local history, can be reopened without querying GEARS again, and can be opened on the GEARS site using the stored billable search ID.

gearless can also watch classic Outlook when that feature is enabled. Matching NCD CHECK emails are queued, checked through the same lookup flow, and prepared as templated replies that the user can review, edit and send through Outlook. Outlook monitoring is optional; the lookup client and local history work without it.

## Features

### Lookup and result view

The Search screen takes a person identifier (NRIC, FIN, UEN or Workpass) or a vehicle registration number (VRN), validates the format and checksum locally where applicable, and runs a GEARS lookup. If both a person identifier and a VRN are entered, the person record is loaded first and the result is focused on that person's matching vehicle. The result view shows a summary of the policy and NCD position, a vehicle table or grouped owned-vehicle list, accident counts for the past 3 and 5 years, claimed-amount totals for the same periods, and expandable claim and accident-report records. The raw GEARS JSON is available underneath the summary, and the result can be copied as text or opened on the GEARS exploration page.

### Review queue and dashboard

The Dashboard shows recent checks, review counts and activity for the current day. Checks whose result needs attention - missing vehicle data, a lower renewal NCD, accidents in the last 3 years, open claims or a lookup error - are collected in the Review queue. Review cases can be filtered by reason, marked as completed or dismissed after confirmation, and still remain visible in history with their resulting status.

### Local history

History has separate Checks and Emails tabs. The Checks tab lists every stored lookup with its date, identifier, identifier type, source (manual or email), status and review state. Rows can be searched, filtered and sorted, opened back into the full result and raw JSON, and selected for deletion. The Emails tab lists checked incoming emails and sent replies with their own search, type filter, sorting, selection and deletion. All history is local to the PC.

### Mailing and replies

The Mailing area lists incoming emails that produced a reply draft and replies that have already been sent. A reply can be rendered from a selected template using the stored check result, edited in the app, and sent through classic Outlook. Replies can also be dismissed. Sent replies are recorded in the Emails history.

### Outlook monitoring

Outlook monitoring is an optional background feature. When started, it scans classic Outlook for matching mail, queues matches and runs them through the normal lookup pipeline. Unchecked matches can be reviewed from the Scan emails screen, including reprocessing a chosen date range. The watched GEARS address, subject filter, label mappings and reply templates are configurable. When enabled, the sign-in flow can read the Okta verification code from Outlook and optionally move that verification email to Deleted Items, and checked source emails can optionally be moved to a chosen Outlook folder after a reply is sent.

### Account and settings

The account dialog manages the saved GEARS email and password, sign-in modes and sign-out. Settings holds the theme, browser or browserless sign-in selection, startup automation options, watch email, default reply template, folder and Outlook cleanup options. The Settings update card checks the project's GitHub Releases for a newer signed installer and shows either the current version status or an update-available state.

## How it works

### Sign-in

GEARS authentication goes through Okta. Credentials entered in the account dialog are stored with Windows DPAPI in `%LOCALAPPDATA%\gearless\config.json`, so they can only be decrypted by the same Windows user. Saved credentials are used to sign in when no usable token is cached.

In the default browser sign-in mode, the sidecar launches a dedicated browser profile through Playwright and opens the GEARS login path. It fills the Okta sign-in form with the saved credentials if needed, requests the Okta one-time code, and reads that code from classic Outlook over COM. If no matching mail is available, the code can be entered in the app. After Okta redirects back to GEARS, the app reads the `okta-token-storage` entry from the browser profile or captures the access token from the authenticated request, and keeps the profile for later "Open in GEARS" links.

In browserless mode, the app performs the Okta password and email-code flow directly over HTTPS without opening a browser window. The usage mode is a setting on the account screen and is stored in the local configuration.

### Bearer token storage and lifetime

The token cache is `%LOCALAPPDATA%\gearless\token.json`. It contains the `Authorization` header value (`Bearer <access_token>`), the raw access token, `expires_at`, an optional refresh token, the acquisition source and `saved_at`. The access token is an Okta-issued JWT; its lifetime is defined by the token's `exp` claim. For the current GEARS/Okta configuration this is about five hours. If a response does not expose an expiry, the app falls back to the token response's `expires_in` or one hour.

The app reuses the cached token while it is valid, treating it as expired 60 seconds before `expires_at`. Searches and automation share the same cache, so the token survives app restarts. Once it expires, the app signs in again: with the dedicated browser profile it can often renew through an existing Okta session without another OTP; otherwise it repeats the credentials and OTP flow. If GEARS rejects the token before its recorded expiry (for example after sign-out or revocation), the app refreshes the token and retries the rejected operation once.

### Search request

With a valid token, the client talks directly to the GEARS GraphQL endpoint. Each request is an HTTPS `POST` to `https://www.gears.com.sg/api/graphql` with `Content-Type: application/json`, an `Authorization: Bearer <token>` header and the same `Origin` and `Referer` headers the web app uses. The body is a JSON object with `operationName`, `variables` and `query`.

The first request is the `BillExplorationSearch` mutation. The variables are the identifier fields (`nric` and/or `vrn`):

```json
{
  "operationName": "BillExplorationSearch",
  "variables": { "vrn": "SBA1234G", "nric": "" },
  "query": "mutation BillExplorationSearch($vrn: String, $nric: String) { billExplorationSearch(vrn: $vrn, nric: $nric) }"
}
```

The response is JSON:

```json
{ "data": { "billExplorationSearch": 123456 } }
```

The value is the `billableActionID` for this lookup. This mutation is billable and is never retried automatically, so an ambiguous network failure cannot trigger a second billable search. Only one billable search runs at a time.

The returned `billableActionID` is then included in a series of read-only GraphQL requests to `explorationPerson` (when a person identifier is present) or `explorationVehicle` (when only a VRN is present), sent as JSON with the same headers:

```json
{
  "operationName": "explorationVehicle",
  "variables": { "vrn": "SBA1234G", "billableActionID": 123456 },
  "query": "query explorationVehicle($vrn: String, $billableActionID: Long) { exploreVehicle(vrn: $vrn, billableActionID: $billableActionID) { ... } }"
}
```

Each response is a JSON document whose payload sits under `data.exploreVehicle` or `data.explorePerson`. The client does not fetch everything in one query: it sends separate JSON requests for the result slices and keeps every response. Vehicle slices are labelled `details`, `owner and NCD`, `accident statistics`, `claimed amounts statistics`, `policies` and `claims`; person slices are `name`, `owned vehicles`, `accident statistics`, `claimed amounts statistics`, `claims`, `claims with status` and `policies`. These read-only calls are retried on network errors, HTTP 429 and 5xx responses with backoff, using `Retry-After` when provided; each request has a 60 second timeout. GraphQL `errors` in the response are treated as failures. If a person identifier and a VRN are both supplied, the person record is loaded first and the VRN selects the matching owned vehicle (plus a vehicle accident-statistics query using the same `billableActionID`); otherwise the VRN is queried directly.

#### Details JSON

The vehicle details requests select `vrn`, `type`, `make`, `makeNotInEnum`, `makeDescription`, `model`, `modifyDateUtc` and `id` from `exploreVehicle`. The owner/NCD request selects `owner.policy` (effective/expiration dates and insurer) and `owner.policyObject.specializations.mapping_PolicyObject_NoClaimsDiscount` entries (`identifier`, `coefficient`, `protection`). A simplified response shape:

```json
{
  "data": {
    "exploreVehicle": {
      "vrn": "SBA1234G",
      "type": "PrivateCar",
      "make": "Toyota",
      "makeDescription": "Toyota",
      "makeNotInEnum": null,
      "model": "...",
      "modifyDateUtc": "...",
      "owner": {
        "policy": {
          "effectiveDateOffset": "...",
          "expirationDateOffset": "...",
          "specializations": {
            "mapping_Policy_Insurer": { "insurer": "..." }
          }
        },
        "policyObject": {
          "specializations": {
            "mapping_PolicyObject_NoClaimsDiscount": [
              { "identifier": { "Name": "CurrentNcd" }, "coefficient": 0.3, "protection": true },
              { "identifier": { "Name": "RenewalNcd" }, "coefficient": 0.1, "protection": false }
            ]
          }
        }
      }
    }
  }
}
```

Person lookups use `explorePerson` instead: `name` for the person's name and `ownedVehicles` for each vehicle, its policy specializations and its NCD entries. The normaliser reads `CurrentNcd` and `RenewalNcd` by identifier name and turns the coefficients into the displayed percentages.

#### Policies JSON

The `explorationVehicle: policies` and `explorationPerson: policies` requests return the policy history under `data.exploreVehicle.policies` or `data.explorePerson.policies`. Each policy carries `referenceCode`, `creationChannel`, `modifyDateUtc`, `effectiveDateOffset`, `expirationDateOffset`, `specializations.mapping_Policy_Insurer.insurer`, `specializations.mapping_Policy_Handling.policyRemarks`, `specializations.mapping_Policy_Motor.type`, its vehicle `objects` (registration number, make/model/type, NCD and termination reason) and its `persons` (Gears name, national identifier and policy role). A simplified shape:

```json
{
  "data": {
    "exploreVehicle": {
      "policies": [
        {
          "referenceCode": "...",
          "effectiveDateOffset": "...",
          "expirationDateOffset": "...",
          "specializations": {
            "mapping_Policy_Insurer": { "insurer": "..." },
            "mapping_Policy_Handling": { "policyRemarks": "..." },
            "mapping_Policy_Motor": { "type": "..." }
          },
          "objects": [
            {
              "specializations": {
                "mapping_Object_Motor_VehicleRegistration": { "number": "SBA1234G" },
                "mapping_Object_Motor_Vehicle": { "make": "...", "model": "...", "type": "..." }
              }
            }
          ],
          "persons": [
            {
              "specializations": {
                "mapping_Person_Gears": { "name": "..." },
                "mapping_Person_NationalIdentifier": { "nationalIdentifier": "..." }
              }
            }
          ]
        }
      ]
    }
  }
}
```

The app de-duplicates policies by reference, dates, vehicle and insurer, and extracts policy type, cancellation/termination dates and NCD protection from the policy objects.

#### Claims and accident reports JSON

Claims and accident reports come from the `claims` field on the same exploration root: `data.exploreVehicle.claims[]` or `data.explorePerson.claims[]` (person queries use the `claims with status` slice). The JSON selection includes:

- `id`, `referenceCode`, `type`, `status`, `paidAccess`, `versions[].submissionDate`
- `specializations.mapping_Claim_Event.eventDateOffset`, `mapping_Claim_Handling.clientSystemCreateDateOffset`
- `specializations.mapping_Claim_Category` and `mapping_Claim_Insurer.insurer`
- `specializations.mapping_Claim_Amounts[]` (`identifier`, `amount`, including `ValueClaimed`)
- `specializations.mapping_Claim_Accident.isLateReported`, `mapping_Claim_Motor_Checklist.anyInjuredPersons`, `anyOtherVehicleDamage`, and `mapping_Claim_Cause.detailedCircumstances`
- `persons[]` with `mapping_ClaimPerson` party side and function, `objects[]` with `mapping_ClaimObject_Motor_Liability` (`liabilityCode`, `liabilityPercent`)
- `matchedReports[]` (reference and vehicle registrations of linked reports) and `billableActions[]` (insurer)

A simplified record:

```json
{
  "referenceCode": "...",
  "type": { "Name": "ReportOnly" },
  "status": "...",
  "versions": [{ "submissionDate": "..." }],
  "specializations": {
    "mapping_Claim_Category": { "categoryEnumIdentifier": "...", "categoryEnumValueId": "..." },
    "mapping_Claim_Amounts": [{ "identifier": { "Name": "ValueClaimed" }, "amount": 12345.67 }],
    "mapping_Claim_Insurer": { "insurer": "..." },
    "mapping_Claim_Event": { "eventDateOffset": "..." },
    "mapping_Claim_Accident": { "isLateReported": false },
    "mapping_Claim_Motor_Checklist": { "anyInjuredPersons": false, "anyOtherVehicleDamage": false },
    "mapping_Claim_Cause": { "detailedCircumstances": "..." }
  },
  "matchedReports": [{ "referenceCode": "...", "policy": { "objects": [] } }],
  "billableActions": []
}
```

The app classifies a record whose type is `ReportOnly` as an accident report (`record_type: "accident_report"`); other records are claims. Each normalised entry carries the reference, type/category, status, event date, incurred amount, insurer, vehicle, claim year, submission date, liability code/percent, late-report and injury flags, linked reports, parties and purchasing insurer. `matchedReports` links a claim back to the related accident report reference(s).

Accident statistics are a separate JSON slice: `exploreVehicle` (used for VRN lookups and for the VRN-focused part of a person lookup) or `explorePerson` with `adhocStatistics.accidents[]` returns `{ total, startDate, endDate }` groups; for vehicle summaries the app converts those date windows into the "No. of accidents past 3 years" and "past 5 years" totals. The claimed-amount statistics slice returns `{ totalClaimedAmountsWhereTheVehicleWasInvolvedAsFirstPartyVehicle, startDate, endDate }` for vehicles, or `totalClaimedAmountsWhereThePersonWasInvolvedAsFirstPartyVehicleOwner` for persons; the app sums the windows covering the last 3 and 5 years. Detailed accident reports are the `ReportOnly` records in the claims slice, not a separate endpoint.

### Result and storage

Every exploration response is JSON and is parsed into the app's normalised result model: vehicle details, insurer and policy period, current and renewal NCD coefficients, NCD protection, accident counts for the last 3 and 5 years, claim totals and claim records. Review flags (missing vehicle data, NCD drop, accidents, claims, errors) are computed locally from those values. The normalised result and the raw response are written to the local SQLite database `history.db`. The UI renders summary cards and tables from the normalised result and keeps the raw JSON available under the lookup and in History. Reopening a history record reads the stored result instead of calling GEARS again. "Open in GEARS" navigates to the GEARS exploration page using the stored identifier and `billableActionID`, so the site opens the existing search rather than starting another one.

### Outlook COM process

Outlook integration runs inside the Python sidecar using `pywin32` (`pythoncom` and `win32com.client`) against the classic Outlook desktop profile on the same PC. Each operation calls `pythoncom.CoInitialize()`, acquires a process-wide `OUTLOOK_LOCK`, dispatches `Outlook.Application`, and gets the MAPI namespace with `GetNamespace("MAPI")`. The lock is shared by scanning, OTP reading, sending and folder moves so COM calls never overlap on the single-threaded Outlook object model; COM objects are released and `CoUninitialize()` runs in a `finally` block. The Tauri command handler runs sidecar requests on a blocking worker, so slow or busy Outlook COM calls do not freeze the desktop window.

For the monitor, the sidecar opens the default **Inbox** (`GetDefaultFolder(6)`) and **Junk** (`GetDefaultFolder(23)`) folders, sorts each `folder.Items` by `[ReceivedTime]` descending (newest first), and walks at most 500 items per folder within the scan window. For each item it reads the `EntryID`, `ReceivedTime`, `Subject`, sender and body. Sender SMTP addresses come from `SenderEmailAddress`, the sender's MAPI SMTP property (`http://schemas.microsoft.com/mapi/proptag/0x39FE001E`) or `GetExchangeUser().PrimarySmtpAddress`; `To` and `CC` addresses come from `item.Recipients` (types 1 and 2) using the same SMTP property/Exchange lookup with the raw `item.To`/`item.CC` text as fallback. Mail is matched against the configured subject filter and watched GEARS address (must be in To, not CC), then identifiers are extracted from the subject and body (`Body`, falling back to text stripped from `HTMLBody`). Processed Outlook `EntryID`s are kept in `email_monitor.json` so the same mail is not queued twice. When Outlook is closed or a COM call fails, the scan raises, the monitor logs the error, leaves the read watermark in place and retries on the next 10-second poll.

The Okta OTP reader uses the same MAPI access to search classic Outlook for the verification email, extracts the 6-digit code, and optionally moves that email to Deleted Items when the related setting is enabled. Sending a reply also uses COM: if the source mail's `EntryID` is known, the app calls `GetItemFromID(entryId)` and `Reply()` on the original item (otherwise `CreateItem(0)`), sets `To`/`Subject`, sets `BodyFormat = 2` (HTML), writes `HTMLBody` generated from the plain-text reply paragraphs (falling back to `Body`), and calls `Send()`. If "Move checked email to folder" is configured, the post-send move resolves the folder with `GetFolderFromID(folder EntryID, store ID)` and calls `item.Move(folder)`, storing the returned `EntryID`. The folder picker walks the primary mailbox's folder tree up to two levels (maximum 250 folders) and records each folder's `EntryID`, `StoreID`, name and path.

## Architecture

The desktop shell is Tauri 2: a Rust binary that owns the native window, updater and the Python sidecar process. The UI is React and TypeScript built with Vite. The sidecar, `gearless-sidecar.exe`, is a PyInstaller build of the Python backend; Tauri communicates with it over JSON lines on stdin/stdout, and the sidecar routes those requests through the existing Flask app using its test client. The Python side owns the Okta/GEARS HTTP client, Playwright browser profile, Outlook COM integration, template rendering and SQLite history. Data stays under `%LOCALAPPDATA%\gearless`.

## Install

Download `gearless-setup.exe` from the [latest release](../../releases/latest). The installer is per-user, writes the application to `%LOCALAPPDATA%\Programs\gearless`, creates desktop and Start Menu shortcuts, and keeps all data in `%LOCALAPPDATA%\gearless`.

## Data and privacy

Everything the app stores is under `%LOCALAPPDATA%\gearless`: `token.json` holds the cached bearer token and expiry; `config.json` holds DPAPI-encrypted GEARS credentials and login settings; `email_monitor.json` holds automation settings and its retry queue; `history.db` holds the SQLite lookup and mail history with raw JSON results; `chrome-profile` is the dedicated Playwright browser profile; and `app.log` is the sidecar log. The app connects to GEARS/Okta for authentication, lookups and Open in GEARS, reads/moves/sends mail through the local Outlook profile, and checks GitHub Releases for updates. It has no server component of its own.

## Security risk

The security risk of using this client is virtually the same as using the original GEARS web client. Requests go directly from the PC to the same GEARS and Okta HTTPS endpoints with the same bearer token and the same GraphQL API the browser uses; there is no intermediary service operated by gearless. A token or set of credentials gives the same level of access as a signed-in GEARS browser session, and the app can only perform actions that the signed-in GEARS account and the local Outlook profile are allowed to perform, including billable searches and sending or moving mail.

The local exposure is also comparable to a browser. `token.json` is a plain JSON token cache in the user profile, similar to browser session storage, while the saved password is protected by Windows DPAPI for that user. Anyone or any process running as that Windows user could read the cached token, the browser profile or `history.db`, just as they could read a logged-in browser profile or its saved session. Results fetched from GEARS are stored locally in `history.db`. The additional consideration is that gearless is third-party software running on the PC; keep the Windows account and machine trusted, and review or build from the source if that matters for the deployment.

## Limitations

This client is limited to the parameters that GEARS provides over HTTPS; if those change, the code can break entirely. The main limitations are:

- **GEARS and Okta can change without notice.** gearless is a third-party client built around GEARS's current web behaviour: its GraphQL operations, field names, response shape, headers, token storage and Okta tenant configuration. GEARS or Okta can change any of those, or add or change MFA, OTP delivery, rate limiting or bot controls, at any time. When that happens sign-in, search, specific result fields, Open in GEARS or automation can stop working or return incomplete data until gearless is updated. There is no official API contract or compatibility guarantee.
- **Results depend on the GEARS account and billing rules.** The app uses the signed-in user's GEARS entitlements and submits billable searches through the same `billableActionID` mechanism as the site. GEARS can change billing behaviour, rate limits, billable ID lifetime or field-level permissions. gearless avoids automatic retries of the billable search and runs one billable search at a time, but the user remains responsible for searches made through the client. Open in GEARS can fail once the stored billable search ID expires; running a fresh lookup creates a new one.
- **Classic Outlook desktop is required for mail features.** Outlook automation, OTP reading, reply sending and folder moves use Outlook COM (`Outlook.Application` and the MAPI namespace). They need classic Outlook installed, running and signed in to the same Windows profile. The new Outlook, Outlook on the web, shared or secondary mailboxes outside the primary mailbox's default Inbox/Junk folders, and other mail clients are not supported. Outlook being closed, slow or blocked by a COM prompt prevents those operations; Office updates or security policies can also break or restrict COM automation. If the Okta email is not available through Outlook, the OTP must be entered manually.
- **Automation only covers matching mail while the app is running.** The monitor checks the Inbox and Junk folders of the primary mailbox, limited per scan, and only processes mail that satisfies the configured subject, recipient and identifier rules. Unusual labels, forwarded bodies, attachments without text in the body, mail in other folders, or mail outside the lookback/scan limits may be missed. The retry queue runs only while gearless is open.
- **Parsing and normalisation are best effort.** Local identifier validation covers the supported NRIC/FIN/UEN/Workpass/VRN patterns; unusual identifiers or plates without the expected format/checksum can be rejected. Insurer names, policy/claim/accident records and date windows are mapped from the fields GEARS returns. Unknown codes are shown as raw values, and fields not present in the current GEARS response (or a slice that GEARS rejects) are omitted. Review flags and 3/5-year totals are derived from those responses and are aids, not an authoritative underwriting or claims record.
- **Browser sign-in depends on the local browser stack.** Browser sign-in uses Playwright with a dedicated browser profile and the installed Chrome/Edge environment. Browser updates, Playwright compatibility, corporate browser policy or Okta changing its login pages can affect automated sign-in. Browserless mode avoids the browser but still depends on the Okta API flow and OTP delivery working as expected.
- **Windows-only and local-only.** gearless targets Windows x64 with the WebView2 runtime. History and settings stay on one Windows account and PC; there is no sync, shared database, backup or multi-user support, and deleting history in the app is permanent. The app has to run on the PC where the lookups and Outlook access happen; closing it stops monitoring and pending retries.

## License

MIT. See [LICENSE](LICENSE).
