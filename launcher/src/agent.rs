// SPDX-License-Identifier: GPL-3.0-only
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::time::Duration;

use serde_json::Value;

use crate::core::{AgentHealth, AgentHealthSource};

const AGENT_ADDRESS: SocketAddr =
    SocketAddr::new(std::net::IpAddr::V4(std::net::Ipv4Addr::LOCALHOST), 47653);
const CONNECT_TIMEOUT: Duration = Duration::from_millis(500);
const IO_TIMEOUT: Duration = Duration::from_millis(700);
const MAX_RESPONSE_BYTES: usize = 8192;
const MAX_BODY_BYTES: usize = 4096;
const MINIMUM_BRIDGE_AGENT_VERSION: (u64, u64, u64) = (0, 31, 58);

fn supports_native_bridge(version: &str) -> bool {
    let core = version.split(['-', '+']).next().unwrap_or_default();
    let mut parts = core.split('.');
    let Some(major) = parts.next().and_then(parse_version_component) else {
        return false;
    };
    let Some(minor) = parts.next().and_then(parse_version_component) else {
        return false;
    };
    let Some(patch) = parts.next().and_then(parse_version_component) else {
        return false;
    };
    if parts.next().is_some() {
        return false;
    }

    let parsed = (major, minor, patch);
    parsed > MINIMUM_BRIDGE_AGENT_VERSION
        || (parsed == MINIMUM_BRIDGE_AGENT_VERSION && !version.contains('-'))
}

fn parse_version_component(value: &str) -> Option<u64> {
    if value.is_empty()
        || (value.len() > 1 && value.starts_with('0'))
        || !value.bytes().all(|byte| byte.is_ascii_digit())
    {
        return None;
    }
    value.parse().ok()
}

pub struct AgentHealthClient;

impl AgentHealthSource for AgentHealthClient {
    fn probe_agent(&self) -> AgentHealth {
        match probe_health() {
            Ok(health) => health,
            Err(()) => AgentHealth::Unavailable,
        }
    }
}

fn probe_health() -> Result<AgentHealth, ()> {
    let mut stream = TcpStream::connect_timeout(&AGENT_ADDRESS, CONNECT_TIMEOUT).map_err(|_| ())?;
    stream.set_read_timeout(Some(IO_TIMEOUT)).map_err(|_| ())?;
    stream.set_write_timeout(Some(IO_TIMEOUT)).map_err(|_| ())?;

    // This is a native health-only marker. It is not the browser's Origin and
    // is accepted by the Agent for /health only.
    stream
        .write_all(
            b"GET /health HTTP/1.1\r\n\
              Host: 127.0.0.1:47653\r\n\
              Accept: application/json\r\n\
              X-IAlocal-Client: native-v1\r\n\
              Connection: close\r\n\r\n",
        )
        .map_err(|_| ())?;

    let mut response = Vec::with_capacity(1024);
    stream
        .take((MAX_RESPONSE_BYTES + 1) as u64)
        .read_to_end(&mut response)
        .map_err(|_| ())?;

    if response.len() > MAX_RESPONSE_BYTES {
        return Ok(AgentHealth::InvalidResponse);
    }

    let (status_code, body) = parse_http_response(&response)?;
    if status_code != 200 {
        return Ok(AgentHealth::Rejected { status_code });
    }

    let payload: Value = serde_json::from_slice(body).map_err(|_| ())?;
    let valid_agent = payload.get("agent").and_then(Value::as_str) == Some("IAlocal Agent");
    let healthy = payload.get("status").and_then(Value::as_str) == Some("ok");
    let version = payload
        .get("version")
        .and_then(Value::as_str)
        .filter(|value| !value.trim().is_empty())
        .map(str::to_string);

    match (valid_agent, healthy, version) {
        (true, true, Some(version)) if supports_native_bridge(&version) => {
            Ok(AgentHealth::Ready { version })
        }
        (true, true, Some(version)) => Ok(AgentHealth::Incompatible { version }),
        _ => Ok(AgentHealth::InvalidResponse),
    }
}

fn parse_http_response(response: &[u8]) -> Result<(u16, &[u8]), ()> {
    let separator = response
        .windows(4)
        .position(|window| window == b"\r\n\r\n")
        .ok_or(())?;
    let header_bytes = &response[..separator];
    let body = &response[separator + 4..];

    let header_text = std::str::from_utf8(header_bytes).map_err(|_| ())?;
    let mut lines = header_text.lines();
    let status_line = lines.next().ok_or(())?;
    let status_code = status_line
        .split_whitespace()
        .nth(1)
        .and_then(|value| value.parse::<u16>().ok())
        .ok_or(())?;

    let content_length = lines
        .filter_map(|line| line.split_once(':'))
        .find(|(name, _)| name.trim().eq_ignore_ascii_case("content-length"))
        .and_then(|(_, value)| value.trim().parse::<usize>().ok())
        .ok_or(())?;

    if content_length > MAX_BODY_BYTES || body.len() < content_length {
        return Err(());
    }

    Ok((status_code, &body[..content_length]))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_a_well_formed_ialocal_health_document() {
        let body = br#"{"status":"ok","agent":"IAlocal Agent","version":"0.31.58"}"#;
        let response = [
            b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\nContent-Length: ".as_slice(),
            body.len().to_string().as_bytes(),
            b"\r\n\r\n",
            body,
        ]
        .concat();

        let (status, parsed_body) = parse_http_response(&response).expect("valid HTTP response");
        let payload: Value = serde_json::from_slice(parsed_body).expect("valid JSON");
        assert_eq!(status, 200);
        assert_eq!(payload["agent"], "IAlocal Agent");
        assert!(supports_native_bridge(
            payload["version"].as_str().expect("version")
        ));
    }

    #[test]
    fn enforces_the_minimum_bridge_agent_version() {
        assert!(!supports_native_bridge("0.31.57"));
        assert!(!supports_native_bridge("0.31.58-rc.1"));
        assert!(supports_native_bridge("0.31.58"));
        assert!(supports_native_bridge("0.31.59"));
        assert!(supports_native_bridge("0.32.0"));
        assert!(supports_native_bridge("1.0.0"));
        assert!(!supports_native_bridge("0.31"));
        assert!(!supports_native_bridge("v0.31.58"));
    }

    #[test]
    fn rejects_unbounded_or_truncated_http_bodies() {
        let too_large = format!(
            "HTTP/1.0 200 OK\r\nContent-Length: {}\r\n\r\n",
            MAX_BODY_BYTES + 1
        );
        assert!(parse_http_response(too_large.as_bytes()).is_err());

        let truncated = b"HTTP/1.0 200 OK\r\nContent-Length: 10\r\n\r\n{}";
        assert!(parse_http_response(truncated).is_err());
    }
}
