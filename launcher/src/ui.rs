// SPDX-License-Identifier: GPL-3.0-only
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::{Duration, UNIX_EPOCH};

use gtk4::prelude::*;
use gtk4::{
    Application, ApplicationWindow, Box as GtkBox, Button, Frame, Grid, Label, Orientation,
};
use serde_json::Value;

use crate::core::{AgentHealth, BridgeObservation, LauncherCore, LauncherSnapshot};

const WEB_INTERFACE_URL: &str = "https://kaio2571.github.io/IAlocal/";

pub fn build(application: &Application, core: Arc<LauncherCore>) {
    let window = ApplicationWindow::builder()
        .application(application)
        .title("IAlocal Launcher")
        .default_width(940)
        .default_height(720)
        .build();

    let root = GtkBox::new(Orientation::Vertical, 18);
    root.set_margin_top(28);
    root.set_margin_bottom(24);
    root.set_margin_start(28);
    root.set_margin_end(28);

    let title = Label::new(Some("IAlocal Launcher"));
    title.set_xalign(0.0);
    title.add_css_class("title-1");

    let subtitle = Label::new(Some("Acesso nativo ao seu ambiente local"));
    subtitle.set_xalign(0.0);
    subtitle.add_css_class("dim-label");

    let status_grid = Grid::new();
    status_grid.set_column_spacing(14);
    status_grid.set_row_spacing(14);
    status_grid.set_column_homogeneous(true);

    let service_value = Label::new(Some("Verificando serviço…"));
    let service_detail = Label::new(Some("ialocal-agent.service"));
    let health_value = Label::new(Some("Verificando Agent…"));
    let health_detail = Label::new(Some("127.0.0.1:47653/health"));
    for label in [
        &service_value,
        &service_detail,
        &health_value,
        &health_detail,
    ] {
        label.set_xalign(0.0);
        label.set_wrap(true);
    }

    let service_card = status_card("Serviço do usuário", &service_value, &service_detail);
    let health_card = status_card("Saúde do Agent", &health_value, &health_detail);
    status_grid.attach(&service_card, 0, 0, 1, 1);
    status_grid.attach(&health_card, 1, 0, 1, 1);

    let bridge_value = Label::new(Some("Conectando à Bridge local…"));
    let bridge_detail = Label::new(Some(
        "Hardware · recursos · executores · armazenamento · runtimes · logs",
    ));
    bridge_value.set_xalign(0.0);
    bridge_detail.set_xalign(0.0);
    bridge_value.set_wrap(true);
    bridge_detail.set_wrap(true);
    bridge_detail.set_selectable(true);
    let bridge_card = status_card("Painel do ambiente local", &bridge_value, &bridge_detail);
    status_grid.attach(&bridge_card, 0, 1, 2, 1);

    let last_updated = Label::new(Some("Aguardando primeira coleta."));
    last_updated.set_xalign(0.0);
    last_updated.add_css_class("dim-label");

    let refresh_button = Button::with_label("Atualizar status");
    let open_button = Button::with_label("Abrir IAlocal");
    open_button.add_css_class("suggested-action");

    let action_row = GtkBox::new(Orientation::Horizontal, 10);
    action_row.append(&refresh_button);
    action_row.append(&open_button);

    let policy_note = Label::new(Some(
        "O Launcher observa o ambiente por uma Bridge local somente leitura. Fechar esta janela não para o Agent, \
         não descarrega modelos e não interrompe inferências.",
    ));
    policy_note.set_xalign(0.0);
    policy_note.set_wrap(true);
    policy_note.add_css_class("dim-label");

    root.append(&title);
    root.append(&subtitle);
    root.append(&status_grid);
    root.append(&last_updated);
    root.append(&action_row);
    root.append(&policy_note);

    window.set_child(Some(&root));

    let (snapshot_tx, snapshot_rx) = mpsc::channel::<LauncherSnapshot>();
    let refresh_button_for_results = refresh_button.clone();
    let widgets_for_results = SnapshotWidgets {
        service_value: service_value.clone(),
        service_detail: service_detail.clone(),
        health_value: health_value.clone(),
        health_detail: health_detail.clone(),
        bridge_value: bridge_value.clone(),
        bridge_detail: bridge_detail.clone(),
        last_updated: last_updated.clone(),
    };

    glib::timeout_add_local(Duration::from_millis(100), move || {
        while let Ok(snapshot) = snapshot_rx.try_recv() {
            apply_snapshot(&snapshot, &widgets_for_results);
            refresh_button_for_results.set_sensitive(true);
        }
        glib::ControlFlow::Continue
    });

    let core_for_refresh = core.clone();
    let sender_for_refresh = snapshot_tx.clone();
    let button_for_refresh = refresh_button.clone();
    refresh_button.connect_clicked(move |_| {
        button_for_refresh.set_sensitive(false);
        spawn_refresh(core_for_refresh.clone(), sender_for_refresh.clone());
    });

    let health_value_for_open = health_value.clone();
    open_button.connect_clicked(move |_| {
        if let Err(error) = gtk4::gio::AppInfo::launch_default_for_uri(
            WEB_INTERFACE_URL,
            None::<&gtk4::gio::AppLaunchContext>,
        ) {
            health_value_for_open.set_label(&format!(
                "Não foi possível abrir o navegador padrão: {error}"
            ));
        }
    });

    window.present();

    refresh_button.set_sensitive(false);
    spawn_refresh(core, snapshot_tx);
}

