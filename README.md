# gearless

A local Windows desktop app that watches classic Outlook for NCD CHECK emails, runs checks in GEARS, keeps a local history, and helps prepare reply emails.

> **Educational purposes only.** This is a personal hobby project. It is not affiliated with, sponsored by, or endorsed by GEARS, ECICS, Shift Technology, Okta, Microsoft, or any insurer. Use it at your own risk and make sure your use complies with the terms, policies, and laws that apply to you. The software is provided "as is", without warranty of any kind.

## Features

- **Outlook monitoring**: watches classic Outlook for matching `NCD CHECK` emails and picks up the labelled NRIC/FIN/UEN/Workpass/VRN automatically.
- **GEARS checks**: runs NRIC/FIN/UEN/Workpass/VRN checks and opens the matching GEARS page using the existing billable search ID.
- **Review queue**: flags missing data, lower NCD, accidents, and claims.
- **Mailing**: prepares replies from templates, previews/edits them, and sends through Outlook.
- **History**: local searchable check and email history with sorting, filters, pagination, and deletion.
- **Automatic updates**: checks GitHub Releases on launch and from the **Settings → Update** card, using the official Tauri updater with signed update packages.
- **Local-first data**: credentials are encrypted with Windows DPAPI and stay on the PC.

## Download

Download the latest `gearless-setup.exe` from [GitHub Releases](../../releases/latest).

- Windows 10 or 11 (x64)
- WebView2 Runtime (built into Windows 11; Windows 10 may need the runtime)
- Classic Outlook desktop for automatic OTP/email reading
- Google Chrome or Microsoft Edge for browser sign-in

The installer is per-user and does not need administrator rights. Windows SmartScreen may warn because the installer is not code-signed. Verify the file by downloading it from this repository's Releases page.

## First-time setup

1. Run `gearless-setup.exe`.
2. Open gearless from the Desktop or Start Menu.
3. Click the account button at the bottom-left of the sidebar and choose **GEARS account**, then enter your GEARS email and password.
4. Start automation from the Dashboard or Settings if you want background email monitoring.
5. Use **Settings → Update** to check for a newer version.

## Data and privacy

All app data stays under `%LOCALAPPDATA%\gearless\`:

- `token.json` — cached authorization token
- `config.json` — DPAPI-encrypted saved credentials
- `email_monitor.json` — automation settings and retry queue
- `history.db` — local search history
- `chrome-profile\` — dedicated browser profile for GEARS sign-in
- `app.log` — application log

Nothing is sent anywhere except the services the app needs to talk to: Microsoft Outlook on the local PC, GEARS/Okta, and GitHub Releases for update checks. No credentials, tokens, or private keys are committed to this repository.

## Updates

The app uses the official [`tauri-plugin-updater`](https://v2.tauri.app/plugin/updater/).

- Update checks read `latest.json` from the latest GitHub Release.
- Release installers are signed with a Tauri updater private key; the matching public key is embedded in the app. Do not disable signature verification.
- On launch, the app checks quietly and shows a toast with **Update now** if a newer version exists. **Settings → Update** shows the current status and provides **Check for updates** / **Update now**.
- Installing an update closes the app, runs the new NSIS installer in passive mode, and restarts the new version.

### Publishing an update

1. Bump the version in `app/desktop/package.json`, `app/desktop/src-tauri/tauri.conf.json`, `app/desktop/src-tauri/Cargo.toml`, and `app/desktop/src/hooks/use-updater.ts` (`DEFAULT_VERSION`), then refresh the lock files.
2. Commit and push the changes.
3. Create and push a matching version tag, for example `v2.2.6`:

   ```powershell
   git tag v2.2.6
   git push origin v2.2.6
   ```

4. The `.github/workflows/release.yml` workflow builds the Python sidecar, frontend, Tauri app, NSIS installer, signature, and `latest.json`, then publishes the release. The released `gearless-setup.exe` and `latest.json` are picked up by installed copies.

The updater signing private key is stored in the GitHub Actions secret `TAURI_SIGNING_PRIVATE_KEY` (and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` if the key has a password). Keep a secure backup of the private key: if it is lost, existing installations cannot be updated.

## Build from source

Prerequisites: Windows x64, Python 3.12+, Node.js 22+, Rust stable, and the Tauri CLI (`npm install` in `app/desktop` installs it).

```powershell
# 1. Sidecar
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

# 3. Tauri NSIS installer (needs the updater signing key)
$env:TAURI_SIGNING_PRIVATE_KEY = "$env:USERPROFILE\.tauri\gearless-updater.key"
npx tauri build --bundles nsis
Pop-Location
```

The NSIS installer and signature are written to `app/desktop/src-tauri/target/release/bundle/nsis/`.

For UI work without building the desktop app, use `npm run dev` in `app/desktop` and open the Vite URL with `?mock` (for example `http://localhost:1420/?mock`) to run against the mock backend.

## Project layout

- `app/backend/` — Python Flask sidecar (Outlook COM, GEARS/Okta login, history, email monitor)
- `app/desktop/` — React + TypeScript UI and Tauri Rust shell
- `app/desktop/src-tauri/` — Tauri configuration, updater setup, NSIS template
- `.github/workflows/release.yml` — automated build and GitHub Release pipeline

## License and disclaimer

MIT License. See [LICENSE](LICENSE).

This project is for educational purposes only and is a hobby work project. It is not a commercial product and is not affiliated with or endorsed by any insurer, GEARS, Okta, Microsoft, or other third party. You are responsible for how you use it, including complying with any applicable terms of service and data-protection requirements.
