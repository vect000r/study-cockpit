use std::io::{BufRead, BufReader, Read};
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::sync::mpsc;
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use crate::bootstrap::{release_command, setup_needed};
use process_wrap::std::{ChildWrapper, CommandWrap, KillOnDrop};
use serde::{Deserialize, Serialize};

pub const READY_TIMEOUT: Duration = Duration::from_secs(60);
pub const STOP_GRACE: Duration = Duration::from_secs(3);
const POLL_INTERVAL: Duration = Duration::from_millis(50);

#[derive(Clone, Debug, PartialEq, Eq, Deserialize, Serialize)]
pub struct Ready {
    pub port: u16,
    pub token: String,
}

#[derive(Deserialize)]
struct ReadyLine {
    event: String,
    port: u16,
    token: String,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum SidecarError {
    Timeout,
    ClosedBeforeReady,
    Spawn(String),
}

impl std::fmt::Display for SidecarError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Timeout => write!(formatter, "the sidecar did not become ready in time"),
            Self::ClosedBeforeReady => write!(formatter, "the sidecar exited before it was ready"),
            Self::Spawn(reason) => write!(formatter, "the sidecar could not start: {reason}"),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LaunchCommand {
    pub program: String,
    pub args: Vec<String>,
    pub env: Vec<(String, String)>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
#[serde(tag = "state", rename_all = "lowercase")]
pub enum SidecarInfo {
    Starting,
    Ready { port: u16, token: String },
    Setup { uv: bool, install: String },
    Failed { message: String },
}

pub fn parse_ready(line: &str) -> Option<Ready> {
    let parsed: ReadyLine = serde_json::from_str(line.trim()).ok()?;
    (parsed.event == "ready").then_some(Ready {
        port: parsed.port,
        token: parsed.token,
    })
}

pub fn uv_program(windows: bool) -> &'static str {
    if windows {
        "uv.exe"
    } else {
        "uv"
    }
}

pub fn dev_command(sidecar_dir: &Path, windows: bool) -> LaunchCommand {
    LaunchCommand {
        program: uv_program(windows).to_string(),
        args: [
            "run",
            "--project",
            &sidecar_dir.to_string_lossy(),
            "cockpit",
            "serve",
            "--port",
            "0",
        ]
        .map(String::from)
        .to_vec(),
        env: Vec::new(),
    }
}

pub fn launch_command(local_data: &Path) -> LaunchCommand {
    if cfg!(debug_assertions) {
        let sidecar_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../../sidecar");
        dev_command(&sidecar_dir, cfg!(windows))
    } else {
        release_command(local_data, cfg!(windows))
    }
}

pub fn read_ready<R>(reader: R, timeout: Duration) -> Result<Ready, SidecarError>
where
    R: Read + Send + 'static,
{
    let (sender, receiver) = mpsc::channel();
    thread::spawn(move || {
        let mut announced = false;
        for line in BufReader::new(reader).lines() {
            let Ok(line) = line else { break };
            if announced {
                continue;
            }
            if let Some(ready) = parse_ready(&line) {
                announced = true;
                let _ = sender.send(Ok(ready));
            }
        }
        if !announced {
            let _ = sender.send(Err(SidecarError::ClosedBeforeReady));
        }
    });
    receiver
        .recv_timeout(timeout)
        .unwrap_or(Err(SidecarError::Timeout))
}

pub struct Running {
    child: Box<dyn ChildWrapper>,
    pub ready: Ready,
}

impl Running {
    pub fn stop(mut self, grace: Duration) {
        drop(self.child.stdin().take());
        let deadline = Instant::now() + grace;
        while Instant::now() < deadline {
            if matches!(self.child.try_wait(), Ok(Some(_))) {
                return;
            }
            thread::sleep(POLL_INTERVAL);
        }
        let _ = self.child.start_kill();
        let _ = self.child.wait();
    }
}

fn wrapped(command: &LaunchCommand) -> CommandWrap {
    let mut wrap = CommandWrap::with_new(&command.program, |process| {
        crate::bootstrap::scrub_appimage_env(process);
        process
            .args(&command.args)
            .envs(command.env.iter().map(|(key, value)| (key, value)))
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
    });
    #[cfg(unix)]
    wrap.wrap(process_wrap::std::ProcessGroup::leader());
    #[cfg(windows)]
    wrap.wrap(process_wrap::std::JobObject);
    wrap.wrap(KillOnDrop);
    wrap
}

pub fn start(command: &LaunchCommand, timeout: Duration) -> Result<Running, SidecarError> {
    let mut child = wrapped(command)
        .spawn()
        .map_err(|error| SidecarError::Spawn(error.kind().to_string()))?;
    let stdout = child
        .stdout()
        .take()
        .ok_or(SidecarError::ClosedBeforeReady)?;
    match read_ready(stdout, timeout) {
        Ok(ready) => Ok(Running { child, ready }),
        Err(error) => {
            let _ = child.start_kill();
            let _ = child.wait();
            Err(error)
        }
    }
}

pub struct SidecarState {
    local_data: PathBuf,
    resource_dir: Option<PathBuf>,
    running: Mutex<Option<Running>>,
    info: Mutex<SidecarInfo>,
}

impl SidecarState {
    pub fn new(local_data: PathBuf, resource_dir: Option<PathBuf>) -> Self {
        Self {
            local_data,
            resource_dir,
            running: Mutex::new(None),
            info: Mutex::new(SidecarInfo::Starting),
        }
    }