fn status_card(title: &str, value: &Label, detail: &Label) -> Frame {
    let frame = Frame::new(Some(title));
    let content = GtkBox::new(Orientation::Vertical, 8);
    content.set_margin_top(14);
    content.set_margin_bottom(14);
    content.set_margin_start(14);
    content.set_margin_end(14);
    value.add_css_class("heading");
    content.append(value);
    content.append(detail);
    frame.set_child(Some(&content));
    frame
}

fn spawn_refresh(core: Arc<LauncherCore>, sender: mpsc::Sender<LauncherSnapshot>) {
    // Systemd, HTTP and Unix socket probes run off the GTK main thread.
    thread::spawn(move || {
        let snapshot = core.refresh();
        let _ = sender.send(snapshot);
    });
}

fn section_data<'a>(dashboard: &'a Value, section: &str) -> Option<&'a Value> {
    let envelope = dashboard.pointer(&format!("/sections/{section}"))?;
    if envelope.get("available").and_then(Value::as_bool) != Some(true) {
        return None;
    }
    envelope.get("data")
}

fn format_gib(bytes: Option<u64>) -> String {
    match bytes {
        Some(value) => format!("{:.1} GiB", value as f64 / 1024.0 / 1024.0 / 1024.0),
        None => "indisponível".to_string(),
    }
}

fn format_percent(value: Option<f64>) -> String {
    match value {
        Some(value) if value.is_finite() && (0.0..=100.0).contains(&value) => {
            format!("{value:.1}%")
        }
        _ => "indisponível".to_string(),
    }
}

