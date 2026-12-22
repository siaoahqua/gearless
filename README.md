# gearless

A third-party Windows desktop client for **GEARS** (the NCD/vehicle exploration portal). It gives faster identifier lookup, structured results, local history, a review queue, reply drafting and optional Outlook-driven automation.

The app is a client first: automation is one feature built on top of the same lookup pipeline used by manual search.

## What it provides

- **Identifier lookup**: NRIC, FIN, UEN, Workpass and VRN checks with local format/checksum validation.
- **Structured output**: GEARS exploration data turned into a readable summary (insurer, policy period, current/renewal NCD, NCD protection, vehicles, accident and claim history).
- **Local history**: every lookup stored in SQLite with the full raw JSON result, searchable/filterable and exportable via copy.
- **Review queue**: cases that need attention are surfaced automatically (missing vehicle data, NCD drop, open claims, accidents in the last 3 years, API errors).
- **Mailing**: builds replies from templates using a lookup result, allows editing before sending, and records sent mail.
- **Outlook automation**: optionally watches classic Outlook for matching NCD CHECK mail and runs the same lookup flow in the background.

## How a lookup works

gearless sits in front of the GEARS web application and uses the same services the browser does.

1. **Classify the input.** The identifier is detected and normalised locally: NRIC/FIN checksum, VRN plate patterns, UEN and Workpass formats. Person identifiers are prioritised over VRNs when both are present.
2. **Authenticate with GEARS/Okta.** Saved credentials are read from Windows DPAPI storage (`config.json` under `%LOCALAPPDATA%\gearless`). The app signs in through Okta using either a dedicated Chrome/Edge browser profile (Playwright) or the browserless HTTP flow. The Okta one-time code is read from classic Outlook via COM, or requested in-app. The bearer token is cached in `token.json` and refreshed automatically.
3. **Run the GEARS search.** The app calls the GEARS GraphQL endpoint (`https://www.gears.com.sg/api/graphql`) with the bearer token and the site's expected headers. The search returns a `billableActionID` for that lookup; only one billable search runs at a time.
4. **Fetch exploration details.** Using that `billableActionID`, the app requests the person/vehicle exploration data from GEARS (the same pages the web app loads at `/exploration/person` or `/exploration/vehicle`). If a person identifier was supplied, the person record is fetched first and the VRN is used to focus that person's owned vehicle; otherwise the VRN is queried directly.
5. **Build the output.** The GEARS payload is parsed and normalised into the app's result model: policies, insurers, NCD values, NCD protection, vehicles, accidents and claims. Review reasons are computed locally from those values. The normalised result and raw payload are saved to `history.db` (SQLite).
6. **Display and reuse.** The UI renders the summary cards, vehicle table and reasons, with the raw JSON available underneath. Opening a history entry reads the stored result rather than calling GEARS again. **Open in GEARS** builds the exploration URL with the stored `billableActionID`, so the site loads the existing search without submitting another billable request.

When Outlook automation is enabled, the monitor polls classic Outlook over COM every 10 seconds, matches mail by subject and body labels, runs the same pipeline, stores the check, and creates a reply draft from the selected template. Replies can be reviewed/edited and sent through Outlook; the source mail can optionally be moved to a folder.

## Architecture

| Layer | Technology | Role |
| --- | --- | --- |
| Desktop shell | Tauri 2 (Rust) | Native window, sidecar process management, updater, app lifecycle |
| UI | React 19 + TypeScript + Vite | Dashboard, search, review, history, mailing and settings screens |
| Backend sidecar | Python (Flask app used through its test client) | GEARS/Okta client, SQLite history, Outlook COM integration, templates |
| Browser automation | Playwright | Dedicated browser profile for browser sign-in and Open in GEARS session |
| Storage | SQLite + JSON files | History database, config, encrypted credentials, token cache |
| Updates | `tauri-plugin-updater` | GitHub Releases manifest, signature verification, NSIS update install |

The Tauri shell starts `gearless-sidecar.exe` as a child process and talks to it over a JSON-lines request/response protocol on stdin/stdout. The sidecar exposes the existing Flask routes unchanged, so manual checks, automation and history all go through one code path.

## Install

Download `gearless-setup.exe` from the [latest GitHub release](../../releases/latest).

Requirements:

- Windows 10 or 11 (x64)
- WebView2 Runtime (included with Windows 11; available as a runtime update on Windows 10)
- Classic Outlook desktop for OTP reading, mail monitoring and reply sending
- Chrome or Edge for browser sign-in

