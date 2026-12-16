// SPDX-License-Identifier: GPL-3.0-only
use std::sync::Arc;
use std::time::SystemTime;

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
    Unavailable,
    Rejected { status_code: u16 },
    InvalidResponse,
}

pub trait UnitStatusSource: Send + Sync {
    fn inspect_agent_unit(&self) -> ServiceStatus;
}

pub trait AgentHealthSource: Send + Sync {
    fn probe_agent(&self) -> AgentHealth;
}

#[derive(Clone, Debug)]
pub struct LauncherSnapshot {
    pub service: ServiceStatus,
    pub health: AgentHealth,
    pub observed_at: SystemTime,
}

pub struct LauncherCore {
    unit_source: Arc<dyn UnitStatusSource>,
    health_source: Arc<dyn AgentHealthSource>,
}

impl LauncherCore {
    pub fn new(
        unit_source: Arc<dyn UnitStatusSource>,
        health_source: Arc<dyn AgentHealthSource>,
    ) -> Self {
        Self {
            unit_source,
            health_source,
        }
    }

    pub fn refresh(&self) -> LauncherSnapshot {
        // These are independent observations. An active unit is not proof that
        // the HTTP Agent is ready, and a failed probe does not imply the unit stopped.
        let service = self.unit_source.inspect_agent_unit();
        let health = self.health_source.probe_agent();

        LauncherSnapshot {
            service,
            health,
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

    #[test]
    fn snapshot_keeps_systemd_and_http_health_independent() {
        let core = LauncherCore::new(
            Arc::new(FixedUnit(ServiceStatus {
                state: ServiceState::Active,
                sub_state: "running".to_string(),
                main_pid: Some(1234),
                detail: None,
            })),
            Arc::new(FixedHealth(AgentHealth::Unavailable)),
        );

        let snapshot = core.refresh();
        assert_eq!(snapshot.service.state, ServiceState::Active);
        assert_eq!(snapshot.service.main_pid, Some(1234));
        assert_eq!(snapshot.health, AgentHealth::Unavailable);
    }
}