fn format_bridge_dashboard(dashboard: &Value) -> String {
    let mut lines = Vec::new();

    if let Some(hardware) = section_data(dashboard, "hardware") {
        let cpu = hardware
            .pointer("/hardware/cpu/name")
            .and_then(Value::as_str)
            .unwrap_or("CPU não identificada");
        let threads = hardware
            .pointer("/hardware/cpu/logical_threads")
            .and_then(Value::as_u64);
        let memory_total = hardware
            .pointer("/hardware/memory/total_bytes")
            .and_then(Value::as_u64);
        let memory_available = hardware
            .pointer("/hardware/memory/available_bytes")
            .and_then(Value::as_u64);
        let gpus = hardware.pointer("/hardware/gpus").and_then(Value::as_array);
        let gpu_count = gpus.map(Vec::len).unwrap_or(0);
        let gpu_summary = gpus
            .map(|items| {
                items
                    .iter()
                    .take(2)
                    .filter_map(|gpu| {
                        let name = gpu.get("name")?.as_str()?;
                        let vram = gpu.get("vram_bytes").and_then(Value::as_u64);
                        Some(format!("{name} · VRAM {}", format_gib(vram)))
                    })
                    .collect::<Vec<_>>()
                    .join(" | ")
            })
            .unwrap_or_default();
        lines.push(format!(
            "Hardware: {cpu} · {} threads · RAM {} total / {} disponível · {gpu_count} GPU(s)",
            threads
                .map(|value| value.to_string())
                .unwrap_or_else(|| "?".to_string()),
            format_gib(memory_total),
            format_gib(memory_available),
        ));
        if !gpu_summary.is_empty() {
            lines.push(format!("GPU: {gpu_summary}"));
        }
    } else {
        lines.push("Hardware: leitura indisponível".to_string());
    }

    if let Some(resources) = section_data(dashboard, "resources") {
        let cpu = resources
            .pointer("/cpu/usage_percent")
            .and_then(Value::as_f64);
        let ram = resources
            .pointer("/memory/usage_percent")
            .and_then(Value::as_f64);
        let gpu = resources
            .pointer("/gpu/utilization_percent")
            .and_then(Value::as_f64);
        let temp = resources
            .pointer("/gpu/temperature_celsius")
            .and_then(Value::as_f64);
        let fan_rpm = resources.pointer("/fan/rpm").and_then(Value::as_u64);
        lines.push(format!(
            "Recursos: CPU {} · RAM {} · GPU {} · temperatura {} · ventoinha {}",
            format_percent(cpu),
            format_percent(ram),
            format_percent(gpu),
            temp.map(|value| format!("{value:.1} °C"))
                .unwrap_or_else(|| "indisponível".to_string()),
            fan_rpm
                .map(|value| format!("{value} RPM"))
                .unwrap_or_else(|| "indisponível".to_string()),
        ));
    } else {
        lines.push("Recursos: telemetria indisponível".to_string());
    }

    if let Some(executors) = section_data(dashboard, "executors") {
        let items = executors.get("executors").and_then(Value::as_array);
        let summary = items
            .map(|values| {
                values
                    .iter()
                    .take(6)
                    .filter_map(|item| {
                        let name = item.get("name")?.as_str()?;
                        let running = item
                            .get("running")
                            .and_then(Value::as_bool)
                            .unwrap_or(false);
                        let count = item
                            .get("models_count")
                            .and_then(Value::as_u64)
                            .unwrap_or(0);
                        Some(format!(
                            "{name} {} · {count} modelo(s)",
                            if running { "online" } else { "detectado" }
                        ))
                    })
                    .collect::<Vec<_>>()
                    .join(" | ")
            })
            .unwrap_or_default();
        lines.push(if summary.is_empty() {
            "Executores: nenhum detectado".to_string()
        } else {
            format!("Executores: {summary}")
        });
    } else {
        lines.push("Executores: leitura indisponível".to_string());
    }

    if let Some(storage) = section_data(dashboard, "storage") {
        let summary = storage
            .get("volumes")
            .and_then(Value::as_array)
            .map(|volumes| {
                volumes
                    .iter()
                    .take(3)
                    .filter_map(|volume| {
                        let mount = volume.get("mountpoint")?.as_str()?;
                        let available = volume.get("available_bytes").and_then(Value::as_u64);
                        Some(format!("{mount} · livre {}", format_gib(available)))
                    })
                    .collect::<Vec<_>>()
                    .join(" | ")
            })
            .unwrap_or_default();
        lines.push(if summary.is_empty() {
            "Armazenamento: nenhum volume montado identificado".to_string()
        } else {
            format!("Armazenamento: {summary}")
        });
    } else {
        lines.push("Armazenamento: leitura indisponível".to_string());
    }

    if let Some(runtimes) = section_data(dashboard, "runtimes") {
        let summary = runtimes
            .get("runtimes")
            .and_then(Value::as_array)
            .map(|items| {
                items
                    .iter()
                    .filter_map(|item| {
                        let id = item.get("id")?.as_str()?;
                        let state = item
                            .get("state")
                            .and_then(Value::as_str)
                            .unwrap_or("unknown");
                        Some(format!("{id}: {state}"))
                    })
                    .collect::<Vec<_>>()
                    .join(" | ")
            })
            .unwrap_or_default();
        if summary.is_empty() {
            lines.push("Runtimes: sem dados".to_string());
        } else {
            lines.push(format!("Runtimes: {summary}"));
        }
    } else {
        lines.push("Runtimes: leitura indisponível".to_string());
    }

    if let Some(logs) = section_data(dashboard, "logs") {
        let entries = logs.get("entries").and_then(Value::as_array);
        let summary = entries
            .map(|values| {
                values
                    .iter()
                    .rev()
                    .take(2)
                    .filter_map(|item| {
                        let message = item.get("message")?.as_str()?;
                        let compact = message.split_whitespace().collect::<Vec<_>>().join(" ");
                        Some(compact.chars().take(100).collect::<String>())
                    })
                    .collect::<Vec<_>>()
                    .join(" | ")
            })
            .unwrap_or_default();
        lines.push(if summary.is_empty() {
            "Logs: sem mensagens recentes".to_string()
        } else {
            format!("Logs: {summary}")
        });
    } else {
        lines.push("Logs: journald indisponível".to_string());
    }

    lines.join("\n")
}

