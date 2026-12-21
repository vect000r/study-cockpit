use std::io::Cursor;
use std::path::Path;
use std::time::Duration;

use crate::sidecar::{dev_command, parse_ready, read_ready, uv_program, Ready, SidecarError};
#[cfg(unix)]
use crate::sidecar::{start, LaunchCommand};

const READY: &str = r#"{"event":"ready","port":4321,"token":"abc"}"#;

fn expected() -> Ready {
    Ready {
        port: 4321,
        token: "abc".to_string(),
    }
}

#[test]
fn parses_a_valid_ready_line() {
    assert_eq!(parse_ready(READY), Some(expected()));
}

#[test]
fn parses_a_ready_line_with_crlf() {
    assert_eq!(parse_ready(&format!("{READY}\r\n")), Some(expected()));
}

#[test]
fn rejects_malformed_and_other_lines() {
    assert_eq!(parse_ready("not json"), None);
    assert_eq!(parse_ready(r#"{"event":"ready","port":"x"}"#), None);
    assert_eq!(
        parse_ready(r#"{"event":"started","port":1,"token":"t"}"#),
        None
    );
}

#[test]
fn skips_extra_lines_before_ready() {
    let input = format!("warming up\r\n{{\"event\":\"log\"}}\r\n{READY}\r\n");
    let ready = read_ready(Cursor::new(input), Duration::from_secs(5));
    assert_eq!(ready, Ok(expected()));
}

#[test]
fn reports_closed_output_without_ready() {
    let ready = read_ready(Cursor::new("only noise\n"), Duration::from_secs(5));
    assert_eq!(ready, Err(SidecarError::ClosedBeforeReady));
}

struct Silent;

impl std::io::Read for Silent {
    fn read(&mut self, _buffer: &mut [u8]) -> std::io::Result<usize> {
        std::thread::sleep(Duration::from_secs(2));
        Ok(0)
    }
}

#[test]
fn times_out_when_nothing_arrives() {
    let ready = read_ready(Silent, Duration::from_millis(100));
    assert_eq!(ready, Err(SidecarError::Timeout));
}

#[test]
fn builds_the_dev_command_on_both_systems() {
    let directory = Path::new("/work/sidecar");
    let args: Vec<String> = [
        "run",
        "--project",
        "/work/sidecar",
        "cockpit",
        "serve",
        "--port",
        "0",
    ]
    .map(String::from)
    .to_vec();
    let linux = dev_command(directory, false);
    let windows = dev_command(directory, true);
    assert_eq!(linux.program, "uv");
    assert_eq!(windows.program, "uv.exe");
    assert_eq!(linux.args, args);
    assert_eq!(windows.args, args);
    assert_eq!(uv_program(true), "uv.exe");
}

#[cfg(unix)]
#[test]
fn starts_a_child_and_reads_its_ready_line() {
    let command = LaunchCommand {
        program: "sh".to_string(),
        args: vec!["-c".to_string(), format!("echo noise; echo '{READY}'; cat")],
        env: vec![],
    };
    let running = start(&command, Duration::from_secs(5)).expect("child starts");
    assert_eq!(running.ready, expected());
    running.stop(Duration::from_secs(5));
}

#[cfg(unix)]
#[test]
fn kills_a_child_that_ignores_closed_stdin() {
    let command = LaunchCommand {
        program: "sh".to_string(),
        args: vec!["-c".to_string(), format!("echo '{READY}'; sleep 30")],
        env: vec![],
    };
    let running = start(&command, Duration::from_secs(5)).expect("child starts");
    let started = std::time::Instant::now();
    running.stop(Duration::from_millis(200));
    assert!(started.elapsed() < Duration::from_secs(10));
}

#[cfg(unix)]
#[test]
fn fails_when_the_program_is_missing() {
    let command = LaunchCommand {
        program: "definitely-not-a-program".to_string(),
        args: vec![],
        env: vec![],
    };
    assert!(matches!(
        start(&command, Duration::from_secs(1)),
        Err(SidecarError::Spawn(_))
    ));
}