    pub fn info(&self) -> SidecarInfo {
        self.info.lock().expect("info lock").clone()
    }

    pub fn begin(&self) {
        *self.info.lock().expect("info lock") = SidecarInfo::Starting;
    }

    pub fn launch(&self, command: Result<LaunchCommand, SidecarError>, timeout: Duration) {
        let outcome = command.and_then(|command| start(&command, timeout));
        let info = match outcome {
            Ok(running) => {
                let info = SidecarInfo::Ready {
                    port: running.ready.port,
                    token: running.ready.token.clone(),
                };
                *self.running.lock().expect("running lock") = Some(running);
                info
            }
            Err(error) => SidecarInfo::Failed {
                message: error.to_string(),
            },
        };
        *self.info.lock().expect("info lock") = info;
    }

    pub fn shutdown(&self) {
        let running = self.running.lock().expect("running lock").take();
        if let Some(running) = running {
            running.stop(STOP_GRACE);
        }
    }

    pub fn restart(&self) {
        self.begin();
        self.shutdown();
        if !cfg!(debug_assertions) {
            let path_var = std::env::var_os("PATH").unwrap_or_default();
            if let Some(setup) = setup_needed(&self.local_data, &path_var, cfg!(windows)) {
                *self.info.lock().expect("info lock") = setup;
                return;
            }
            self.refresh_environment(&path_var);
        }
        self.launch(Ok(launch_command(&self.local_data)), READY_TIMEOUT);
    }

    /// Re-syncs the installed environment after an app update changed the
    /// bundled sidecar. A failed sync keeps the old environment running.
    fn refresh_environment(&self, path_var: &std::ffi::OsStr) {
        use crate::bootstrap::{
            find_uv, is_stale, run_sync, sync_command, write_stamp, SIDECAR_BUILD,
        };
        let (Some(resources), Some(uv)) = (&self.resource_dir, find_uv(path_var, cfg!(windows)))
        else {
            return;
        };
        if !is_stale(&self.local_data, SIDECAR_BUILD) {
            return;
        }
        let command = sync_command(&uv, &resources.join("sidecar"), &self.local_data);
        if run_sync(&command, |_| ()).is_ok() {
            write_stamp(&self.local_data, SIDECAR_BUILD);
        }
    }

    pub fn fail(&self, message: String) {
        *self.info.lock().expect("info lock") = SidecarInfo::Failed { message };
    }
}
