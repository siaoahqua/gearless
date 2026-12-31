#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::Serialize;
use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Write};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::Mutex;
use tauri::{Emitter, LogicalSize, Manager};
use tauri_plugin_updater::UpdaterExt;

struct Sidecar {
    child: Child,
    stdin: ChildStdin,
    stdout: BufReader<ChildStdout>,
    next_id: u64,
}

impl Sidecar {
    fn spawn(app: &tauri::AppHandle) -> Result<Self, String> {
        let mut candidates: Vec<std::path::PathBuf> = Vec::new();
        if let Ok(resource_dir) = app.path().resource_dir() {
            candidates.push(resource_dir.join("sidecar").join("gearless-sidecar.exe"));
            candidates.push(resource_dir.join("gearless-sidecar.exe"));
        }
        if let Ok(exe) = std::env::current_exe() {
            if let Some(dir) = exe.parent() {
                candidates.push(dir.join("sidecar").join("gearless-sidecar.exe"));
                candidates.push(dir.join("gearless-sidecar.exe"));
            }
        }
        if let Ok(cwd) = std::env::current_dir() {
            candidates.push(cwd.join("src-tauri").join("sidecar").join("gearless-sidecar.exe"));
            candidates.push(cwd.join("sidecar").join("gearless-sidecar.exe"));
            candidates.push(
                cwd.join("..")
                    .join("backend")
                    .join("dist")
                    .join("gearless-sidecar.exe"),
            );
        }

        let path = candidates
            .into_iter()
            .find(|candidate| candidate.is_file())
            .ok_or_else(|| "gearless-sidecar.exe was not found".to_string())?;

        let mut command = Command::new(path);
        command
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x08000000); // CREATE_NO_WINDOW
        }

        let mut child = command
            .spawn()
            .map_err(|error| format!("could not start sidecar: {error}"))?;
        let stdin = child
            .stdin
            .take()
            .ok_or_else(|| "sidecar stdin unavailable".to_string())?;
        let stdout = child
            .stdout
            .take()
            .ok_or_else(|| "sidecar stdout unavailable".to_string())?;

        Ok(Self {
            child,
            stdin,
            stdout: BufReader::new(stdout),
            next_id: 1,
        })
    }

    fn request(
        &mut self,
        path: &str,
        method: &str,
        body: Option<Value>,
    ) -> Result<(u16, Value), String> {
        let id = self.next_id;
        self.next_id += 1;
        let payload = json!({
            "id": id,
            "path": path,
            "method": method,
            "body": body,
        });
        writeln!(self.stdin, "{payload}")
            .map_err(|error| format!("sidecar write failed: {error}"))?;
        self.stdin
            .flush()
            .map_err(|error| format!("sidecar flush failed: {error}"))?;

        loop {
            let mut line = String::new();
            let read = self
                .stdout
                .read_line(&mut line)
                .map_err(|error| format!("sidecar read failed: {error}"))?;
            if read == 0 {
                return Err("sidecar stopped unexpectedly".to_string());
            }
            if line.trim().is_empty() {
                continue;
            }
            let value: Value = match serde_json::from_str(&line) {
                Ok(value) => value,
                Err(_) => continue,
            };
            if value.get("id").and_then(Value::as_u64) != Some(id) {
                continue;
            }
            let status = value
                .get("status")
                .and_then(Value::as_u64)
                .unwrap_or(500) as u16;
            let data = value.get("data").cloned().unwrap_or(Value::Null);
            return Ok((status, data));
        }
    }
}

#[tauri::command]
async fn api_request(
    app: tauri::AppHandle,
    path: String,
    method: String,
    body: Option<Value>,
) -> Result<Value, String> {
    let (status, data) = tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<Mutex<Sidecar>>();
        let mut sidecar = state
            .lock()
            .map_err(|_| "sidecar lock poisoned".to_string())?;
        sidecar.request(&path, &method, body)
    })
    .await
    .map_err(|error| format!("sidecar task failed: {error}"))??;
    Ok(json!({ "status": status, "data": data }))
}

fn stop_child(child: &mut Child) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        let pid = child.id().to_string();
        let _ = Command::new("taskkill")
            .args(["/PID", &pid, "/T", "/F"])
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(0x08000000)
            .status();
    }
    let _ = child.kill();
    let _ = child.wait();
}

fn stop_sidecar(app: &tauri::AppHandle) {
    if let Some(state) = app.try_state::<Mutex<Sidecar>>() {
        if let Ok(mut sidecar) = state.lock() {
            stop_child(&mut sidecar.child);
        }
    }
}

