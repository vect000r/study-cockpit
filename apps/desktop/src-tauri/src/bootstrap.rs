use std::ffi::OsStr;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use crate::sidecar::{uv_program, LaunchCommand, SidecarInfo};

pub const LINUX_INSTALL: &str = "curl -LsSf https://astral.sh/uv/install.sh | sh";
pub const WINDOWS_INSTALL: &str = "winget install --id=astral-sh.uv -e";

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SyncCommand {
    pub program: PathBuf,
    pub args: Vec<String>,
    pub env: Vec<(String, String)>,
}

pub fn install_command(windows: bool) -> &'static str {
    if windows {
        WINDOWS_INSTALL
    } else {
        LINUX_INSTALL
    }
}

/// Variables an AppImage launcher sets for its own bundled runtime. Inherited by
/// child processes, PYTHONHOME breaks Python ("No module named encodings").
pub const APPIMAGE_LEAKED_ENV: &[&str] = &[
    "PYTHONHOME",
    "PYTHONPATH",
    "PYTHONDONTWRITEBYTECODE",
    "LD_LIBRARY_PATH",
    "PERLLIB",
    "QT_PLUGIN_PATH",
    "GTK_DATA_PREFIX",
    "GTK_EXE_PREFIX",
    "GTK_PATH",
    "GTK_IM_MODULE_FILE",
    "GTK_THEME",
    "GDK_PIXBUF_MODULE_FILE",
    "GIO_MODULE_DIR",
    "GI_TYPELIB_PATH",
    "GSETTINGS_SCHEMA_DIR",
];

/// Removes the AppImage runtime variables when running from an AppImage.
pub fn scrub_appimage_env(command: &mut Command) {
    if std::env::var_os("APPIMAGE").is_none() {
        return;
    }
    for key in APPIMAGE_LEAKED_ENV {
        command.env_remove(key);
    }
}

pub fn find_uv(path_var: &OsStr, windows: bool) -> Option<PathBuf> {
    std::env::split_paths(path_var)
        .map(|directory| directory.join(uv_program(windows)))
        .find(|candidate| candidate.is_file())
}

pub fn venv_dir(local_data: &Path) -> PathBuf {
    local_data.join("venv")
}

pub fn models_dir(local_data: &Path) -> PathBuf {
    local_data.join("models")
}

pub fn venv_python(venv: &Path, windows: bool) -> PathBuf {
    if windows {
        venv.join("Scripts").join("python.exe")
    } else {
        venv.join("bin").join("python")
    }
}

pub fn venv_mcp(venv: &Path, windows: bool) -> PathBuf {
    if windows {
        venv.join("Scripts").join("cockpit-mcp.exe")
    } else {
        venv.join("bin").join("cockpit-mcp")
    }
}

pub fn sync_command(uv: &Path, resource_dir: &Path, local_data: &Path) -> SyncCommand {
    SyncCommand {
        program: uv.to_path_buf(),
        args: [
            "sync",
            "--frozen",
            "--no-editable",
            "--project",
            &resource_dir.to_string_lossy(),
        ]
        .map(String::from)
        .to_vec(),
        env: vec![(
            "UV_PROJECT_ENVIRONMENT".to_string(),
            venv_dir(local_data).to_string_lossy().into_owned(),
        )],
    }
}

pub fn release_command(local_data: &Path, windows: bool) -> LaunchCommand {
    let venv = venv_dir(local_data);
    let models = models_dir(local_data);
    LaunchCommand {
        program: venv_python(&venv, windows).to_string_lossy().into_owned(),
        args: ["-m", "cockpit", "serve", "--port", "0"]
            .map(String::from)
            .to_vec(),
        env: release_env(&models),
    }
}

/// Docling rejects an artifacts path that lacks its models, so only point it at
/// a prefetched folder; otherwise it downloads into HF_HOME on first use.
pub fn release_env(models: &Path) -> Vec<(String, String)> {
    let mut env = vec![(
        "HF_HOME".to_string(),
        models.join("huggingface").to_string_lossy().into_owned(),
    )];
    let docling = models.join("docling");
    if docling.is_dir() {
        env.push((
            "DOCLING_ARTIFACTS_PATH".to_string(),
            docling.to_string_lossy().into_owned(),
        ));
    }
    env
}

pub fn is_installed(local_data: &Path, windows: bool) -> bool {
    venv_python(&venv_dir(local_data), windows).is_file()
}

pub fn setup_needed(local_data: &Path, path_var: &OsStr, windows: bool) -> Option<SidecarInfo> {
    if is_installed(local_data, windows) {
        return None;
    }
    Some(SidecarInfo::Setup {
        uv: find_uv(path_var, windows).is_some(),
        install: install_command(windows).to_string(),
    })
}

pub fn run_sync<F>(command: &SyncCommand, mut progress: F) -> Result<(), String>
where
    F: FnMut(&str),
{
    let mut process = Command::new(&command.program);
    scrub_appimage_env(&mut process);
    let mut child = process
        .args(&command.args)
        .envs(command.env.iter().map(|(key, value)| (key, value)))
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|error| error.kind().to_string())?;
    if let Some(stderr) = child.stderr.take() {
        for line in BufReader::new(stderr).lines().map_while(Result::ok) {
            progress(&line);
        }
    }
    let status = child.wait().map_err(|error| error.kind().to_string())?;
    if status.success() {
        Ok(())
    } else {
        Err(format!("uv sync exited with {status}"))
    }
}

pub const SIDECAR_BUILD: &str = env!("SIDECAR_BUILD");

fn stamp_path(local_data: &Path) -> PathBuf {
    venv_dir(local_data).join(".cockpit-build")
}

/// True when the installed environment was synced from a different sidecar build.
pub fn is_stale(local_data: &Path, build: &str) -> bool {
    std::fs::read_to_string(stamp_path(local_data)).map_or(true, |stamp| stamp.trim() != build)
}

pub fn write_stamp(local_data: &Path, build: &str) {
    let _ = std::fs::write(stamp_path(local_data), build);
}
