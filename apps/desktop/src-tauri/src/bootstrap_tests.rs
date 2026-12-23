use std::ffi::OsString;
use std::fs;
use std::path::{Path, PathBuf};

use crate::bootstrap::*;
use crate::sidecar::SidecarInfo;

fn scratch(name: &str) -> PathBuf {
    let directory = std::env::temp_dir().join(format!("cockpit-{name}-{}", std::process::id()));
    let _ = fs::remove_dir_all(&directory);
    fs::create_dir_all(&directory).expect("scratch directory");
    directory
}

#[test]
fn finds_uv_on_the_path() {
    let root = scratch("uv-found");
    let bin = root.join("Zażółć gęślą");
    fs::create_dir_all(&bin).expect("bin directory");
    fs::write(bin.join("uv"), "").expect("uv file");
    let path = std::env::join_paths([root.join("empty"), bin.clone()]).expect("path");
    assert_eq!(find_uv(&path, false), Some(bin.join("uv")));
    assert_eq!(find_uv(&path, true), None);
    let _ = fs::remove_dir_all(root);
}

#[test]
fn finds_uv_exe_on_windows_layout() {
    let root = scratch("uv-exe");
    fs::write(root.join("uv.exe"), "").expect("uv file");
    let path = std::env::join_paths([root.clone()]).expect("path");
    assert_eq!(find_uv(&path, true), Some(root.join("uv.exe")));
    assert_eq!(find_uv(&path, false), None);
    let _ = fs::remove_dir_all(root);
}

#[test]
fn reports_missing_uv() {
    assert_eq!(find_uv(&OsString::new(), false), None);
}

#[test]
fn offers_the_install_command_for_each_system() {
    assert!(install_command(false).contains("astral.sh/uv/install.sh"));
    assert_eq!(install_command(true), "winget install --id=astral-sh.uv -e");
}

#[test]
fn builds_the_sync_command_with_spaces_and_polish_letters() {
    let command = sync_command(
        Path::new("/opt/uv"),
        Path::new("/Program Files/Żółw Cockpit/resources/sidecar"),
        Path::new("/home/zażółć/.local/share/app"),
    );
    assert_eq!(command.program, PathBuf::from("/opt/uv"));
    assert_eq!(
        command.args,
        vec![
            "sync",
            "--frozen",
            "--no-editable",
            "--project",
            "/Program Files/Żółw Cockpit/resources/sidecar"
        ]
    );
    assert_eq!(
        command.env,
        vec![(
            "UV_PROJECT_ENVIRONMENT".to_string(),
            PathBuf::from("/home/zażółć/.local/share/app")
                .join("venv")
                .to_string_lossy()
                .into_owned()
        )]
    );
}

#[test]
fn lays_out_the_linux_venv() {
    let venv = Path::new("/data/venv");
    assert_eq!(
        venv_python(venv, false),
        PathBuf::from("/data/venv").join("bin").join("python")
    );
    assert_eq!(
        venv_mcp(venv, false),
        PathBuf::from("/data/venv").join("bin").join("cockpit-mcp")
    );
}

#[test]
fn lays_out_the_windows_venv() {
    let venv = Path::new("data").join("venv");
    assert_eq!(
        venv_python(&venv, true),
        venv.join("Scripts").join("python.exe")
    );
    assert_eq!(
        venv_mcp(&venv, true),
        venv.join("Scripts").join("cockpit-mcp.exe")
    );
}

#[test]
fn builds_the_release_command_from_the_venv_python() {
    let data = Path::new("/home/zażółć/data");
    let linux = release_command(data, false);
    assert_eq!(
        linux.program,
        data.join("venv")
            .join("bin")
            .join("python")
            .to_string_lossy()
    );
    assert_eq!(linux.args, vec!["-m", "cockpit", "serve", "--port", "0"]);
    let windows = release_command(data, true);
    assert!(windows.program.ends_with("python.exe"));
    let keys: Vec<&str> = linux.env.iter().map(|(key, _)| key.as_str()).collect();
    assert_eq!(keys, vec!["HF_HOME"]);
    assert!(linux
        .env
        .iter()
        .all(|(_, value)| value.starts_with("/home/zażółć/data")));
}

#[test]
fn sets_docling_artifacts_only_when_prefetched() {
    let models = scratch("docling-models");
    assert_eq!(release_env(&models).len(), 1);
    fs::create_dir_all(models.join("docling")).expect("docling dir");
    let keys: Vec<String> = release_env(&models)
        .into_iter()
        .map(|(key, _)| key)
        .collect();
    assert_eq!(keys, vec!["HF_HOME", "DOCLING_ARTIFACTS_PATH"]);
}

#[test]
fn asks_for_setup_until_the_venv_exists() {
    let data = scratch("setup");
    let path = OsString::new();
    assert_eq!(
        setup_needed(&data, &path, false),
        Some(SidecarInfo::Setup {
            uv: false,
            install: install_command(false).to_string()
        })
    );
    let python = venv_python(&venv_dir(&data), false);
    fs::create_dir_all(python.parent().expect("parent")).expect("venv bin");
    fs::write(&python, "").expect("python file");
    assert!(is_installed(&data, false));
    assert_eq!(setup_needed(&data, &path, false), None);
    let _ = fs::remove_dir_all(data);
}

#[test]
fn reports_uv_present_when_only_the_venv_is_missing() {
    let root = scratch("setup-uv");
    fs::write(root.join("uv"), "").expect("uv file");
    let path = std::env::join_paths([root.clone()]).expect("path");
    let info = setup_needed(&root.join("data"), &path, false);
    assert!(matches!(info, Some(SidecarInfo::Setup { uv: true, .. })));
    let _ = fs::remove_dir_all(root);
}

#[cfg(unix)]
#[test]
fn streams_progress_and_reports_failure() {
    let ok = SyncCommand {
        program: PathBuf::from("sh"),
        args: vec!["-c".to_string(), "echo one >&2; echo two >&2".to_string()],
        env: vec![],
    };
    let mut lines = Vec::new();
    assert_eq!(run_sync(&ok, |line| lines.push(line.to_string())), Ok(()));
    assert_eq!(lines, vec!["one", "two"]);
    let bad = SyncCommand {
        program: PathBuf::from("sh"),
        args: vec!["-c".to_string(), "exit 3".to_string()],
        env: vec![],
    };
    assert!(run_sync(&bad, |_| {}).is_err());
}

#[test]
fn a_missing_or_different_stamp_is_stale() {
    let root = std::env::temp_dir().join(format!("cockpit-stamp-{}", std::process::id()));
    std::fs::create_dir_all(root.join("venv")).unwrap();
    assert!(is_stale(&root, "abc"));
    write_stamp(&root, "abc");
    assert!(!is_stale(&root, "abc"));
    assert!(is_stale(&root, "def"));
    std::fs::remove_dir_all(&root).unwrap();
}