#[cfg(windows)]
fn notify_shell_icon_refresh() {
    use std::ffi::c_void;
    use std::os::windows::ffi::OsStrExt;
    use std::path::{Path, PathBuf};
    use windows_sys::Win32::UI::Shell::{
        SHChangeNotify, SHCNE_ASSOCCHANGED, SHCNE_UPDATEITEM, SHCNF_IDLIST, SHCNF_PATHW,
    };

    fn notify_path(path: &Path) {
        let mut wide: Vec<u16> = path.as_os_str().encode_wide().collect();
        wide.push(0);
        unsafe {
            SHChangeNotify(
                SHCNE_UPDATEITEM as i32,
                SHCNF_PATHW,
                wide.as_ptr() as *const c_void,
                std::ptr::null(),
            );
        }
    }

    if let Ok(exe) = std::env::current_exe() {
        notify_path(&exe);
    }
    if let Ok(appdata) = std::env::var("APPDATA") {
        let shortcut = PathBuf::from(appdata)
            .join("Microsoft")
            .join("Windows")
            .join("Start Menu")
            .join("Programs")
            .join("gearless.lnk");
        if shortcut.exists() {
            notify_path(&shortcut);
        }
    }

    // Refresh the Windows icon cache once after each app version change so
    // Explorer/taskbar do not keep an icon from a previous release.
    let version = env!("CARGO_PKG_VERSION");
    let marker = std::env::var("LOCALAPPDATA").ok().map(|dir| {
        PathBuf::from(dir)
            .join("gearless")
            .join("shell-icon-version.txt")
    });
    let changed = match marker {
        Some(marker) => {
            let previous = std::fs::read_to_string(&marker).unwrap_or_default();
            if previous.trim() != version {
                if let Some(parent) = marker.parent() {
                    let _ = std::fs::create_dir_all(parent);
                }
                let _ = std::fs::write(&marker, version);
                true
            } else {
                false
            }
        }
        None => true,
    };
    if changed {
        unsafe {
            SHChangeNotify(
                SHCNE_ASSOCCHANGED as i32,
                SHCNF_IDLIST,
                std::ptr::null(),
                std::ptr::null(),
            );
        }
    }
}

#[cfg(windows)]
fn apply_windows_icons(window: &tauri::WebviewWindow) {
    use windows_sys::Win32::Foundation::{LPARAM, WPARAM};
    use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        GetSystemMetrics, LoadImageW, SendMessageW, ICON_BIG, ICON_SMALL, IMAGE_ICON,
        LR_DEFAULTCOLOR, SM_CXICON, SM_CXSMICON, SM_CYICON, SM_CYSMICON, WM_SETICON,
    };

    let Ok(hwnd) = window.hwnd() else {
        return;
    };
    unsafe {
        let instance = GetModuleHandleW(std::ptr::null());
        let resource = 32512usize as *const u16;
        for (slot, cx, cy) in [
            (ICON_BIG, SM_CXICON, SM_CYICON),
            (ICON_SMALL, SM_CXSMICON, SM_CYSMICON),
        ] {
            let width = GetSystemMetrics(cx);
            let height = GetSystemMetrics(cy);
            let icon = LoadImageW(
                instance,
                resource,
                IMAGE_ICON,
                width,
                height,
                LR_DEFAULTCOLOR,
            );
            if !icon.is_null() {
                SendMessageW(
                    hwnd.0 as _,
                    WM_SETICON,
                    slot as WPARAM,
                    icon as isize as LPARAM,
                );
            }
        }
    }
}

#[derive(Serialize)]
struct UpdateInfo {
    version: String,
    current_version: String,
    notes: Option<String>,
    date: Option<String>,
}

#[tauri::command]
async fn check_update(app: tauri::AppHandle) -> Result<Option<UpdateInfo>, String> {
    let updater = app.updater().map_err(|error| error.to_string())?;
    let update = updater
        .check()
        .await
        .map_err(|error| error.to_string())?;
    Ok(update.map(|update| UpdateInfo {
        version: update.version,
        current_version: update.current_version,
        notes: update.body,
        date: update.date.map(|date| date.to_string()),
    }))
}

#[tauri::command]
async fn install_update(app: tauri::AppHandle) -> Result<(), String> {
    let exit_handle = app.clone();
    let mut update = app
        .updater_builder()
        .on_before_exit(move || {
            stop_sidecar(&exit_handle);
            exit_handle.cleanup_before_exit();
        })
        .build()
        .map_err(|error| error.to_string())?
        .check()
        .await
        .map_err(|error| error.to_string())?
        .ok_or_else(|| "gearless is already up to date.".to_string())?;
    update.timeout = Some(std::time::Duration::from_secs(300));
    let progress_handle = app.clone();
    let mut downloaded: u64 = 0;
    update
        .download_and_install(
            move |chunk_length, content_length| {
                downloaded += chunk_length as u64;
                let _ = progress_handle.emit(
                    "updater-progress",
                    json!({ "downloaded": downloaded, "total": content_length }),
                );
            },
            || {},
        )
        .await
        .map_err(|error| error.to_string())?;
    Ok(())
}

#[tauri::command]
fn quit_app(app: tauri::AppHandle, state: tauri::State<'_, Mutex<Sidecar>>) {
    if let Ok(mut sidecar) = state.lock() {
        stop_child(&mut sidecar.child);
    }
    app.exit(0);
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_updater::Builder::new().build())
        .setup(|app| {
            if let Some(window) = app.get_webview_window("main") {
                #[cfg(windows)]
                {
                    apply_windows_icons(&window);
                    notify_shell_icon_refresh();
                }
                if let Ok(Some(monitor)) = window.current_monitor() {
                    let logical = monitor.size().to_logical::<f64>(monitor.scale_factor());
                    let width = (logical.width - 80.0).clamp(900.0, 1400.0);
                    let height = (logical.height - 80.0).clamp(600.0, 900.0);
                    let _ = window.set_size(LogicalSize::new(width, height));
                    let _ = window.center();
                }
            }

            let sidecar = Sidecar::spawn(app.handle())
                .map_err(|error| -> Box<dyn std::error::Error> { error.into() })?;
            app.manage(Mutex::new(sidecar));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            api_request,
            quit_app,
            check_update,
            install_update
        ])
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app, event| {
            if let tauri::RunEvent::Exit = event {
                stop_sidecar(app);
            }
        });
}
