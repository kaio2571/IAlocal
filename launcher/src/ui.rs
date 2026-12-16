// SPDX-License-Identifier: GPL-3.0-only
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::{Duration, UNIX_EPOCH};

use gtk4::prelude::*;
use gtk4::{
    Application, ApplicationWindow, Box as GtkBox, Button, Frame, Grid, Label, Orientation,
};

use crate::core::{AgentHealth, LauncherCore, LauncherSnapshot};

const WEB_INTERFACE_URL: &str = "https://kaio2571.github.io/IAlocal/";

pub fn build(application: &Application, core: Arc<LauncherCore>) {
    let window = ApplicationWindow::builder()
        .application(application)
        .title("IAlocal Launcher")
        .default_width(760)
        .default_height(520)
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
        "O Launcher apenas observa o serviço nesta versão. Fechar esta janela não para o Agent, \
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
    let service_value_for_results = service_value.clone();
    let service_detail_for_results = service_detail.clone();
    let health_value_for_results = health_value.clone();
    let health_detail_for_results = health_detail.clone();
    let last_updated_for_results = last_updated.clone();

    glib::timeout_add_local(Duration::from_millis(100), move || {
        while let Ok(snapshot) = snapshot_rx.try_recv() {
            apply_snapshot(
                &snapshot,
                &service_value_for_results,
                &service_detail_for_results,
                &health_value_for_results,
                &health_detail_for_results,
                &last_updated_for_results,
            );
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
    // Probes run off the GTK main thread. No runtime is spawned or controlled here.
    thread::spawn(move || {
        let snapshot = core.refresh();
        let _ = sender.send(snapshot);
    });
}

fn apply_snapshot(
    snapshot: &LauncherSnapshot,
    service_value: &Label,
    service_detail: &Label,
    health_value: &Label,
    health_detail: &Label,
    last_updated: &Label,
) {
    service_value.set_label(snapshot.service.state.label());
    let mut details = vec![format!("Subestado: {}", snapshot.service.sub_state)];
    if let Some(pid) = snapshot.service.main_pid {
        details.push(format!("PID principal: {pid}"));
    }
    if let Some(detail) = &snapshot.service.detail {
        details.push(detail.clone());
    }
    service_detail.set_label(&details.join(" · "));

    match &snapshot.health {
        AgentHealth::Ready { version } => {
            health_value.set_label("Pronto");
            health_detail.set_label(&format!("IAlocal Agent · versão {version}"));
        }
        AgentHealth::Unavailable => {
            health_value.set_label("Sem resposta");
            health_detail.set_label("O endpoint local não respondeu dentro do prazo.");
        }
        AgentHealth::Rejected { status_code: 403 } => {
            health_value.set_label("Agent precisa de atualização");
            health_detail.set_label(
                "O Agent não reconhece o canal nativo de saúde. Atualize o Agent pelo mecanismo oficial do IAlocal.",
            );
        }
        AgentHealth::Rejected { status_code } => {
            health_value.set_label("Resposta rejeitada");
            health_detail.set_label(&format!("O endpoint retornou HTTP {status_code}."));
        }
        AgentHealth::InvalidResponse => {
            health_value.set_label("Resposta inválida");
            health_detail.set_label(
                "A porta local respondeu, mas não apresentou o contrato de saúde do IAlocal.",
            );
        }
    }

    let timestamp = snapshot
        .observed_at
        .duration_since(UNIX_EPOCH)
        .map(|duration| duration.as_secs())
        .unwrap_or_default();
    last_updated.set_label(&format!("Coleta concluída · Unix UTC: {timestamp}"));
}
