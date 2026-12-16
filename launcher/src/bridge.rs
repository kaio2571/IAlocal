// SPDX-License-Identifier: GPL-3.0-only
use std::env;
use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::net::UnixStream;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use serde_json::{json, Value};

use crate::core::BridgeDashboardSource;

const PROTOCOL_VERSION: u64 = 1;
const MAX_RESPONSE_BYTES: usize = 512 * 1024;
const CONNECT_TIMEOUT: Duration = Duration::from_secs(2);
const IO_TIMEOUT: Duration = Duration::from_secs(25);
const ENVIRONMENT_IO_TIMEOUT: Duration = Duration::from_secs(90);
static REQUEST_SEQUENCE: AtomicU64 = AtomicU64::new(1);

pub struct UnixBridgeClient;

impl BridgeDashboardSource for UnixBridgeClient {
    fn fetch_dashboard(&self) -> Result<Value, String> {
        fetch_operation("dashboard.snapshot", IO_TIMEOUT)
    }

    fn fetch_environment(&self) -> Result<Value, String> {
        fetch_operation("environment.snapshot", ENVIRONMENT_IO_TIMEOUT)
    }
}

fn bridge_socket_path() -> Result<PathBuf, String> {
    let runtime_dir =
        env::var_os("XDG_RUNTIME_DIR").ok_or_else(|| "XDG_RUNTIME_DIR indisponível".to_string())?;
    let root = PathBuf::from(runtime_dir);
    if !root.is_absolute()
        || root
            .components()
            .any(|part| part == std::path::Component::ParentDir)
    {
        return Err("Diretório de runtime inválido".to_string());
    }

    let path = root.join("ialocal-agent").join("launcher.sock");
    if path.as_os_str().len() > 100 {
        return Err("Caminho do socket excede o limite do sistema".to_string());
    }
    Ok(path)
}

fn fetch_operation(operation: &str, read_timeout: Duration) -> Result<Value, String> {
    let path = bridge_socket_path()?;
    let mut stream = UnixStream::connect(&path).map_err(|_| {
        "Bridge local indisponível; verifique a inicialização do socket e os logs do Agent"
            .to_string()
    })?;
    stream
         .set_read_timeout(Some(read_timeout))
        .map_err(|_| "Não foi possível configurar o timeout da Bridge".to_string())?;
    stream
        .set_write_timeout(Some(CONNECT_TIMEOUT))
        .map_err(|_| "Não foi possível configurar o timeout de escrita".to_string())?;

    let sequence = REQUEST_SEQUENCE.fetch_add(1, Ordering::Relaxed);
    let request_id = format!("launcher-{}-{sequence}", std::process::id());
    let request = json!({
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "operation": operation,
        "params": {}
    });
    let mut encoded = serde_json::to_vec(&request)
        .map_err(|_| "Não foi possível serializar a requisição da Bridge".to_string())?;
    encoded.push(b'\n');
    stream
        .write_all(&encoded)
        .map_err(|_| "Falha ao enviar requisição para a Bridge".to_string())?;

    let reader = BufReader::new(stream);
    let mut limited = reader.take((MAX_RESPONSE_BYTES + 1) as u64);
    let mut response = Vec::with_capacity(4096);
    limited
        .read_until(b'\n', &mut response)
        .map_err(|_| "Falha ao ler resposta da Bridge".to_string())?;
    if response.len() > MAX_RESPONSE_BYTES || !response.ends_with(b"\n") {
        return Err("Resposta da Bridge excedeu o limite ou está truncada".to_string());
    }

    parse_bridge_response(&response, &request_id)
}

fn parse_bridge_response(response: &[u8], expected_request_id: &str) -> Result<Value, String> {
    if response.len() > MAX_RESPONSE_BYTES || !response.ends_with(b"\n") {
        return Err("Resposta da Bridge excedeu o limite ou está truncada".to_string());
    }
    let envelope: Value = serde_json::from_slice(response)
        .map_err(|_| "Bridge retornou JSON inválido".to_string())?;
    if envelope.get("protocol_version").and_then(Value::as_u64) != Some(PROTOCOL_VERSION) {
        return Err("Versão de protocolo da Bridge incompatível".to_string());
    }
    if envelope.get("request_id").and_then(Value::as_str) != Some(expected_request_id) {
        return Err("Identificador da resposta da Bridge não corresponde à requisição".to_string());
    }
    if envelope.get("ok").and_then(Value::as_bool) != Some(true) {
        let code = envelope
            .pointer("/error/code")
            .and_then(Value::as_str)
            .unwrap_or("bridge_request_failed");
        return Err(format!("Bridge recusou a consulta: {code}"));
    }

    let dashboard = envelope
        .get("data")
        .cloned()
        .ok_or_else(|| "Resposta da Bridge não contém dados".to_string())?;
    if !dashboard.is_object() {
        return Err("Formato do painel da Bridge inválido".to_string());
    }
    Ok(dashboard)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn socket_path_is_fixed_below_the_user_runtime_directory() {
        let root = std::env::temp_dir().join("ialocal-runtime-test");
        assert_eq!(
            root.join("ialocal-agent").join("launcher.sock"),
            bridge_socket_path_for(&root)
        );
    }

    #[test]
    fn parses_valid_dashboard_response_and_matches_request_id() {
        let envelope = json!({
            "protocol_version": 1,
            "request_id": "launcher-123-1",
            "ok": true,
            "data": {"schema_version": 1, "sections": {}}
        });
        let mut response = serde_json::to_vec(&envelope).unwrap();
        response.push(b'\n');

        let dashboard = parse_bridge_response(&response, "launcher-123-1").unwrap();
        assert_eq!(dashboard["schema_version"], 1);
    }

    #[test]
    fn rejects_wrong_protocol_and_mismatched_request_id() {
        let wrong_protocol = json!({
            "protocol_version": 2,
            "request_id": "request-1",
            "ok": true,
            "data": {}
        });
        let mut response = serde_json::to_vec(&wrong_protocol).unwrap();
        response.push(b'\n');
        assert!(parse_bridge_response(&response, "request-1").is_err());

        let valid_protocol = json!({
            "protocol_version": 1,
            "request_id": "other-request",
            "ok": true,
            "data": {}
        });
        let mut response = serde_json::to_vec(&valid_protocol).unwrap();
        response.push(b'\n');
        assert!(parse_bridge_response(&response, "request-1").is_err());
    }

    #[test]
    fn rejects_error_envelopes_and_unbounded_responses() {
        let failure = json!({
            "protocol_version": 1,
            "request_id": "request-1",
            "ok": false,
            "error": {"code": "operation_not_allowed"}
        });
        let mut response = serde_json::to_vec(&failure).unwrap();
        response.push(b'\n');
        assert!(parse_bridge_response(&response, "request-1").is_err());

        let too_large = vec![b'x'; MAX_RESPONSE_BYTES + 1];
        assert!(parse_bridge_response(&too_large, "request-1").is_err());
        assert_eq!(MAX_RESPONSE_BYTES, 512 * 1024);
    }

    fn bridge_socket_path_for(root: &std::path::Path) -> PathBuf {
        root.join("ialocal-agent").join("launcher.sock")
    }
}
