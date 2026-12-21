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
use tauri::{AppHandle, Emitter, Manager, RunEvent, State};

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
            Ok(()) => state.restart(),
            Err(message) => state.fail(message),
        }
    });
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
            app.manage(Arc::new(SidecarState::new(local_data)));
            let state = Arc::clone(&app.state::<Arc<SidecarState>>());
            thread::spawn(move || state.restart());
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build Study Cockpit");
    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            handle.state::<Arc<SidecarState>>().shutdown();
        }
    });
}
