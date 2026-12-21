// SPDX-License-Identifier: GPL-3.0-only
use std::cell::{Cell, RefCell};
use std::rc::Rc;
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::{Duration, Instant, UNIX_EPOCH};

use gtk4::prelude::*;
use gtk4::{
    Application, ApplicationWindow, Box as GtkBox, Button, Frame, Grid, Image, Label, Orientation,
};
use serde_json::Value;

use crate::core::{AgentHealth, BridgeObservation, LauncherCore, LauncherSnapshot, ServiceState};
use crate::updater::{self, ReleaseInfo, UpdateCheck};

const WEB_INTERFACE_URL: &str = "https://kaio2571.github.io/IAlocal/";
const INSTALL_GUIDE_URL: &str =
    "https://github.com/kaio2571/IAlocal/blob/main/docs/native-launcher.md#primeiro-acesso";
// Content width plus 20px of GTK chrome (10px left + 9px right + 1px divider)
// produces the WebUI's exact 76px compact rail and 250px expanded sidebar.
const SIDEBAR_COLLAPSED_WIDTH: i32 = 56;
const SIDEBAR_EXPANDED_WIDTH: i32 = 230;
const SIDEBAR_LAYOUT_CHROME: i32 = 20;
const SIDEBAR_ANIMATION_MS: u64 = 220;

#[derive(Debug)]
enum UpdateUiEvent {
    Checked(Result<UpdateCheck, String>),
    Installed {
        result: Result<(), String>,
        release: ReleaseInfo,
    },
}

