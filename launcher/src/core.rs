// SPDX-License-Identifier: GPL-3.0-only
use std::sync::Arc;
use std::time::SystemTime;

use serde_json::Value;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ServiceState {
    Active,
    Inactive,
    Activating,
    Deactivating,
    Failed,
    NotInstalled,
    Unknown,
}

impl ServiceState {
    pub fn label(&self) -> &'static str {
        match self {
            Self::Active => "Ativo",
            Self::Inactive => "Inativo",
            Self::Activating => "Iniciando",
            Self::Deactivating => "Parando",
            Self::Failed => "Falhou",
            Self::NotInstalled => "Não instalado",
            Self::Unknown => "Desconhecido",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ServiceStatus {
    pub state: ServiceState,
    pub sub_state: String,
    pub main_pid: Option<u32>,
    pub detail: Option<String>,
}

impl ServiceStatus {
    pub fn unknown(detail: impl Into<String>) -> Self {
        Self {
            state: ServiceState::Unknown,
            sub_state: "unknown".to_string(),
            main_pid: None,
            detail: Some(detail.into()),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum AgentHealth {
    Ready { version: String },
    Incompatible { version: String },
    Unavailable,
    Rejected { status_code: u16 },
    InvalidResponse,
}

#[derive(Clone, Debug, PartialEq)]
pub enum BridgeObservation {
    Ready(Value),
    Unavailable(String),
}

pub trait UnitStatusSource: Send + Sync {
    fn inspect_agent_unit(&self) -> ServiceStatus;
}

pub trait AgentHealthSource: Send + Sync {
    fn probe_agent(&self) -> AgentHealth;
}

pub trait BridgeDashboardSource: Send + Sync {
    fn fetch_dashboard(&self) -> Result<Value, String>;

    fn fetch_environment(&self) -> Result<Value, String> {
        Err("environment_diagnostic_not_supported".to_string())
    }
}

#[derive(Clone, Debug)]
pub struct LauncherSnapshot {
    pub service: ServiceStatus,
    pub health: AgentHealth,
    pub bridge: BridgeObservation,
    pub observed_at: SystemTime,
}

pub struct LauncherCore {
    unit_source: Arc<dyn UnitStatusSource>,
    health_source: Arc<dyn AgentHealthSource>,
    bridge_source: Arc<dyn BridgeDashboardSource>,
}

impl LauncherCore {
    pub fn new(
        unit_source: Arc<dyn UnitStatusSource>,
        health_source: Arc<dyn AgentHealthSource>,
        bridge_source: Arc<dyn BridgeDashboardSource>,
    ) -> Self {
        Self {
            unit_source,
            health_source,
            bridge_source,
        }
    }

    pub fn diagnose_environment(&self) -> Result<Value, String> {
        self.bridge_source.fetch_environment()
    }

    pub fn refresh(&self) -> LauncherSnapshot {
        // A systemd unit may be active while its HTTP API or private bridge is
        // unavailable. Each boundary is observed independently.
        let service = self.unit_source.inspect_agent_unit();
        let health = self.health_source.probe_agent();
        let bridge = match self.bridge_source.fetch_dashboard() {
            Ok(snapshot) => BridgeObservation::Ready(snapshot),
            Err(reason) => BridgeObservation::Unavailable(reason),
        };

        LauncherSnapshot {
            service,
            health,
            bridge,
            observed_at: SystemTime::now(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct FixedUnit(ServiceStatus);
    impl UnitStatusSource for FixedUnit {
        fn inspect_agent_unit(&self) -> ServiceStatus {
            self.0.clone()
        }
    }

    struct FixedHealth(AgentHealth);
    impl AgentHealthSource for FixedHealth {
        fn probe_agent(&self) -> AgentHealth {
            self.0.clone()
        }
    }

    struct FixedBridge {
        dashboard: Result<Value, String>,
        environment: Result<Value, String>,
    }
    impl BridgeDashboardSource for FixedBridge {
        fn fetch_dashboard(&self) -> Result<Value, String> {
            self.dashboard.clone()
        }

        fn fetch_environment(&self) -> Result<Value, String> {
            self.environment.clone()
        }
    }

    fn service() -> ServiceStatus {
        ServiceStatus {
            state: ServiceState::Active,
            sub_state: "running".to_string(),
            main_pid: Some(1234),
            detail: None,
        }
    }

    #[test]
    fn environment_diagnostics_use_a_separate_read_only_bridge_operation() {
        let report = serde_json::json!({"status": "incomplete", "scope": "local-read-only"});
        let core = LauncherCore::new(
            Arc::new(FixedUnit(service())),
            Arc::new(FixedHealth(AgentHealth::Ready {
                version: "0.31.58".to_string(),
            })),
            Arc::new(FixedBridge {
                dashboard: Ok(serde_json::json!({"schema_version": 1})),
                environment: Ok(report.clone()),
            }),
        );

        assert_eq!(core.diagnose_environment().unwrap(), report);
    }

    #[test]
    fn snapshot_keeps_systemd_http_and_bridge_observations_independent() {
        let core = LauncherCore::new(
            Arc::new(FixedUnit(service())),
            Arc::new(FixedHealth(AgentHealth::Unavailable)),
            Arc::new(FixedBridge {
                dashboard: Err("bridge unavailable".to_string()),
                environment: Err("environment unavailable".to_string()),
            }),
        );

        let snapshot = core.refresh();
        assert_eq!(snapshot.service.state, ServiceState::Active);
        assert_eq!(snapshot.service.main_pid, Some(1234));
        assert_eq!(snapshot.health, AgentHealth::Unavailable);
        assert_eq!(
            snapshot.bridge,
            BridgeObservation::Unavailable("bridge unavailable".to_string())
        );
    }

    #[test]
    fn bridge_dashboard_is_preserved_without_mutating_the_http_health_state() {
        let dashboard = serde_json::json!({
            "schema_version": 1,
            "sections": {"hardware": {"available": true}}
        });
        let core = LauncherCore::new(
            Arc::new(FixedUnit(service())),
            Arc::new(FixedHealth(AgentHealth::Ready {
                version: "0.31.58".to_string(),
            })),
            Arc::new(FixedBridge {
                dashboard: Ok(dashboard.clone()),
                environment: Ok(serde_json::json!({"status": "ready"})),
            }),
        );

        let snapshot = core.refresh();
        assert_eq!(snapshot.bridge, BridgeObservation::Ready(dashboard));
        assert_eq!(
            snapshot.health,
            AgentHealth::Ready {
                version: "0.31.58".to_string()
            }
        );
    }
}
