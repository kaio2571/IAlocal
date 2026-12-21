// SPDX-License-Identifier: GPL-3.0-only
mod agent;
mod bridge;
mod core;
mod splash;
mod systemd;
mod ui;
mod updater;
mod visual;

use gtk4::gio::prelude::*;
use gtk4::prelude::*;
use std::sync::Arc;

use crate::agent::AgentHealthClient;
use crate::bridge::UnixBridgeClient;
use crate::core::LauncherCore;
use crate::systemd::SystemdClient;

const APPLICATION_ID: &str = "io.github.kaio2571.IAlocalLauncher";

fn main() {
    let application = gtk4::Application::builder()
        .application_id(APPLICATION_ID)
        .build();

    application.connect_activate(|application| {
        // A second activation is routed to this process by GApplication.
        // Re-present the existing window instead of building another one.
        if let Some(window) = application.active_window() {
            window.present();
            return;
        }

        let core = Arc::new(LauncherCore::new(
            Arc::new(SystemdClient),
            Arc::new(AgentHealthClient),
            Arc::new(UnixBridgeClient),
        ));
        ui::build(application, core);
    });

    // GApplication's application ID provides the single-instance session lock.
    // Quitting this process never stops the Agent or any inference runtime.
    let _ = application.run();
}