pub fn build(application: &Application, core: Arc<LauncherCore>) {
    install_launcher_css();

    let window = ApplicationWindow::builder()
        .application(application)
        .title("IAlocal Launcher")
        .default_width(1280)
        .default_height(840)
        .build();

    let splash_screen = crate::splash::SplashScreen::new();
    let stack = gtk4::Stack::new();
    stack.set_transition_type(gtk4::StackTransitionType::Crossfade);
    stack.set_transition_duration(720);
    stack.add_named(&splash_screen.widget, Some("splash"));

    let root = GtkBox::new(Orientation::Horizontal, 0);
    root.add_css_class("launcher-shell");
    root.set_hexpand(true);
    root.set_vexpand(true);

    // Match the IAlocal WebUI: compact rail by default, expanded on hover/focus.
    let sidebar = GtkBox::new(Orientation::Vertical, 12);
    sidebar.add_css_class("launcher-sidebar");
    sidebar.add_css_class("collapsed");
    sidebar.set_size_request(SIDEBAR_COLLAPSED_WIDTH, -1);
    sidebar.set_hexpand(false);
    sidebar.set_halign(gtk4::Align::Start);

    let brand = GtkBox::new(Orientation::Horizontal, 10);
    brand.add_css_class("launcher-brand");
    brand.set_margin_bottom(14);
    let brand_mark = crate::visual::brand_mark(
        crate::visual::BRAND_MARK_WIDTH,
        crate::visual::BRAND_MARK_HEIGHT,
    );
    brand_mark.add_css_class("launcher-brand-mark");
    let brand_copy = GtkBox::new(Orientation::Vertical, 2);
    brand_copy.add_css_class("launcher-brand-copy");
    let brand_name = Label::new(Some("IAlocal"));
    brand_name.add_css_class("launcher-brand-name");
    brand_name.set_xalign(0.0);
    let brand_caption = Label::new(Some("Local AI inventory"));
    brand_caption.add_css_class("launcher-brand-caption");
    brand_caption.set_xalign(0.0);
    brand_copy.append(&brand_name);
    brand_copy.append(&brand_caption);
    brand.append(&brand_mark);
    brand.append(&brand_copy);
    sidebar.append(&brand);

    let sidebar_nav_rows = Rc::new(RefCell::new(Vec::<(GtkBox, Label)>::new()));
    let sidebar_group_titles = Rc::new(RefCell::new(Vec::<Label>::new()));

    let navigation_status = Label::new(Some("Navegação para as páginas oficiais do IAlocal."));
    navigation_status.set_xalign(0.0);
    navigation_status.set_wrap(true);
    navigation_status.add_css_class("launcher-muted");
    navigation_status.set_margin_top(5);

    append_nav_group(
        &sidebar,
        "PRINCIPAL",
        &[
            ("house", "Início", WEB_INTERFACE_URL),
            (
                "layout-dashboard",
                "Visão geral",
                "https://kaio2571.github.io/IAlocal/pages/overview.html",
            ),
        ],
        Some("Início"),
        &navigation_status,
        &sidebar_nav_rows,
        &sidebar_group_titles,
    );
    append_nav_group(
        &sidebar,
        "GERENCIAMENTO",
        &[
            (
                "brain",
                "Modelos",
                "https://kaio2571.github.io/IAlocal/pages/models.html",
            ),
            (
                "shopping-bag",
                "Loja de modelos",
                "https://kaio2571.github.io/IAlocal/pages/store.html",
            ),
            (
                "users",
                "Agentes",
                "https://kaio2571.github.io/IAlocal/pages/agents.html",
            ),
            (
                "file-code",
                "CodeHub",
                "https://kaio2571.github.io/IAlocal/pages/codehub.html",
            ),
            (
                "message-circle",
                "Chat",
                "https://kaio2571.github.io/IAlocal/pages/chat.html",
            ),
            (
                "cpu",
                "Executores",
                "https://kaio2571.github.io/IAlocal/pages/executors.html",
            ),
        ],
        None,
        &navigation_status,
        &sidebar_nav_rows,
        &sidebar_group_titles,
    );
    append_nav_group(
        &sidebar,
        "RECURSOS",
        &[
            (
                "monitor",
                "Hardware",
                "https://kaio2571.github.io/IAlocal/pages/hardware.html",
            ),
            (
                "hard-drive",
                "Armazenamento",
                "https://kaio2571.github.io/IAlocal/pages/storage.html",
            ),
            (
                "library",
                "Biblioteca",
                "https://kaio2571.github.io/IAlocal/pages/library.html",
            ),
            (
                "code",
                "Software",
                "https://kaio2571.github.io/IAlocal/pages/software.html",
            ),
            (
                "settings",
                "Configuração",
                "https://kaio2571.github.io/IAlocal/pages/setup.html",
            ),
        ],
        None,
        &navigation_status,
        &sidebar_nav_rows,
        &sidebar_group_titles,
    );

    let sidebar_spacer = GtkBox::new(Orientation::Vertical, 0);
    sidebar_spacer.set_vexpand(true);
    sidebar.append(&sidebar_spacer);

    let sidebar_connection = GtkBox::new(Orientation::Vertical, 6);
    sidebar_connection.add_css_class("launcher-sidebar-connection");
    let sidebar_connection_icon = Label::new(Some("●"));
    sidebar_connection_icon.add_css_class("launcher-sidebar-connection-icon");
    sidebar_connection_icon.set_halign(gtk4::Align::Center);
    let sidebar_connection_copy = GtkBox::new(Orientation::Vertical, 5);
    sidebar_connection_copy.add_css_class("launcher-sidebar-connection-copy");
    let sidebar_connection_title = Label::new(Some("CONEXÃO LOCAL"));
    sidebar_connection_title.add_css_class("launcher-eyebrow");
    sidebar_connection_title.set_xalign(0.0);
    let sidebar_connection_name = Label::new(Some("IAlocal Agent"));
    sidebar_connection_name.add_css_class("launcher-sidebar-agent");
    sidebar_connection_name.set_xalign(0.0);
    let sidebar_connection_detail = Label::new(Some("Estado observado no painel principal"));
    sidebar_connection_detail.add_css_class("launcher-muted");
    sidebar_connection_detail.set_xalign(0.0);
    sidebar_connection_detail.set_wrap(true);
    sidebar_connection_copy.append(&sidebar_connection_title);
    sidebar_connection_copy.append(&sidebar_connection_name);
    sidebar_connection_copy.append(&sidebar_connection_detail);
    sidebar_connection.append(&sidebar_connection_icon);
    sidebar_connection.append(&sidebar_connection_copy);
    sidebar.append(&sidebar_connection);

    let sidebar_footer = GtkBox::new(Orientation::Vertical, 5);
    sidebar_footer.add_css_class("launcher-sidebar-footer");
    let (about_button, about_row, about_label) = icon_text_button_parts("info", "Sobre e licença");
    about_button.add_css_class("launcher-nav-button");
    sidebar_nav_rows.borrow_mut().push((about_row, about_label));
    let (guide_button, guide_row, guide_label) =
        icon_text_button_parts("book-open", "Guia de instalação");
    guide_button.add_css_class("launcher-nav-button");
    sidebar_nav_rows.borrow_mut().push((guide_row, guide_label));
    sidebar_footer.append(&about_button);
    sidebar_footer.append(&guide_button);
    sidebar.append(&sidebar_footer);

    let sidebar_layout = Rc::new(SidebarCompactWidgets {
        brand: brand.clone(),
        brand_copy: brand_copy.clone(),
        connection_icon: sidebar_connection_icon.clone(),
        connection_copy: sidebar_connection_copy.clone(),
        nav_rows: sidebar_nav_rows.clone(),
        group_titles: sidebar_group_titles.clone(),
    });
    sidebar_layout.apply(false);

    let workspace = GtkBox::new(Orientation::Vertical, 0);
    workspace.add_css_class("launcher-workspace");
    workspace.set_hexpand(true);
    workspace.set_vexpand(true);

    let topbar = GtkBox::new(Orientation::Horizontal, 12);
    topbar.add_css_class("launcher-topbar");
    topbar.set_margin_start(26);
    topbar.set_margin_end(26);
    let sidebar_toggle = Button::new();
    sidebar_toggle.add_css_class("launcher-sidebar-toggle");
    sidebar_toggle.set_size_request(34, 34);
    sidebar_toggle.set_hexpand(false);
    sidebar_toggle.set_halign(gtk4::Align::Start);
    sidebar_toggle.set_valign(gtk4::Align::Center);
    sidebar_toggle.set_child(Some(&lucide_icon("panel-left-open", 18)));
    sidebar_toggle.set_tooltip_text(Some("Fixar barra lateral aberta"));
    let breadcrumb = Label::new(Some("IAlocal   /   Início"));
    breadcrumb.add_css_class("launcher-breadcrumb");
    breadcrumb.set_xalign(0.0);
    breadcrumb.set_hexpand(true);
    let privacy_label = Label::new(Some("●  DADOS NO DISPOSITIVO"));
    privacy_label.add_css_class("launcher-privacy");
    let topbar_open_button = Button::with_label("Abrir IAlocal");
    topbar_open_button.add_css_class("launcher-secondary-button");
    topbar.append(&sidebar_toggle);
    topbar.append(&breadcrumb);
    topbar.append(&privacy_label);
    topbar.append(&topbar_open_button);
    workspace.append(&topbar);

    let scroll = gtk4::ScrolledWindow::new();
    scroll.set_policy(gtk4::PolicyType::Never, gtk4::PolicyType::Automatic);
    scroll.set_hexpand(true);
    scroll.set_vexpand(true);

    let content = GtkBox::new(Orientation::Vertical, 22);
    content.add_css_class("launcher-content");
    content.set_margin_top(24);
    content.set_margin_bottom(28);
    content.set_margin_start(26);
    content.set_margin_end(26);

    // Featured hero: visual hierarchy inspired by Steam, with the IAlocal wording.
    let hero = GtkBox::new(Orientation::Vertical, 13);
    hero.add_css_class("launcher-hero");
    let hero_eyebrow = Label::new(Some(
        "PLATAFORMA DE INTELIGÊNCIA LOCAL  /  SOB SEU CONTROLE",
    ));
    hero_eyebrow.add_css_class("launcher-hero-eyebrow");
    hero_eyebrow.set_xalign(0.0);
    let hero_title = Label::new(Some("Sob seu controle."));
    hero_title.add_css_class("launcher-hero-title");
    hero_title.set_xalign(0.0);
    hero_title.set_wrap(true);
    hero_title.set_max_width_chars(42);
    let hero_description = Label::new(Some(
        "Explore modelos, organize seu ambiente e execute inteligência localmente — com seus recursos e dados sob seu controle.",
    ));
    hero_description.add_css_class("launcher-hero-description");
    hero_description.set_xalign(0.0);
    hero_description.set_wrap(true);
    hero_description.set_max_width_chars(88);

    let open_button = Button::with_label("Abrir IAlocal");
    open_button.add_css_class("launcher-secondary-button");
    open_button.set_sensitive(false);
    let explore_button = Button::with_label("Explorar modelos  →");
    explore_button.add_css_class("launcher-primary-button");
    let hero_actions = GtkBox::new(Orientation::Horizontal, 10);
    hero_actions.set_margin_top(4);
    hero_actions.append(&open_button);
    hero_actions.append(&explore_button);
    hero.append(&hero_eyebrow);
    hero.append(&hero_title);
    hero.append(&hero_description);
    hero.append(&hero_actions);

    let featured_heading = section_heading(
        "Explore o IAlocal",
        "Acesse diretamente as áreas centrais da plataforma.",
    );
    let featured_grid = Grid::new();
    featured_grid.set_column_spacing(12);
    featured_grid.set_row_spacing(12);
    featured_grid.set_column_homogeneous(true);

    let shortcut_cards = [
        feature_card(
            "shopping-bag",
            "Loja de modelos",
            "Descubra modelos e encontre opções para seu hardware.",
            "Explorar loja  →",
            "https://kaio2571.github.io/IAlocal/pages/store.html",
            &navigation_status,
        ),
        feature_card(
            "brain",
            "Modelos",
            "Consulte e gerencie o inventário de modelos locais.",
            "Abrir modelos  →",
            "https://kaio2571.github.io/IAlocal/pages/models.html",
            &navigation_status,
        ),
        feature_card(
            "message-circle",
            "Chat",
            "Converse com os modelos disponíveis no seu ambiente.",
            "Abrir chat  →",
            "https://kaio2571.github.io/IAlocal/pages/chat.html",
            &navigation_status,
        ),
        feature_card(
            "users",
            "Agentes",
            "Acesse os agentes e os fluxos especializados.",
            "Ver agentes  →",
            "https://kaio2571.github.io/IAlocal/pages/agents.html",
            &navigation_status,
        ),
        feature_card(
            "cpu",
            "Executores",
            "Consulte os runtimes e os backends de execução.",
            "Ver executores  →",
            "https://kaio2571.github.io/IAlocal/pages/executors.html",
            &navigation_status,
        ),
        feature_card(
            "monitor",
            "Hardware",
            "Acompanhe CPU, memória, GPUs e recursos do sistema.",
            "Ver hardware  →",
            "https://kaio2571.github.io/IAlocal/pages/hardware.html",
            &navigation_status,
        ),
    ];
    for (index, card) in shortcut_cards.iter().enumerate() {
        let column = (index % 3) as i32;
        let row = (index / 3) as i32;
        featured_grid.attach(card, column, row, 1, 1);
    }

    let environment_heading = section_heading(
        "Estado do ambiente",
        "Informações lidas da sessão local e da Bridge nativa.",
    );

    let onboarding_value = Label::new(Some("Aguardando verificação do Agent…"));
    onboarding_value.set_xalign(0.0);
    onboarding_value.add_css_class("launcher-status-value");
    let onboarding_detail = Label::new(Some(
        "Instale o Agent pelo guia oficial, atualize o status e abra a interface quando o ambiente estiver pronto.",
    ));
    onboarding_detail.set_xalign(0.0);
    onboarding_detail.set_wrap(true);
    onboarding_detail.add_css_class("launcher-status-detail");
    let onboarding_card = status_card("Primeiros passos", &onboarding_value, &onboarding_detail);

    let status_grid = Grid::new();
    status_grid.set_column_spacing(12);
    status_grid.set_row_spacing(12);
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
    bridge_value.set_xalign(0.0);
    bridge_value.set_wrap(true);
    let bridge_detail = Label::new(Some(
        "Hardware · recursos · executores · armazenamento · runtimes · logs",
    ));
    bridge_detail.set_xalign(0.0);
    bridge_detail.set_wrap(true);
    bridge_detail.set_selectable(true);
    let bridge_card = status_card(
        "Painel do ambiente local · leitura somente",
        &bridge_value,
        &bridge_detail,
    );
    status_grid.attach(&bridge_card, 0, 1, 2, 1);

    let environment_value = Label::new(Some("Diagnóstico ainda não executado."));
    environment_value.set_xalign(0.0);
    environment_value.add_css_class("launcher-status-value");
    let environment_detail = Label::new(Some(
        "Analisa dependências obrigatórias e opcionais, distribuição Linux e a raiz de armazenamento do IAlocal. A análise é somente leitura.",
    ));
    environment_detail.set_xalign(0.0);
    environment_detail.set_wrap(true);
    environment_detail.set_selectable(true);
    environment_detail.add_css_class("launcher-status-detail");
    let environment_card = status_card(
        "Preparação do ambiente",
        &environment_value,
        &environment_detail,
    );

    let last_updated = Label::new(Some("Aguardando primeira coleta."));
    last_updated.set_xalign(0.0);
    last_updated.add_css_class("launcher-muted");

    let refresh_button = Button::with_label("Atualizar status");
    refresh_button.add_css_class("launcher-secondary-button");
    let diagnose_environment_button = Button::with_label("Diagnosticar ambiente");
    diagnose_environment_button.add_css_class("launcher-secondary-button");
    diagnose_environment_button.set_sensitive(false);

    let environment_actions = GtkBox::new(Orientation::Horizontal, 10);
    environment_actions.append(&refresh_button);
    environment_actions.append(&diagnose_environment_button);

    let environment_panel = GtkBox::new(Orientation::Vertical, 12);
    environment_panel.add_css_class("launcher-panel");
    environment_panel.append(&environment_card);
    environment_panel.append(&environment_actions);

    let update_heading = section_heading(
        "Atualizações do Launcher",
        "Acompanhe a release estável e instale a atualização após validação.",
    );
    let update_status = Label::new(Some(
        "Consulte a versão estável publicada para verificar se há uma atualização.",
    ));
    update_status.set_xalign(0.0);
    update_status.set_wrap(true);
    update_status.set_hexpand(true);
    update_status.add_css_class("launcher-status-detail");
    let update_button = Button::with_label("Verificar atualizações");
    update_button.add_css_class("launcher-primary-button");
    let update_row = GtkBox::new(Orientation::Horizontal, 12);
    update_row.add_css_class("launcher-update-row");
    update_row.append(&update_status);
    update_row.append(&update_button);

    let policy_note = Label::new(Some(
        "O Launcher observa o ambiente por uma Bridge local somente leitura. Fechar esta janela não para o Agent, não descarrega modelos e não interrompe inferências.",
    ));
    policy_note.set_xalign(0.0);
    policy_note.set_wrap(true);
    policy_note.add_css_class("launcher-muted");

    content.append(&hero);
    content.append(&featured_heading);
    content.append(&featured_grid);
    content.append(&environment_heading);
    content.append(&status_grid);
    content.append(&onboarding_card);
    content.append(&environment_panel);
    content.append(&last_updated);
    content.append(&update_heading);
    content.append(&update_row);
    content.append(&navigation_status);
    content.append(&policy_note);

    scroll.set_child(Some(&content));
    workspace.append(&scroll);
    root.append(&sidebar);
    root.append(&workspace);

    stack.add_named(&root, Some("dashboard"));
    stack.set_visible_child_name("splash");
    window.set_child(Some(&stack));

    let (snapshot_tx, snapshot_rx) = mpsc::channel::<LauncherSnapshot>();
    let (environment_tx, environment_rx) = mpsc::channel::<Result<Value, String>>();
    let (update_tx, update_rx) = mpsc::channel::<UpdateUiEvent>();
    let pending_release = Rc::new(RefCell::new(None::<ReleaseInfo>));
    let update_running = Rc::new(Cell::new(false));
    let environment_available = Rc::new(Cell::new(false));
    let environment_running = Rc::new(Cell::new(false));
    let refresh_button_for_results = refresh_button.clone();
    let environment_widgets = EnvironmentWidgets {
        value: environment_value.clone(),
        detail: environment_detail.clone(),
        button: diagnose_environment_button.clone(),
        available: environment_available.clone(),
        running: environment_running.clone(),
    };
    let update_button_for_results = update_button.clone();
    let update_status_for_results = update_status.clone();
    let pending_release_for_results = pending_release.clone();
    let update_running_for_results = update_running.clone();
    let widgets_for_results = SnapshotWidgets {
        service_value: service_value.clone(),
        service_detail: service_detail.clone(),
        health_value: health_value.clone(),
        health_detail: health_detail.clone(),
        bridge_value: bridge_value.clone(),
        bridge_detail: bridge_detail.clone(),
        onboarding_value: onboarding_value.clone(),
        onboarding_detail: onboarding_detail.clone(),
        last_updated: last_updated.clone(),
        open_button: open_button.clone(),
        environment_button: diagnose_environment_button.clone(),
        environment_available: environment_available.clone(),
        environment_running: environment_running.clone(),
    };

    glib::timeout_add_local(Duration::from_millis(100), move || {
        while let Ok(snapshot) = snapshot_rx.try_recv() {
            apply_snapshot(&snapshot, &widgets_for_results);
            refresh_button_for_results.set_sensitive(true);
        }
        while let Ok(result) = environment_rx.try_recv() {
            apply_environment_result(&result, &environment_widgets);
        }
        while let Ok(event) = update_rx.try_recv() {
            match event {
                UpdateUiEvent::Checked(Ok(UpdateCheck::UpToDate { current_version })) => {
                    pending_release_for_results.borrow_mut().take();
                    update_status_for_results.set_label(&format!(
                        "Launcher atualizado · versão instalada: {current_version}."
                    ));
                    update_button_for_results.set_label("Verificar atualizações");
                    update_button_for_results.set_sensitive(true);
                    update_running_for_results.set(false);
                }
                UpdateUiEvent::Checked(Ok(UpdateCheck::Available(release))) => {
                    update_status_for_results.set_label(&format!(
                        "Nova versão {} disponível. Clique em instalar para baixar, validar e autorizar a atualização.",
                        release.latest_version
                    ));
                    update_button_for_results
                        .set_label(&format!("Instalar {}", release.latest_version));
                    pending_release_for_results.replace(Some(release));
                    update_button_for_results.set_sensitive(true);
                    update_running_for_results.set(false);
                }
                UpdateUiEvent::Checked(Err(reason)) => {
                    update_status_for_results.set_label(&format!(
                        "Não foi possível verificar atualizações: {reason}"
                    ));
                    update_button_for_results.set_label("Verificar atualizações");
                    update_button_for_results.set_sensitive(true);
                    update_running_for_results.set(false);
                }
                UpdateUiEvent::Installed {
                    result: Ok(()),
                    release,
                } => {
                    pending_release_for_results.borrow_mut().take();
                    update_status_for_results.set_label(&format!(
                        "Versão {} instalada. Feche e abra o Launcher novamente para carregar o binário atualizado.",
                        release.latest_version
                    ));
                    update_button_for_results.set_label("Verificar atualizações");
                    update_button_for_results.set_sensitive(true);
                    update_running_for_results.set(false);
                }
                UpdateUiEvent::Installed {
                    result: Err(reason),
                    release,
                } => {
                    update_status_for_results
                        .set_label(&format!("A atualização não foi concluída: {reason}"));
                    pending_release_for_results.replace(Some(release));
                    update_button_for_results.set_label("Tentar novamente");
                    update_button_for_results.set_sensitive(true);
                    update_running_for_results.set(false);
                }
            }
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

    let update_sender_for_click = update_tx.clone();
    let pending_release_for_click = pending_release.clone();
    let update_running_for_click = update_running.clone();
    let update_button_for_click = update_button.clone();
    let update_status_for_click = update_status.clone();
    update_button.connect_clicked(move |_| {
        if update_running_for_click.replace(true) {
            return;
        }
        update_button_for_click.set_sensitive(false);

        if let Some(release) = pending_release_for_click.borrow_mut().take() {
            update_button_for_click.set_label("Instalando…");
            update_status_for_click.set_label(
                "Baixando o pacote oficial e validando SHA-256 e metadados antes de solicitar autorização.",
            );
            let sender = update_sender_for_click.clone();
            thread::spawn(move || {
                let result = updater::install_update(&release);
                let _ = sender.send(UpdateUiEvent::Installed { result, release });
            });
        } else {
            update_button_for_click.set_label("Consultando…");
            update_status_for_click.set_label(
                "Consultando a release estável oficial do IAlocal no GitHub.",
            );
            let sender = update_sender_for_click.clone();
            thread::spawn(move || {
                let result = updater::check_for_update();
                let _ = sender.send(UpdateUiEvent::Checked(result));
            });
        }
    });

    let core_for_environment = core.clone();
    let sender_for_environment = environment_tx.clone();
    let environment_button_for_click = diagnose_environment_button.clone();
    let environment_value_for_click = environment_value.clone();
    let environment_detail_for_click = environment_detail.clone();
    let environment_available_for_click = environment_available.clone();
    let environment_running_for_click = environment_running.clone();
    diagnose_environment_button.connect_clicked(move |_| {
        if !environment_available_for_click.get() || environment_running_for_click.replace(true) {
            return;
        }
        environment_button_for_click.set_sensitive(false);
        environment_value_for_click.set_label("Analisando o ambiente local…");
        environment_detail_for_click.set_label(
            "Verificando requisitos, toolchains opcionais e a raiz de armazenamento. A janela continua responsiva.",
        );
        spawn_environment_diagnostic(
            core_for_environment.clone(),
            sender_for_environment.clone(),
        );
    });

    let navigation_status_for_guide = navigation_status.clone();
    guide_button.connect_clicked(move |_| {
        if let Err(error) = gtk4::gio::AppInfo::launch_default_for_uri(
            INSTALL_GUIDE_URL,
            None::<&gtk4::gio::AppLaunchContext>,
        ) {
            navigation_status_for_guide.set_label(&format!(
                "Não foi possível abrir o guia no navegador padrão: {error}"
            ));
        }
    });

    let app_for_about = application.clone();
    let parent_for_about = window.clone();
    about_button.connect_clicked(move |_| {
        show_about_dialog(&app_for_about, &parent_for_about);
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

    let topbar_status = navigation_status.clone();
    topbar_open_button.connect_clicked(move |_| {
        if let Err(error) = gtk4::gio::AppInfo::launch_default_for_uri(
            WEB_INTERFACE_URL,
            None::<&gtk4::gio::AppLaunchContext>,
        ) {
            topbar_status.set_label(&format!(
                "Não foi possível abrir o IAlocal no navegador padrão: {error}"
            ));
        }
    });

    let explore_status = navigation_status.clone();
    explore_button.connect_clicked(move |_| {
        if let Err(error) = gtk4::gio::AppInfo::launch_default_for_uri(
            "https://kaio2571.github.io/IAlocal/pages/store.html",
            None::<&gtk4::gio::AppLaunchContext>,
        ) {
            explore_status.set_label(&format!(
                "Não foi possível abrir a Loja de modelos no navegador padrão: {error}"
            ));
        }
    });

    // One state machine governs pointer hover, keyboard focus and explicit pinning.
    let sidebar_state = Rc::new(SidebarInteractionState::default());
    let sidebar_animation = Rc::new(Cell::new(0_u64));

    let motion = gtk4::EventControllerMotion::new();
    let state_on_enter = sidebar_state.clone();
    let layout_on_enter = sidebar_layout.clone();
    let sidebar_on_enter = sidebar.downgrade();
    let toggle_on_enter = sidebar_toggle.clone();
    let animation_on_enter = sidebar_animation.clone();
    motion.connect_enter(move |_, _, _| {
        state_on_enter.pointer_inside.set(true);
        if let Some(sidebar) = sidebar_on_enter.upgrade() {
            sync_sidebar_state(
                &sidebar,
                &toggle_on_enter,
                &state_on_enter,
                &layout_on_enter,
                &animation_on_enter,
            );
        }
    });
    let state_on_leave = sidebar_state.clone();
    let layout_on_leave = sidebar_layout.clone();
    let sidebar_on_leave = sidebar.downgrade();
    let toggle_on_leave = sidebar_toggle.clone();
    let animation_on_leave = sidebar_animation.clone();
    motion.connect_leave(move |_| {
        state_on_leave.pointer_inside.set(false);
        if let Some(sidebar) = sidebar_on_leave.upgrade() {
            sync_sidebar_state(
                &sidebar,
                &toggle_on_leave,
                &state_on_leave,
                &layout_on_leave,
                &animation_on_leave,
            );
        }
    });
    sidebar.add_controller(motion);

    let focus = gtk4::EventControllerFocus::new();
    let state_on_focus = sidebar_state.clone();
    let layout_on_focus = sidebar_layout.clone();
    let sidebar_on_focus = sidebar.downgrade();
    let toggle_on_focus = sidebar_toggle.clone();
    let animation_on_focus = sidebar_animation.clone();
    focus.connect_enter(move |_| {
        state_on_focus.focus_inside.set(true);
        if let Some(sidebar) = sidebar_on_focus.upgrade() {
            sync_sidebar_state(
                &sidebar,
                &toggle_on_focus,
                &state_on_focus,
                &layout_on_focus,
                &animation_on_focus,
            );
        }
    });
    let state_on_focus_leave = sidebar_state.clone();
    let layout_on_focus_leave = sidebar_layout.clone();
    let sidebar_on_focus_leave = sidebar.downgrade();
    let toggle_on_focus_leave = sidebar_toggle.clone();
    let animation_on_focus_leave = sidebar_animation.clone();
    focus.connect_leave(move |_| {
        state_on_focus_leave.focus_inside.set(false);
        if let Some(sidebar) = sidebar_on_focus_leave.upgrade() {
            sync_sidebar_state(
                &sidebar,
                &toggle_on_focus_leave,
                &state_on_focus_leave,
                &layout_on_focus_leave,
                &animation_on_focus_leave,
            );
        }
    });
    sidebar.add_controller(focus);

    let state_on_toggle = sidebar_state.clone();
    let layout_on_toggle = sidebar_layout.clone();
    let sidebar_on_toggle = sidebar.clone();
    let toggle_on_toggle = sidebar_toggle.clone();
    let animation_on_toggle = sidebar_animation.clone();
    sidebar_toggle.connect_clicked(move |_| {
        state_on_toggle
            .pinned_open
            .set(!state_on_toggle.pinned_open.get());
        sync_sidebar_state(
            &sidebar_on_toggle,
            &toggle_on_toggle,
            &state_on_toggle,
            &layout_on_toggle,
            &animation_on_toggle,
        );
    });

    window.present();

    let skip_intro = std::env::var_os("IALOCAL_LAUNCHER_SKIP_INTRO").is_some();
    if skip_intro {
        stack.set_visible_child_name("dashboard");
    } else {
        splash_screen.start();
        crate::splash::play_startup_sound();

        let stack_for_intro = stack.clone();
        glib::timeout_add_local_once(Duration::from_millis(2_850), move || {
            stack_for_intro.set_visible_child_name("dashboard");
        });
    }

    refresh_button.set_sensitive(false);
    spawn_refresh(core, snapshot_tx);
}

fn install_launcher_css() {
    const LAUNCHER_CSS: &str = r#"
    window {
        background-color: @ialocal-bg;
        color: @ialocal-text;
        font-family: Inter, Cantarell, sans-serif;
    }
    .launcher-shell,
    .launcher-workspace,
    .launcher-content {
        background-color: @ialocal-bg;
        color: @ialocal-text;
    }
    .launcher-sidebar {
        min-width: 0;
        /* 10px left + 9px right + 1px divider = 20px shared layout chrome. */
        padding: 22px 9px 15px 10px;
        background-color: @ialocal-sidebar;
        border-right: 1px solid @ialocal-border;
        overflow: hidden;
    }
    .launcher-sidebar.collapsed {
        padding-left: 10px;
        padding-right: 9px;
    }
    .launcher-brand {
        min-height: 49px;
        margin-bottom: 22px;
        padding: 0 9px 17px;
        border-bottom: 1px solid @ialocal-border-soft;
    }
    .launcher-sidebar.collapsed .launcher-brand {
        justify-content: center;
        padding-left: 0;
        padding-right: 0;
    }
    .launcher-sidebar.collapsed .launcher-sidebar-connection {
        padding: 8px 4px;
        border-color: transparent;
        background-color: transparent;
    }
    .launcher-brand-mark,
    .ialocal-brand-mark-frame,
    .ialocal-brand-mark-background {
        background-color: #000000;
    }
    .launcher-brand-name {
        color: @ialocal-text;
        font-size: 13px;
        font-weight: 800;
        letter-spacing: 1.5px;
    }
    .launcher-brand-caption {
        color: @ialocal-dim;
        font-size: 8px;
        font-weight: 700;
        letter-spacing: 1px;
    }
    .launcher-brand-copy,
    .launcher-nav-label,
    .launcher-nav-group-title,
    .launcher-sidebar-connection-copy {
        transition: opacity 150ms ease, margin 180ms ease;
    }
    .launcher-eyebrow,
    .launcher-nav-group-title {
        color: @ialocal-dim;
        font-size: 9px;
        font-weight: 700;
        letter-spacing: 1.3px;
    }
    .launcher-nav-group {
        margin-top: 22px;
    }
    .launcher-nav-group-title {
        margin: 0 0 8px 11px;
    }
    .launcher-nav-button {
        min-height: 41px;
        padding: 0 11px;
        border: 1px solid transparent;
        border-radius: 5px;
        background-color: transparent;
        color: @ialocal-muted;
        font-size: 12px;
        font-weight: 600;
        transition: background-color 140ms ease, color 140ms ease, border-color 140ms ease;
    }
    .launcher-nav-button:hover {
        background-color: @ialocal-surface-hover;
        color: @ialocal-text;
    }
    .launcher-nav-button.active {
        border-color: @ialocal-selected-border;
        background-color: @ialocal-selected-surface;
        color: @ialocal-text;
    }
    .launcher-nav-button:focus-visible,
    .launcher-sidebar-toggle:focus-visible {
        outline: 2px solid @ialocal-text;
        outline-offset: 2px;
    }
    .launcher-nav-row {
        min-width: 0;
    }
    .launcher-nav-icon {
        min-width: 22px;
        color: @ialocal-icon;
    }
    .launcher-nav-button.active .launcher-nav-icon {
        color: @ialocal-text;
    }
    .launcher-sidebar-toggle image {
        color: @ialocal-text;
    }
    .launcher-card-icon {
        color: @ialocal-icon;
    }
    .ialocal-brand-mark-image {
        min-width: 0;
        min-height: 0;
    }
    .launcher-nav-label {
        min-width: 0;
        color: inherit;
        font-size: 12px;
    }
    .launcher-sidebar.collapsed .launcher-nav-button {
        padding-left: 0;
        padding-right: 0;
    }
    .launcher-sidebar-connection {
        min-height: 42px;
        padding: 12px 11px;
        border: 1px solid @ialocal-border;
        border-radius: 6px;
        background-color: @ialocal-surface;
    }
    .launcher-sidebar-connection-icon {
        color: @ialocal-muted;
        font-size: 14px;
    }
    .launcher-sidebar-agent {
        color: @ialocal-text;
        font-size: 12px;
        font-weight: 650;
    }
    .launcher-sidebar-footer {
        margin-top: 8px;
    }
    .launcher-sidebar-toggle {
        min-width: 34px;
        min-height: 34px;
        padding: 0 8px;
        border: 1px solid @ialocal-border;
        border-radius: 4px;
        background-color: transparent;
        color: @ialocal-text;
    }
    .launcher-sidebar-toggle:hover {
        background-color: @ialocal-surface-hover;
        border-color: @ialocal-border-strong;
    }
    .launcher-muted {
        color: @ialocal-dim;
        font-size: 10px;
        line-height: 1.5;
    }
    .launcher-topbar {
        min-height: 60px;
        border-bottom: 1px solid @ialocal-border-soft;
        background-color: @ialocal-bg;
    }
    .launcher-breadcrumb {
        color: @ialocal-muted;
        font-size: 11px;
        font-weight: 600;
    }
    .launcher-privacy {
        color: @ialocal-dim;
        font-size: 9px;
        font-weight: 700;
        letter-spacing: 1px;
    }
    .launcher-hero {
        padding: 24px;
        border: 1px solid @ialocal-border;
        border-radius: 7px;
        background-color: @ialocal-surface;
    }
    .launcher-hero-eyebrow {
        color: @ialocal-muted;
        font-size: 9px;
        font-weight: 700;
        letter-spacing: 1.4px;
    }
    .launcher-hero-title {
        color: @ialocal-text;
        font-size: 34px;
        font-weight: 650;
        letter-spacing: -0.5px;
    }
    .launcher-hero-description {
        color: @ialocal-muted;
        font-size: 12px;
        line-height: 1.6;
    }
    .launcher-primary-button {
        min-height: 40px;
        padding: 0 15px;
        border: 1px solid @ialocal-text;
        border-radius: 3px;
        background-color: @ialocal-text;
        color: @ialocal-bg;
        font-size: 11px;
        font-weight: 750;
    }
    .launcher-primary-button:hover {
        border-color: @ialocal-text-hover;
        background-color: @ialocal-text-hover;
    }
    .launcher-primary-button:disabled {
        border-color: #777777;
        background-color: #777777;
        color: @ialocal-bg;
    }
    .launcher-secondary-button {
        min-height: 36px;
        padding: 0 13px;
        border: 1px solid @ialocal-border;
        border-radius: 4px;
        background-color: transparent;
        color: @ialocal-text;
        font-size: 10px;
        font-weight: 650;
    }
    .launcher-secondary-button:hover {
        border-color: @ialocal-border-strong;
        background-color: @ialocal-surface-hover;
    }
    .launcher-section-title {
        color: @ialocal-text;
        font-size: 16px;
        font-weight: 650;
    }
    .launcher-section-description {
        color: @ialocal-muted;
        font-size: 10px;
    }
    .launcher-feature-card {
        min-height: 132px;
        padding: 16px;
        border: 1px solid @ialocal-border;
        border-radius: 5px;
        background-color: @ialocal-surface;
        color: @ialocal-text;
    }
    .launcher-feature-card:hover {
        border-color: @ialocal-border-strong;
        background-color: @ialocal-surface-hover;
    }
    .launcher-card-heading {
        min-height: 22px;
    }
    .launcher-card-icon {
        color: @ialocal-icon;
    }
    .launcher-card-kicker {
        color: @ialocal-dim;
        font-size: 9px;
        font-weight: 700;
        letter-spacing: 1.5px;
    }
    .launcher-card-title {
        color: @ialocal-text;
        font-size: 14px;
        font-weight: 650;
    }
    .launcher-card-description {
        color: @ialocal-muted;
        font-size: 10px;
        line-height: 1.5;
    }
    .launcher-card-action {
        color: @ialocal-text;
        font-size: 9px;
        font-weight: 650;
    }
    .launcher-status-card {
        padding: 8px;
        border: 1px solid @ialocal-border;
        border-radius: 5px;
        background-color: @ialocal-surface;
        color: @ialocal-text;
    }
    .launcher-status-card > label {
        color: @ialocal-muted;
        font-size: 10px;
        font-weight: 650;
    }
    .launcher-status-value {
        color: @ialocal-text;
        font-size: 13px;
        font-weight: 700;
    }
    .launcher-status-detail {
        color: @ialocal-muted;
        font-size: 10px;
        line-height: 1.55;
    }
    .launcher-panel {
        padding: 15px;
        border: 1px solid @ialocal-border;
        border-radius: 5px;
        background-color: @ialocal-surface;
    }
    .launcher-update-row {
        padding: 15px;
        border: 1px solid @ialocal-border;
        border-radius: 5px;
        background-color: @ialocal-surface;
    }
    button:disabled {
        opacity: 0.5;
    }
    "#;

    let provider = gtk4::CssProvider::new();
    provider.load_from_data(&crate::visual::compose_stylesheet(LAUNCHER_CSS));
    if let Some(display) = gtk4::gdk::Display::default() {
        gtk4::style_context_add_provider_for_display(
            &display,
            &provider,
            gtk4::STYLE_PROVIDER_PRIORITY_APPLICATION,
        );
    }
}

fn append_nav_group(
    sidebar: &GtkBox,
    title: &str,
    entries: &[(&str, &str, &'static str)],
    active: Option<&str>,
    status: &Label,
    nav_rows: &Rc<RefCell<Vec<(GtkBox, Label)>>>,
    group_titles: &Rc<RefCell<Vec<Label>>>,
) {
    let group = GtkBox::new(Orientation::Vertical, 3);
    group.add_css_class("launcher-nav-group");
    group.set_margin_top(5);
    let heading = Label::new(Some(title));
    heading.add_css_class("launcher-eyebrow");
    heading.add_css_class("launcher-nav-group-title");
    heading.set_xalign(0.0);
    heading.set_margin_start(10);
    heading.set_margin_bottom(4);
    group_titles.borrow_mut().push(heading.clone());
    group.append(&heading);

    for (icon, label, uri) in entries.iter().copied() {
        let (button, row, label_widget) = icon_text_button_parts(icon, label);
        row.set_halign(gtk4::Align::Center);
        row.set_hexpand(false);
        label_widget.set_visible(false);
        nav_rows.borrow_mut().push((row, label_widget));
        button.add_css_class("launcher-nav-button");
        button.set_halign(gtk4::Align::Fill);
        button.set_hexpand(true);
        button.set_tooltip_text(Some(label));
        if active == Some(label) {
            button.add_css_class("active");
        }
        connect_uri_button(&button, uri, status);
        group.append(&button);
    }
    sidebar.append(&group);
}

fn lucide_icon(name: &str, pixel_size: i32) -> Image {
    // Hicolor symbolic actions inherit the same foreground color as the WebUI's
    // currentColor Lucide SVGs, including the white active-navigation state.
    let icon_name = format!("{name}-symbolic");
    let icon = Image::from_icon_name(&icon_name);
    icon.set_pixel_size(pixel_size);
    icon
}

fn icon_text_button_parts(icon: &str, label: &str) -> (Button, GtkBox, Label) {
    let button = Button::new();
    let row = GtkBox::new(Orientation::Horizontal, 11);
    row.add_css_class("launcher-nav-row");
    let icon = lucide_icon(icon, 18);
    icon.add_css_class("launcher-nav-icon");
    let label = Label::new(Some(label));
    label.add_css_class("launcher-nav-label");
    label.set_xalign(0.0);
    label.set_hexpand(true);
    row.append(&icon);
    row.append(&label);
    button.set_child(Some(&row));
    (button, row, label)
}

fn animate_sidebar_width<F>(
    sidebar: &GtkBox,
    target_width: i32,
    animation_generation: &Rc<Cell<u64>>,
    on_complete: F,
) where
    F: FnOnce() + 'static,
{
    let generation = animation_generation.get().wrapping_add(1);
    animation_generation.set(generation);

    let current_width = sidebar.width();
    let start_width = if current_width > 0 {
        current_width.saturating_sub(SIDEBAR_LAYOUT_CHROME)
    } else {
        SIDEBAR_COLLAPSED_WIDTH
    };
    if start_width == target_width {
        sidebar.set_size_request(target_width, -1);
        on_complete();
        return;
    }

    let started = Instant::now();
    let sidebar = sidebar.clone();
    let animation_generation = animation_generation.clone();
    let mut on_complete = Some(on_complete);
    glib::timeout_add_local(Duration::from_millis(16), move || {
        if animation_generation.get() != generation {
            return glib::ControlFlow::Break;
        }

        let progress = (started.elapsed().as_secs_f64() / (SIDEBAR_ANIMATION_MS as f64 / 1000.0))
            .clamp(0.0, 1.0);
        let eased = progress * progress * (3.0 - 2.0 * progress);
        let width = start_width as f64 + (target_width - start_width) as f64 * eased;
        sidebar.set_size_request(width.round() as i32, -1);

        if progress >= 1.0 {
            sidebar.set_size_request(target_width, -1);
            if let Some(callback) = on_complete.take() {
                callback();
            }
            glib::ControlFlow::Break
        } else {
            glib::ControlFlow::Continue
        }
    });
}

#[derive(Clone)]
struct SidebarCompactWidgets {
    brand: GtkBox,
    brand_copy: GtkBox,
    connection_icon: Label,
    connection_copy: GtkBox,
    nav_rows: Rc<RefCell<Vec<(GtkBox, Label)>>>,
    group_titles: Rc<RefCell<Vec<Label>>>,
}

impl SidebarCompactWidgets {
    fn apply(&self, expanded: bool) {
        self.brand.set_halign(if expanded {
            gtk4::Align::Fill
        } else {
            gtk4::Align::Center
        });
        self.brand.set_hexpand(expanded);
        self.brand_copy.set_visible(expanded);
        self.connection_icon.set_visible(true);
        self.connection_copy.set_visible(expanded);
        for title in self.group_titles.borrow().iter() {
            title.set_visible(expanded);
        }
        for (row, label) in self.nav_rows.borrow().iter() {
            row.set_halign(if expanded {
                gtk4::Align::Fill
            } else {
                gtk4::Align::Center
            });
            row.set_hexpand(expanded);
            label.set_visible(expanded);
        }
    }
}

#[derive(Default)]
struct SidebarInteractionState {
    pinned_open: Cell<bool>,
    pointer_inside: Cell<bool>,
    focus_inside: Cell<bool>,
}

impl SidebarInteractionState {
    fn is_expanded(&self) -> bool {
        self.pinned_open.get() || self.pointer_inside.get() || self.focus_inside.get()
    }
}

fn sidebar_target_width(expanded: bool) -> i32 {
    if expanded {
        SIDEBAR_EXPANDED_WIDTH
    } else {
        SIDEBAR_COLLAPSED_WIDTH
    }
}

#[cfg(test)]
fn sidebar_outer_width(expanded: bool) -> i32 {
    sidebar_target_width(expanded) + SIDEBAR_LAYOUT_CHROME
}

fn sync_sidebar_state(
    sidebar: &GtkBox,
    toggle: &Button,
    state: &SidebarInteractionState,
    layout: &SidebarCompactWidgets,
    animation_generation: &Rc<Cell<u64>>,
) {
    let expanded = state.is_expanded();
    if expanded {
        // Keep the compact children measured during the width animation. Revealing
        // text before the width grows would force GTK to allocate the natural width.
        sidebar.remove_css_class("collapsed");
        toggle.set_child(Some(&lucide_icon("panel-left-close", 18)));
        toggle.set_tooltip_text(Some("Recolher automaticamente ao sair"));
    } else {
        // Hide long labels first so their natural width cannot hold the rail open.
        layout.apply(false);
        sidebar.add_css_class("collapsed");
        toggle.set_child(Some(&lucide_icon("panel-left-open", 18)));
        toggle.set_tooltip_text(Some("Fixar barra lateral aberta"));
    }

    let target_width = sidebar_target_width(expanded);
    let expanded_layout = layout.clone();
    animate_sidebar_width(sidebar, target_width, animation_generation, move || {
        if expanded {
            expanded_layout.apply(true);
        }
    });
}

fn connect_uri_button(button: &Button, uri: &'static str, status: &Label) {
    let status_for_click = status.clone();
    button.connect_clicked(move |_| {
        if let Err(error) =
            gtk4::gio::AppInfo::launch_default_for_uri(uri, None::<&gtk4::gio::AppLaunchContext>)
        {
            status_for_click.set_label(&format!(
                "Não foi possível abrir a página solicitada no navegador padrão: {error}"
            ));
        }
    });
}

fn section_heading(title: &str, description: &str) -> GtkBox {
    let heading = GtkBox::new(Orientation::Vertical, 4);
    let title_label = Label::new(Some(title));
    title_label.add_css_class("launcher-section-title");
    title_label.set_xalign(0.0);
    let description_label = Label::new(Some(description));
    description_label.add_css_class("launcher-section-description");
    description_label.set_xalign(0.0);
    description_label.set_wrap(true);
    heading.append(&title_label);
    heading.append(&description_label);
    heading
}

fn feature_card(
    icon_name: &str,
    title: &str,
    description: &str,
    action: &str,
    uri: &'static str,
    status: &Label,
) -> Button {
    let button = Button::new();
    button.add_css_class("launcher-feature-card");
    button.set_hexpand(true);
    button.set_halign(gtk4::Align::Fill);

    let card = GtkBox::new(Orientation::Vertical, 9);
    card.set_halign(gtk4::Align::Fill);
    card.set_valign(gtk4::Align::Center);

    let card_heading = GtkBox::new(Orientation::Horizontal, 9);
    card_heading.add_css_class("launcher-card-heading");
    let icon = lucide_icon(icon_name, 18);
    icon.add_css_class("launcher-card-icon");
    let kicker = Label::new(Some("IAlocal"));
    kicker.add_css_class("launcher-card-kicker");
    kicker.set_xalign(0.0);
    card_heading.append(&icon);
    card_heading.append(&kicker);

    let title_label = Label::new(Some(title));
    title_label.add_css_class("launcher-card-title");
    title_label.set_xalign(0.0);
    let description_label = Label::new(Some(description));
    description_label.add_css_class("launcher-card-description");
    description_label.set_xalign(0.0);
    description_label.set_wrap(true);
    description_label.set_max_width_chars(35);
    let action_label = Label::new(Some(action));
    action_label.add_css_class("launcher-card-action");
    action_label.set_xalign(0.0);
    card.append(&card_heading);
    card.append(&title_label);
    card.append(&description_label);
    card.append(&action_label);
    button.set_child(Some(&card));

    connect_uri_button(&button, uri, status);
    button
}

fn show_about_dialog(application: &Application, parent: &ApplicationWindow) {
    let dialog = ApplicationWindow::builder()
        .application(application)
        .title("Sobre o IAlocal Launcher")
        .default_width(460)
        .default_height(340)
        .build();
    dialog.set_transient_for(Some(parent));
    dialog.set_modal(true);

    let content = GtkBox::new(Orientation::Vertical, 14);
    content.set_margin_top(22);
    content.set_margin_bottom(22);
    content.set_margin_start(22);
    content.set_margin_end(22);

    let title = Label::new(Some("IAlocal Launcher"));
    title.set_xalign(0.0);
    title.add_css_class("title-1");

    let legal_notice = Label::new(Some(
        "Copyright © 2026 IAlocal contributors.\n\n         Este programa é software livre: você pode redistribuí-lo e/ou modificá-lo sob os termos da GNU General Public License, versão 3.0.\n\n         Este programa é distribuído SEM QUALQUER GARANTIA, na extensão permitida pela lei aplicável. Consulte a licença para conhecer seus direitos e as condições completas.",
    ));
    legal_notice.set_xalign(0.0);
    legal_notice.set_wrap(true);
    legal_notice.set_selectable(true);

    let license_button = Button::with_label("Consultar GNU GPL 3.0");
    let source_button = Button::with_label("Código-fonte");
    let close_button = Button::with_label("Fechar");
    let status = Label::new(Some(
        "A cópia da licença também é instalada em /usr/share/licenses/ialocal-launcher/LICENSE.",
    ));
    status.set_xalign(0.0);
    status.set_wrap(true);
    status.add_css_class("dim-label");

    let status_for_license = status.clone();
    license_button.connect_clicked(move |_| {
        if let Err(error) = gtk4::gio::AppInfo::launch_default_for_uri(
            "https://www.gnu.org/licenses/gpl-3.0.html",
            None::<&gtk4::gio::AppLaunchContext>,
        ) {
            status_for_license.set_label(&format!("Não foi possível abrir a licença: {error}"));
        }
    });

    let status_for_source = status.clone();
    source_button.connect_clicked(move |_| {
        if let Err(error) = gtk4::gio::AppInfo::launch_default_for_uri(
            "https://github.com/kaio2571/IAlocal",
            None::<&gtk4::gio::AppLaunchContext>,
        ) {
            status_for_source.set_label(&format!("Não foi possível abrir o código-fonte: {error}"));
        }
    });

    let dialog_for_close = dialog.clone();
    close_button.connect_clicked(move |_| dialog_for_close.close());

    let links = GtkBox::new(Orientation::Horizontal, 8);
    links.append(&license_button);
    links.append(&source_button);
    links.append(&close_button);

    content.append(&title);
    content.append(&legal_notice);
    content.append(&status);
    content.append(&links);
    dialog.set_child(Some(&content));
    dialog.present();
}

fn status_card(title: &str, value: &Label, detail: &Label) -> Frame {
    let frame = Frame::new(Some(title));
    frame.add_css_class("launcher-status-card");
    let content = GtkBox::new(Orientation::Vertical, 8);
    content.set_margin_top(14);
    content.set_margin_bottom(14);
    content.set_margin_start(14);
    content.set_margin_end(14);
    value.add_css_class("heading");
    value.add_css_class("launcher-status-value");
    detail.add_css_class("launcher-status-detail");
    content.append(value);
    content.append(detail);
    frame.set_child(Some(&content));
    frame
}

fn spawn_environment_diagnostic(
    core: Arc<LauncherCore>,
    sender: mpsc::Sender<Result<Value, String>>,
) {
    thread::spawn(move || {
        let result = core.diagnose_environment();
        let _ = sender.send(result);
    });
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
        let gpu_count = match gpus {
            Some(items) => format!("{} GPU(s)", items.len()),
            None => "contagem de GPUs indisponível".to_string(),
        };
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
            "Hardware: {cpu} · {} threads · RAM {} total / {} disponível · {gpu_count}",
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
        match executors.get("executors").and_then(Value::as_array) {
            None => lines.push("Executores: estado desconhecido".to_string()),
            Some(items) if items.is_empty() => {
                lines.push("Executores: nenhum detectado".to_string())
            }
            Some(items) => {
                let summary = items
                    .iter()
                    .take(6)
                    .filter_map(|item| {
                        let name = item.get("name")?.as_str()?;
                        let running = match item.get("running").and_then(Value::as_bool) {
                            Some(true) => "online",
                            Some(false) => "inativo",
                            None => "estado desconhecido",
                        };
                        let count = item
                            .get("models_count")
                            .and_then(Value::as_u64)
                            .map(|value| format!("{value} modelo(s)"))
                            .unwrap_or_else(|| "quantidade de modelos indisponível".to_string());
                        Some(format!("{name} {running} · {count}"))
                    })
                    .collect::<Vec<_>>()
                    .join(" | ");
                lines.push(if summary.is_empty() {
                    "Executores: dados incompletos".to_string()
                } else {
                    format!("Executores: {summary}")
                });
            }
        }
    } else {
        lines.push("Executores: leitura indisponível".to_string());
    }

    if let Some(storage) = section_data(dashboard, "storage") {
        match storage.get("volumes").and_then(Value::as_array) {
            None => lines.push("Armazenamento: estado desconhecido".to_string()),
            Some(volumes) if volumes.is_empty() => {
                lines.push("Armazenamento: nenhum volume montado identificado".to_string())
            }
            Some(volumes) => {
                let summary = volumes
                    .iter()
                    .take(3)
                    .filter_map(|volume| {
                        let mount = volume.get("mountpoint")?.as_str()?;
                        let available = volume.get("available_bytes").and_then(Value::as_u64);
                        Some(format!("{mount} · livre {}", format_gib(available)))
                    })
                    .collect::<Vec<_>>()
                    .join(" | ");
                lines.push(if summary.is_empty() {
                    "Armazenamento: dados incompletos".to_string()
                } else {
                    format!("Armazenamento: {summary}")
                });
            }
        }
    } else {
        lines.push("Armazenamento: leitura indisponível".to_string());
    }

    if let Some(runtimes) = section_data(dashboard, "runtimes") {
        match runtimes.get("runtimes").and_then(Value::as_array) {
            None => lines.push("Runtimes: estado desconhecido".to_string()),
            Some(items) if items.is_empty() => {
                lines.push("Runtimes: nenhum runtime registrado".to_string())
            }
            Some(items) => {
                let summary = items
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
                    .join(" | ");
                lines.push(if summary.is_empty() {
                    "Runtimes: dados incompletos".to_string()
                } else {
                    format!("Runtimes: {summary}")
                });
            }
        }
    } else {
        lines.push("Runtimes: leitura indisponível".to_string());
    }

    if let Some(logs) = section_data(dashboard, "logs") {
        match logs.get("entries").and_then(Value::as_array) {
            None => lines.push("Logs: estado desconhecido".to_string()),
            Some(entries) if entries.is_empty() => {
                lines.push("Logs: sem mensagens recentes".to_string())
            }
            Some(entries) => {
                let summary = entries
                    .iter()
                    .rev()
                    .take(2)
                    .filter_map(|item| {
                        let message = item.get("message")?.as_str()?;
                        let compact = message.split_whitespace().collect::<Vec<_>>().join(" ");
                        Some(compact.chars().take(100).collect::<String>())
                    })
                    .collect::<Vec<_>>()
                    .join(" | ");
                lines.push(if summary.is_empty() {
                    "Logs: registros indisponíveis".to_string()
                } else {
                    format!("Logs: {summary}")
                });
            }
        }
    } else {
        lines.push("Logs: journald indisponível".to_string());
    }

    lines.join("\n")
}

struct SnapshotWidgets {
    open_button: Button,
    environment_button: Button,
    environment_available: Rc<Cell<bool>>,
    environment_running: Rc<Cell<bool>>,
    service_value: Label,
    service_detail: Label,
    health_value: Label,
    health_detail: Label,
    bridge_value: Label,
    bridge_detail: Label,
    onboarding_value: Label,
    onboarding_detail: Label,
    last_updated: Label,
}

struct EnvironmentWidgets {
    value: Label,
    detail: Label,
    button: Button,
    available: Rc<Cell<bool>>,
    running: Rc<Cell<bool>>,
}

fn can_open_web(health: &AgentHealth, bridge: &BridgeObservation) -> bool {
    matches!(health, AgentHealth::Ready { .. }) && matches!(bridge, BridgeObservation::Ready(_))
}

fn onboarding_copy(
    service_state: &ServiceState,
    health: &AgentHealth,
    bridge: &BridgeObservation,
) -> (&'static str, &'static str) {
    if matches!(health, AgentHealth::Incompatible { .. }) {
        return (
            "Agent precisa de atualização",
            "A versão do Agent não atende ao contrato da Bridge. Atualize para 0.31.58 ou superior pelo mecanismo oficial do IAlocal.",
        );
    }

    if matches!(health, AgentHealth::Ready { .. }) {
        return match bridge {
            BridgeObservation::Ready(_) => (
                "Agent e Bridge conectados",
                "A conectividade local está pronta. Execute “Diagnosticar ambiente” para verificar dependências, toolchains e a raiz de armazenamento antes de concluir o onboarding.",
            ),
            BridgeObservation::Unavailable(_) => (
                "Agent conectado; Bridge indisponível",
                "O Agent responde e atende à versão mínima, mas o socket nativo não conectou. Verifique as permissões em XDG_RUNTIME_DIR e consulte os logs do serviço.",
            ),
        };
    }

    match service_state {
        ServiceState::NotInstalled => (
            "Agent ainda não instalado",
            "Comece pelo guia oficial para instalar o Agent. Depois volte aqui e selecione “Atualizar status”. O Launcher não instala serviços por conta própria.",
        ),
        ServiceState::Failed => (
            "O serviço do Agent falhou",
            "Consulte os logs com: journalctl --user -u ialocal-agent.service -n 50 --no-pager. O Launcher não reinicia o serviço nem altera sua configuração.",
        ),
        ServiceState::Inactive => (
            "Agent instalado, mas inativo",
            "Se a instalação já foi concluída, inicie manualmente com: systemctl --user start ialocal-agent.service. Depois atualize o status nesta janela.",
        ),
        ServiceState::Activating | ServiceState::Deactivating => (
            "Serviço em transição",
            "Aguarde a operação iniciada fora do Launcher terminar e atualize o status.",
        ),
        ServiceState::Active => match health {
            AgentHealth::Unavailable => (
                "Agent sem resposta",
                "O serviço aparece ativo, mas o endpoint local não respondeu. Consulte os logs com: journalctl --user -u ialocal-agent.service -n 50 --no-pager.",
            ),
            AgentHealth::Incompatible { .. } => unreachable!("compatibilidade tratada acima"),
            AgentHealth::Rejected { status_code: 403 } => (
                "Agent precisa de atualização",
                "Atualize o Agent pelo instalador oficial. A Bridge nativa requer a versão 0.31.58 ou superior.",
            ),
            AgentHealth::Rejected { .. } => (
                "Resposta do Agent rejeitada",
                "O endpoint local retornou um status inesperado. Consulte o diagnóstico do Agent.",
            ),
            AgentHealth::InvalidResponse => (
                "Resposta inválida do Agent",
                "A porta local respondeu, mas não apresentou o contrato de saúde do IAlocal. Verifique se outro processo está ocupando a porta.",
            ),
            AgentHealth::Ready { .. } => unreachable!("estado Ready tratado acima"),
        },
        ServiceState::Unknown => (
            "Não foi possível determinar o serviço",
            "O Launcher não conseguiu ler o estado do systemd do usuário. Verifique a sessão systemd --user e tente atualizar o status novamente.",
        ),
    }
}

fn apply_environment_result(result: &Result<Value, String>, widgets: &EnvironmentWidgets) {
    match result {
        Ok(report) if report.is_object() => {
            let (title, detail) = format_environment_diagnostics(report);
            widgets.value.set_label(&title);
            widgets.detail.set_label(&detail);
        }
        Ok(_) => {
            widgets.value.set_label("Relatório de ambiente inválido");
            widgets
                .detail
                .set_label("O Agent retornou um formato que o Launcher não reconhece.");
        }
        Err(reason) => {
            widgets.value.set_label("Diagnóstico indisponível");
            widgets.detail.set_label(reason);
        }
    }
    widgets.running.set(false);
    widgets.button.set_sensitive(widgets.available.get());
}

fn format_environment_diagnostics(report: &Value) -> (String, String) {
    let status = report
        .get("status")
        .and_then(Value::as_str)
        .unwrap_or("unknown");
    let summary = report.get("summary");
    let required_total = summary
        .and_then(|value| value.get("required_checks"))
        .and_then(Value::as_u64);
    let required_ready = summary
        .and_then(|value| value.get("required_ready"))
        .and_then(Value::as_u64);
    let optional_total = summary
        .and_then(|value| value.get("optional_checks"))
        .and_then(Value::as_u64);
    let optional_ready = summary
        .and_then(|value| value.get("optional_ready"))
        .and_then(Value::as_u64);

    let title = match (status, required_ready, required_total) {
        ("ready", Some(ready), Some(total)) => {
            format!("Ambiente básico pronto · {ready}/{total} requisitos")
        }
        ("incomplete", Some(ready), Some(total)) => {
            format!("Ambiente incompleto · {ready}/{total} requisitos obrigatórios")
        }
        ("ready", _, _) => "Ambiente básico pronto".to_string(),
        ("incomplete", _, _) => "Ambiente incompleto".to_string(),
        _ => "Estado do ambiente desconhecido".to_string(),
    };

    let platform = report
        .pointer("/platform/distribution")
        .and_then(Value::as_str)
        .unwrap_or("Distribuição não identificada");
    let root = report.get("storage_root");
    let root_path = root
        .and_then(|value| value.get("path"))
        .and_then(Value::as_str)
        .unwrap_or("raiz não identificada");
    let root_state = root
        .and_then(|value| value.get("state"))
        .and_then(Value::as_str)
        .unwrap_or("unknown");
    let root_free = root
        .and_then(|value| value.get("available_bytes"))
        .and_then(Value::as_u64);
    let mut lines = vec![
        format!("Sistema: {platform}"),
        format!(
            "IALOCAL_AI_ROOT: {root_path} · {root_state} · livre {}",
            format_gib(root_free)
        ),
    ];

    if let (Some(ready), Some(total)) = (optional_ready, optional_total) {
        lines.push(format!("Opcionais disponíveis: {ready}/{total}"));
    }

    let groups = report.get("groups").and_then(Value::as_array);
    if let Some(groups) = groups {
        for group in groups.iter().take(8) {
            let label = group
                .get("label")
                .and_then(Value::as_str)
                .unwrap_or("Grupo");
            let state = group
                .get("state")
                .and_then(Value::as_str)
                .unwrap_or("unknown");
            let missing = group
                .get("checks")
                .and_then(Value::as_array)
                .map(|checks| {
                    checks
                        .iter()
                        .filter(|check| {
                            check.get("required").and_then(Value::as_bool) == Some(true)
                                && check.get("state").and_then(Value::as_str) != Some("ready")
                        })
                        .filter_map(|check| check.get("label").and_then(Value::as_str))
                        .take(3)
                        .collect::<Vec<_>>()
                })
                .unwrap_or_default();
            let suffix = if missing.is_empty() {
                String::new()
            } else {
                format!(" · pendências: {}", missing.join(", "))
            };
            lines.push(format!("{label}: {state}{suffix}"));
        }
    } else {
        lines.push("Grupos de requisitos: indisponíveis".to_string());
    }

    let recommendations = report
        .get("install_recommendations")
        .and_then(Value::as_array)
        .map(Vec::len)
        .unwrap_or(0);
    if recommendations > 0 {
        lines.push(format!(
            "{recommendations} recomendação(ões) de pacotes disponível(is); execução manual após revisão."
        ));
    }

    if let Some(generated_at) = report.get("generated_at").and_then(Value::as_str) {
        lines.push(format!("Coletado em: {generated_at}"));
    }
    let detail = lines.join("\n");
    (title, detail.chars().take(2800).collect())
}

fn apply_snapshot(snapshot: &LauncherSnapshot, widgets: &SnapshotWidgets) {
    let ready = can_open_web(&snapshot.health, &snapshot.bridge);
    widgets.open_button.set_sensitive(ready);
    widgets.environment_available.set(ready);
    widgets
        .environment_button
        .set_sensitive(ready && !widgets.environment_running.get());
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
        AgentHealth::Incompatible { version } => {
            widgets.health_value.set_label("Versão incompatível");
            widgets
                .health_detail
                .set_label(&format!("Agent {version} · mínimo exigido: 0.31.58"));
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

    let (onboarding_title, onboarding_text) =
        onboarding_copy(&snapshot.service.state, &snapshot.health, &snapshot.bridge);
    widgets.onboarding_value.set_label(onboarding_title);
    widgets.onboarding_detail.set_label(onboarding_text);

    let timestamp = snapshot
        .observed_at
        .duration_since(UNIX_EPOCH)
        .map(|duration| duration.as_secs())
        .unwrap_or_default();
    widgets
        .last_updated
        .set_label(&format!("Coleta concluída · Unix UTC: {timestamp}"));
}

#[cfg(test)]
mod onboarding_tests {
    use super::*;

    #[test]
    fn web_ui_is_enabled_only_when_agent_and_bridge_are_ready() {
        assert!(can_open_web(
            &AgentHealth::Ready {
                version: "0.31.58".to_string(),
            },
            &BridgeObservation::Ready(serde_json::json!({}))
        ));
        assert!(!can_open_web(
            &AgentHealth::Incompatible {
                version: "0.31.56".to_string(),
            },
            &BridgeObservation::Ready(serde_json::json!({}))
        ));
        assert!(!can_open_web(
            &AgentHealth::Ready {
                version: "0.31.58".to_string(),
            },
            &BridgeObservation::Unavailable("socket ausente".to_string())
        ));
        assert!(!can_open_web(
            &AgentHealth::Unavailable,
            &BridgeObservation::Unavailable("socket ausente".to_string())
        ));
    }

    #[test]
    fn guides_a_new_user_when_agent_is_missing() {
        let (title, _) = onboarding_copy(
            &ServiceState::NotInstalled,
            &AgentHealth::Unavailable,
            &BridgeObservation::Unavailable("socket ausente".to_string()),
        );
        assert_eq!(title, "Agent ainda não instalado");
    }

    #[test]
    fn distinguishes_agent_ready_from_bridge_ready() {
        let health = AgentHealth::Ready {
            version: "0.31.58".to_string(),
        };
        let (ready, _) = onboarding_copy(
            &ServiceState::Active,
            &health,
            &BridgeObservation::Ready(serde_json::json!({})),
        );
        let (partial, _) = onboarding_copy(
            &ServiceState::Active,
            &health,
            &BridgeObservation::Unavailable("socket indisponível".to_string()),
        );
        assert_eq!(ready, "Agent e Bridge conectados");
        assert_eq!(partial, "Agent conectado; Bridge indisponível");
    }

    #[test]
    fn missing_hardware_and_inventory_fields_are_not_reported_as_zero() {
        let dashboard = serde_json::json!({
            "sections": {
                "hardware": {
                    "available": true,
                    "data": {"hardware": {"cpu": {"name": "Test CPU"}}}
                },
                "executors": {"available": true, "data": {}},
                "storage": {"available": true, "data": {}},
                "runtimes": {"available": true, "data": {}},
                "logs": {"available": true, "data": {}}
            }
        });

        let summary = format_bridge_dashboard(&dashboard);
        assert!(summary.contains("contagem de GPUs indisponível"));
        assert!(summary.contains("Executores: estado desconhecido"));
        assert!(summary.contains("Armazenamento: estado desconhecido"));
        assert!(summary.contains("Runtimes: estado desconhecido"));
        assert!(summary.contains("Logs: estado desconhecido"));
        assert!(!summary.contains("0 GPU(s)"));
        assert!(!summary.contains("nenhum detectado"));
    }

    #[test]
    fn explicitly_empty_inventories_are_reported_as_empty() {
        let dashboard = serde_json::json!({
            "sections": {
                "hardware": {"available": true, "data": {"hardware": {"gpus": []}}},
                "executors": {"available": true, "data": {"executors": []}},
                "storage": {"available": true, "data": {"volumes": []}},
                "runtimes": {"available": true, "data": {"runtimes": []}},
                "logs": {"available": true, "data": {"entries": []}}
            }
        });

        let summary = format_bridge_dashboard(&dashboard);
        assert!(summary.contains("0 GPU(s)"));
        assert!(summary.contains("Executores: nenhum detectado"));
        assert!(summary.contains("Armazenamento: nenhum volume montado identificado"));
        assert!(summary.contains("Runtimes: nenhum runtime registrado"));
        assert!(summary.contains("Logs: sem mensagens recentes"));
    }

    #[test]
    fn environment_diagnostics_show_required_gaps_and_storage_root() {
        let report = serde_json::json!({
            "status": "incomplete",
            "summary": {
                "required_checks": 3,
                "required_ready": 2,
                "optional_checks": 5,
                "optional_ready": 1
            },
            "platform": {"distribution": "Arch Linux"},
            "storage_root": {
                "path": "/mnt/AILocal/AI",
                "state": "read_only",
                "available_bytes": 1073741824
            },
            "groups": [{
                "label": "Base do Agent",
                "state": "blocked",
                "checks": [
                    {"label": "Python 3", "required": true, "state": "ready"},
                    {"label": "systemd do usuário", "required": true, "state": "missing"},
                    {"label": "Node.js", "required": false, "state": "missing"}
                ]
            }],
            "install_recommendations": [{"packages": ["python"]}],
            "generated_at": "2026-12-16T12:00:00+00:00"
        });

        let (title, detail) = format_environment_diagnostics(&report);
        assert!(title.contains("2/3"));
        assert!(detail.contains("Arch Linux"));
        assert!(detail.contains("/mnt/AILocal/AI"));
        assert!(detail.contains("systemd do usuário"));
        assert!(detail.contains("read_only"));
        assert!(detail.contains("execução manual após revisão"));
        assert!(!detail.contains("sudo pacman"));
    }

    #[test]
    fn environment_diagnostics_do_not_invent_zero_when_summary_is_missing() {
        let report = serde_json::json!({
            "status": "unknown",
            "groups": null
        });
        let (title, detail) = format_environment_diagnostics(&report);
        assert_eq!(title, "Estado do ambiente desconhecido");
        assert!(detail.contains("raiz não identificada"));
        assert!(detail.contains("Grupos de requisitos: indisponíveis"));
        assert!(!title.contains("0/0"));
    }

    #[test]
    fn sidebar_matches_the_webui_76px_rail_and_250px_expanded_width() {
        assert_eq!(sidebar_target_width(false), 56);
        assert_eq!(sidebar_target_width(true), 230);
        assert_eq!(sidebar_outer_width(false), 76);
        assert_eq!(sidebar_outer_width(true), 250);
    }

    #[test]
    fn sidebar_starts_collapsed_and_expands_only_for_pointer_focus_or_pin() {
        let state = SidebarInteractionState::default();
        assert!(!state.is_expanded());

        state.pointer_inside.set(true);
        assert!(state.is_expanded());
        state.pointer_inside.set(false);
        assert!(!state.is_expanded());

        state.focus_inside.set(true);
        assert!(state.is_expanded());
        state.focus_inside.set(false);
        assert!(!state.is_expanded());

        state.pinned_open.set(true);
        assert!(state.is_expanded());
    }

    #[test]
    fn sidebar_remains_expanded_when_pointer_leaves_but_keyboard_focus_remains() {
        let state = SidebarInteractionState::default();
        state.pointer_inside.set(true);
        state.focus_inside.set(true);
        assert!(state.is_expanded());

        state.pointer_inside.set(false);
        assert!(state.is_expanded());

        state.focus_inside.set(false);
        assert!(!state.is_expanded());
    }

    #[test]
    fn sidebar_pin_survives_pointer_and_focus_exit_until_unpinned() {
        let state = SidebarInteractionState::default();
        state.pinned_open.set(true);
        state.pointer_inside.set(true);
        state.focus_inside.set(true);

        state.pointer_inside.set(false);
        state.focus_inside.set(false);
        assert!(state.is_expanded());

        state.pinned_open.set(false);
        assert!(!state.is_expanded());
    }

    #[test]
    fn recommends_update_for_an_outdated_agent_version() {
        let (title, _) = onboarding_copy(
            &ServiceState::Active,
            &AgentHealth::Incompatible {
                version: "0.31.56".to_string(),
            },
            &BridgeObservation::Unavailable("sem conexão".to_string()),
        );
        assert_eq!(title, "Agent precisa de atualização");
    }

    #[test]
    fn recommends_update_for_legacy_native_health_rejection() {
        let (title, _) = onboarding_copy(
            &ServiceState::Active,
            &AgentHealth::Rejected { status_code: 403 },
            &BridgeObservation::Unavailable("sem conexão".to_string()),
        );
        assert_eq!(title, "Agent precisa de atualização");
    }
}
