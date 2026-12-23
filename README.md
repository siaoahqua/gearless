# gearless

Third party client for GEARS.

gearless is a Windows desktop client for GEARS (the NCD and vehicle exploration portal). Its main workflow is manual lookup: enter an identifier, send the same search and exploration requests the GEARS web app sends, and read the result as a compact summary backed by the raw JSON. Local history, review flags and reply drafting are built around that lookup. Outlook monitoring is an optional feature that runs the same lookup automatically for matching mail.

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

The response has the same shape, with the selected fields under `data.exploreVehicle` or `data.explorePerson`. The client splits the exploration into several slices - identity and owned vehicles, policies, NCD, accident statistics, claimed amounts and claim records - and requests them in separate JSON calls. These read-only calls are retried on network errors, HTTP 429 and 5xx responses with backoff, using `Retry-After` when provided; each request has a 60 second timeout. GraphQL `errors` in the response are treated as failures. If a person identifier and a VRN are both supplied, the person record is loaded first and the VRN selects the matching owned vehicle; otherwise the VRN is queried directly.

### Result and storage

Every exploration response is JSON and is parsed into the app's normalised result model: vehicle details, insurer and policy period, current and renewal NCD coefficients, NCD protection, accident counts for the last 3 and 5 years, claim totals and claim records. Review flags (missing vehicle data, NCD drop, accidents, claims, errors) are computed locally from those values. The normalised result and the raw response are written to the local SQLite database `history.db`. The UI renders summary cards and tables from the normalised result and keeps the raw JSON available under the lookup and in History. Reopening a history record reads the stored result instead of calling GEARS again. "Open in GEARS" navigates to the GEARS exploration page using the stored identifier and `billableActionID`, so the site opens the existing search rather than starting another one.

### Outlook automation

When enabled, the monitor polls classic Outlook through COM every 10 seconds for mail matching the configured subject and label rules. Matched mail is queued and processed through the same search and exploration flow above. The reply is built from the selected template using that result, can be edited, and is sent through Outlook; the source mail can optionally be moved to a configured folder.

## Architecture

The desktop shell is Tauri 2: a Rust binary that owns the native window, updater and the Python sidecar process. The UI is React and TypeScript built with Vite. The sidecar, `gearless-sidecar.exe`, is a PyInstaller build of the Python backend; Tauri communicates with it over JSON lines on stdin/stdout, and the sidecar routes those requests through the existing Flask app using its test client. The Python side owns the Okta/GEARS HTTP client, Playwright browser profile, Outlook COM integration, template rendering and SQLite history. Data stays under `%LOCALAPPDATA%\gearless`.

## Install

Download `gearless-setup.exe` from the [latest release](../../releases/latest). The installer is per-user, writes the application to `%LOCALAPPDATA%\Programs\gearless`, creates desktop and Start Menu shortcuts, and keeps all data in `%LOCALAPPDATA%\gearless`.

## Data and privacy

Everything the app stores is under `%LOCALAPPDATA%\gearless`: `token.json` holds the cached bearer token and expiry; `config.json` holds DPAPI-encrypted GEARS credentials and login settings; `email_monitor.json` holds automation settings and its retry queue; `history.db` holds the SQLite lookup and mail history with raw JSON results; `chrome-profile` is the dedicated Playwright browser profile; and `app.log` is the sidecar log. The app connects to GEARS/Okta for authentication, lookups and Open in GEARS, reads/moves/sends mail through the local Outlook profile, and checks GitHub Releases for updates. It has no server component of its own.

### Security risk

The security risk of using this client is virtually the same as using the original GEARS web client. Requests go directly from the PC to the same GEARS and Okta HTTPS endpoints with the same bearer token and the same GraphQL API the browser uses; there is no intermediary service operated by gearless. A token or set of credentials gives the same level of access as a signed-in GEARS browser session, and the app can only perform actions that the signed-in GEARS account and the local Outlook profile are allowed to perform, including billable searches and sending or moving mail.

The local exposure is also comparable to a browser. `token.json` is a plain JSON token cache in the user profile, similar to browser session storage, while the saved password is protected by Windows DPAPI for that user. Anyone or any process running as that Windows user could read the cached token, the browser profile or `history.db`, just as they could read a logged-in browser profile or its saved session. Results fetched from GEARS are stored locally in `history.db`. The additional consideration is that gearless is third-party software running on the PC; keep the Windows account and machine trusted, and review or build from the source if that matters for the deployment.