struct SnapshotWidgets {
    service_value: Label,
    service_detail: Label,
    health_value: Label,
    health_detail: Label,
    bridge_value: Label,
    bridge_detail: Label,
    last_updated: Label,
}

fn apply_snapshot(snapshot: &LauncherSnapshot, widgets: &SnapshotWidgets) {
    widgets
        .service_value
        .set_label(snapshot.service.state.label());
    let mut details = vec![format!("Subestado: {}", snapshot.service.sub_state)];
    if let Some(pid) = snapshot.service.main_pid {
        details.push(format!("PID principal: {pid}"));
    }
    if let Some(detail) = &snapshot.service.detail {
        details.push(detail.clone());
    }
    widgets.service_detail.set_label(&details.join(" · "));

    match &snapshot.health {
        AgentHealth::Ready { version } => {
            widgets.health_value.set_label("Pronto");
            widgets
                .health_detail
                .set_label(&format!("IAlocal Agent · versão {version}"));
        }
        AgentHealth::Unavailable => {
            widgets.health_value.set_label("Sem resposta");
            widgets
                .health_detail
                .set_label("O endpoint local não respondeu dentro do prazo.");
        }
        AgentHealth::Rejected { status_code: 403 } => {
            widgets
                .health_value
                .set_label("Agent precisa de atualização");
            widgets.health_detail.set_label(
                "O Agent não reconhece o canal nativo de saúde. Atualize o Agent pelo mecanismo oficial do IAlocal.",
            );
        }
        AgentHealth::Rejected { status_code } => {
            widgets.health_value.set_label("Resposta rejeitada");
            widgets
                .health_detail
                .set_label(&format!("O endpoint retornou HTTP {status_code}."));
        }
        AgentHealth::InvalidResponse => {
            widgets.health_value.set_label("Resposta inválida");
            widgets.health_detail.set_label(
                "A porta local respondeu, mas não apresentou o contrato de saúde do IAlocal.",
            );
        }
    }

    match &snapshot.bridge {
        BridgeObservation::Ready(dashboard) => {
            widgets
                .bridge_value
                .set_label("Bridge conectada · leitura somente");
            widgets
                .bridge_detail
                .set_label(&format_bridge_dashboard(dashboard));
        }
        BridgeObservation::Unavailable(reason) => {
            widgets.bridge_value.set_label("Bridge local indisponível");
            widgets.bridge_detail.set_label(reason);
        }
    }

    let timestamp = snapshot
        .observed_at
        .duration_since(UNIX_EPOCH)
        .map(|duration| duration.as_secs())
        .unwrap_or_default();
    widgets
        .last_updated
        .set_label(&format!("Coleta concluída · Unix UTC: {timestamp}"));
}
