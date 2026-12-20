#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod sidecar;
#[cfg(test)]
mod sidecar_tests;

use std::sync::Arc;
use std::thread;

use sidecar::{SidecarInfo, SidecarState};
use tauri::{Manager, RunEvent, State};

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

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Arc::new(SidecarState::new()))
        .invoke_handler(tauri::generate_handler![sidecar_info, sidecar_restart])
        .setup(|app| {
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
