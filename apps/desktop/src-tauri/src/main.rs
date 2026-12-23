#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod bootstrap;
#[cfg(test)]
mod bootstrap_tests;
mod sidecar;
#[cfg(test)]
mod sidecar_tests;

use std::sync::Arc;
use std::thread;

use sidecar::{SidecarInfo, SidecarState};
use tauri::{AppHandle, Emitter, Manager, RunEvent, State, WindowEvent};

#[tauri::command]
fn sidecar_info(state: State<'_, Arc<SidecarState>>) -> SidecarInfo {
    state.info()
}

#[tauri::command]
fn sidecar_restart(state: State<'_, Arc<SidecarState>>) {
    let state = Arc::clone(&state);
    state.begin();
    thread::spawn(move || state.restart());
}

#[tauri::command]
fn mcp_path(app: AppHandle) -> Result<String, String> {
    let local_data = app
        .path()
        .app_local_data_dir()
        .map_err(|error| error.to_string())?;
    let venv = bootstrap::venv_dir(&local_data);
    Ok(bootstrap::venv_mcp(&venv, cfg!(windows))
        .to_string_lossy()
        .into_owned())
}

#[tauri::command]
fn bootstrap_run(app: AppHandle, state: State<'_, Arc<SidecarState>>) {
    let state = Arc::clone(&state);
    state.begin();
    thread::spawn(move || {
        let outcome = sync_environment(&app);
        match outcome {
            Ok(()) => {
                bootstrap::write_stamp(&state_data(&app), bootstrap::SIDECAR_BUILD);
                state.restart()
            }
            Err(message) => state.fail(message),
        }
    });
}

fn state_data(app: &AppHandle) -> std::path::PathBuf {
    app.path().app_local_data_dir().unwrap_or_default()
}

fn sync_environment(app: &AppHandle) -> Result<(), String> {
    let resource_dir = app
        .path()
        .resource_dir()
        .map_err(|error| error.to_string())?;
    let local_data = app
        .path()
        .app_local_data_dir()
        .map_err(|error| error.to_string())?;
    let path_var = std::env::var_os("PATH").unwrap_or_default();
    let uv = bootstrap::find_uv(&path_var, cfg!(windows))
        .ok_or_else(|| "uv was not found on PATH".to_string())?;
    let command = bootstrap::sync_command(&uv, &resource_dir.join("sidecar"), &local_data);
    bootstrap::run_sync(&command, |line| {
        let _ = app.emit("bootstrap-progress", line);
    })
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![
            sidecar_info,
            sidecar_restart,
            bootstrap_run,
            mcp_path
        ])
        .setup(|app| {
            let local_data = app.path().app_local_data_dir()?;
            let resource_dir = app.path().resource_dir().ok();
            app.manage(Arc::new(SidecarState::new(local_data, resource_dir)));
            let state = Arc::clone(&app.state::<Arc<SidecarState>>());
            thread::spawn(move || state.restart());
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                // Hide at once and stop the sidecar off the UI thread, so the
                // window never hangs on screen while the sidecar shuts down.
                api.prevent_close();
                let _ = window.hide();
                let handle = window.app_handle().clone();
                thread::spawn(move || {
                    handle.state::<Arc<SidecarState>>().shutdown();
                    handle.exit(0);
                });
            }
        })
        .build(tauri::generate_context!())
        .expect("failed to build Study Cockpit");
    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            handle.state::<Arc<SidecarState>>().shutdown();
        }
    });
}