The installer is per-user (`%LOCALAPPDATA%\Programs\gearless`), does not need administrator rights, and keeps app data in `%LOCALAPPDATA%\gearless`.

## Data and privacy

All application data stays in `%LOCALAPPDATA%\gearless\`:

- `token.json` — cached GEARS bearer token
- `config.json` — DPAPI-encrypted GEARS credentials and login mode
- `email_monitor.json` — automation settings and retry queue
- `history.db` — local SQLite history
- `chrome-profile\` — dedicated browser profile for GEARS sign-in
- `app.log` — Python sidecar log

The app makes network requests only to GEARS/Okta for authentication and lookups, and to GitHub Releases for update checks.

## Updates and release files

The app uses the official Tauri updater against this repository's GitHub Releases:

1. On launch (after a short delay) and from **Settings → Update**, the app downloads `latest.json` from the latest release.
2. `latest.json` gives the new version, installer URL and detached signature.
3. If a newer version exists, the app shows an update-available toast with **Update now**, and the Settings card shows the new version.
4. **Update now** downloads `gearless-setup.exe`, verifies it against the public key embedded in the app, runs the NSIS installer in passive update mode (`/P /UPDATE /R`), and the installer restarts the app.

Release assets:

- `gearless-setup.exe` — the Windows NSIS installer. This is the only file needed for a manual install.
- `gearless-setup.exe.sig` — the detached minisign signature for the installer, produced by the Tauri updater signing key. Existing apps use it (via `latest.json`) to verify the download; it is not needed when installing manually.
- `latest.json` — the updater manifest consumed by installed copies.

The private signing key is not in the repository. It is stored locally at `%USERPROFILE%\.tauri\gearless-updater.key` and in the repository secret `TAURI_SIGNING_PRIVATE_KEY`. Keep a secure backup of the private key; losing it prevents future updates from being accepted by existing installations.

### Publishing an update

1. Update the version in `app/desktop/package.json`, `app/desktop/src-tauri/tauri.conf.json`, `app/desktop/src-tauri/Cargo.toml`, `app/desktop/src-tauri/Cargo.lock` and `app/desktop/src/hooks/use-updater.ts`.
2. Commit the change with a simple version message, then tag and push, for example:

   ```powershell
   git commit -am "v2.2.7"
   git tag v2.2.7
   git push origin main v2.2.7
   ```

3. `.github/workflows/release.yml` builds the Python sidecar, frontend, Tauri app, NSIS installer, signature and `latest.json`, then creates/updates the `v2.2.7` GitHub Release.

## Build from source

Prerequisites: Windows x64, Python 3.12+, Node.js 22+, Rust stable, and the Tauri CLI (installed by `npm ci` in `app/desktop`).

```powershell
# 1. Python sidecar
pip install -r app/backend/requirements.txt
Push-Location app/backend
pyinstaller --noconfirm --clean --workpath ..\..\build\sidecar-work --distpath ..\..\build\sidecar-dist gearless-sidecar.spec
Pop-Location
New-Item -ItemType Directory -Force app\desktop\src-tauri\sidecar | Out-Null
Copy-Item -Recurse -Force build\sidecar-dist\gearless-sidecar\* app\desktop\src-tauri\sidecar

# 2. Frontend
Push-Location app\desktop
npm ci
npm run build

# 3. Installer (requires the updater signing key)
$env:TAURI_SIGNING_PRIVATE_KEY = "$env:USERPROFILE\.tauri\gearless-updater.key"
npx tauri build --bundles nsis
Pop-Location
```

Installer output: `app/desktop/src-tauri/target/release/bundle/nsis/`.

For UI work without building the desktop app, run `npm run dev` in `app/desktop` and open the Vite URL with `?mock` (for example `http://localhost:1420/?mock`).

## Project layout

- `app/backend/` — Python sidecar: GEARS/Okta client, parsing, history, Outlook automation
- `app/desktop/` — React/TypeScript UI and Tauri Rust shell
- `app/desktop/src-tauri/` — Tauri config, updater setup, NSIS template
- `.github/workflows/release.yml` — automated build and GitHub Release pipeline

## Notes

- This is an independent third-party client and a personal hobby project. It depends on GEARS/Okta endpoints and the GEARS web UI's current GraphQL behaviour, so upstream changes can break lookups or sign-in.
- Use it only with accounts you are authorised to use, and in line with the terms and policies that apply to you.
- State-changing actions (billable searches, sending mail, moving mail) are user-triggered unless Outlook automation is explicitly enabled.

## License

MIT. See [LICENSE](LICENSE).
