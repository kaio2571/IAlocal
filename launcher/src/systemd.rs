// SPDX-License-Identifier: GPL-3.0-only
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

use crate::core::{ServiceState, ServiceStatus, UnitStatusSource};

const AGENT_UNIT: &str = "ialocal-agent.service";
const COMMAND_TIMEOUT: Duration = Duration::from_millis(1500);
const MAX_OUTPUT_BYTES: usize = 8192;

pub struct SystemdClient;

impl UnitStatusSource for SystemdClient {
    fn inspect_agent_unit(&self) -> ServiceStatus {
        match query_agent_unit() {
            Ok(output) => parse_systemd_properties(&output),
            Err(message) => ServiceStatus::unknown(message),
        }
    }
}

fn query_agent_unit() -> Result<String, &'static str> {
    // The unit name and all arguments are fixed here. No UI-provided command,
    // unit name, PID or shell fragment reaches systemctl.
    let mut child = Command::new("systemctl")
        .args([
            "--user",
            "show",
            AGENT_UNIT,
            "--property=LoadState",
            "--property=ActiveState",
            "--property=SubState",
            "--property=MainPID",
            "--property=Result",
            "--no-pager",
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|_| "systemctl --user indisponível")?;

    let started = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) => {}
            Err(_) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err("Não foi possível consultar o systemd do usuário.");
            }
        }

        if started.elapsed() >= COMMAND_TIMEOUT {
            let _ = child.kill();
            let _ = child.wait();
            return Err("A consulta ao systemd excedeu o tempo limite.");
        }

        thread::sleep(Duration::from_millis(20));
    }

    let output = child
        .wait_with_output()
        .map_err(|_| "Não foi possível ler a resposta do systemd.")?;

    if output.stdout.len() > MAX_OUTPUT_BYTES {
        return Err("A resposta do systemd excedeu o limite permitido.");
    }

    let stdout = String::from_utf8(output.stdout)
        .map_err(|_| "O systemd retornou propriedades em formato inválido.")?;

    if stdout.trim().is_empty() {
        return Err("O systemd não retornou propriedades para o Agent.");
    }

    Ok(stdout)
}

fn parse_systemd_properties(output: &str) -> ServiceStatus {
    let mut load_state = String::new();
    let mut active_state = String::new();
    let mut sub_state = String::from("unknown");
    let mut main_pid = None;

    for line in output.lines() {
        let Some((key, value)) = line.split_once('=') else {
            continue;
        };
        match key.trim() {
            "LoadState" => load_state = value.trim().to_string(),
            "ActiveState" => active_state = value.trim().to_string(),
            "SubState" => sub_state = value.trim().to_string(),
            "MainPID" => main_pid = value.trim().parse::<u32>().ok().filter(|pid| *pid > 0),
            _ => {}
        }
    }

    let state = if load_state == "not-found" {
        ServiceState::NotInstalled
    } else {
        match active_state.as_str() {
            "active" => ServiceState::Active,
            "inactive" => ServiceState::Inactive,
            "activating" => ServiceState::Activating,
            "deactivating" => ServiceState::Deactivating,
            "failed" => ServiceState::Failed,
            _ => ServiceState::Unknown,
        }
    };

    let detail = if state == ServiceState::Unknown {
        Some(
            "O systemd não informou um estado reconhecível para ialocal-agent.service.".to_string(),
        )
    } else {
        None
    };

    ServiceStatus {
        state,
        sub_state,
        main_pid,
        detail,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_active_unit_and_pid() {
        let status = parse_systemd_properties(
            "LoadState=loaded\nActiveState=active\nSubState=running\nMainPID=4821\nResult=success\n",
        );
        assert_eq!(status.state, ServiceState::Active);
        assert_eq!(status.sub_state, "running");
        assert_eq!(status.main_pid, Some(4821));
        assert_eq!(status.detail, None);
    }

    #[test]
    fn distinguishes_missing_unit_from_inactive_unit() {
        let missing = parse_systemd_properties("LoadState=not-found\n");
        let inactive = parse_systemd_properties(
            "LoadState=loaded\nActiveState=inactive\nSubState=dead\nMainPID=0\n",
        );
        assert_eq!(missing.state, ServiceState::NotInstalled);
        assert_eq!(inactive.state, ServiceState::Inactive);
        assert_eq!(inactive.main_pid, None);
    }

    #[test]
    fn does_not_infer_active_from_partial_properties() {
        let status = parse_systemd_properties("LoadState=loaded\nSubState=running\n");
        assert_eq!(status.state, ServiceState::Unknown);
    }
}
