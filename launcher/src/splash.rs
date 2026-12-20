// SPDX-License-Identifier: GPL-3.0-only
//! Animated startup sequence and an original, optional retro-style audio cue.

use std::path::Path;
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

use gtk4::prelude::*;
use gtk4::{Align, Box as GtkBox, CssProvider, DrawingArea, Label, Orientation, Overlay};

const SPLASH_CSS: &str = r#"
.splash-surface {
    background-color: #050914;
}
.splash-title {
    color: #f1f7ff;
    font-size: 34px;
    font-weight: 800;
    letter-spacing: 1px;
}
.splash-glow {
    color: #35bfff;
    font-size: 35px;
    font-weight: 800;
    letter-spacing: 1px;
    text-shadow: 0 0 22px rgba(20, 155, 255, 0.95),
                 0 0 44px rgba(0, 105, 255, 0.60);
}
.splash-subtitle {
    color: #8fa7c4;
    font-size: 11px;
    letter-spacing: 2px;
}
.splash-caption {
    color: #6d86a5;
    font-size: 12px;
}
"#;

pub struct SplashScreen {
    pub widget: GtkBox,
    logo: DrawingArea,
    dots: DrawingArea,
    glow_title: Label,
    sharp_title: Label,
}

impl SplashScreen {
    pub fn new() -> Self {
        install_css();

        let widget = GtkBox::new(Orientation::Vertical, 0);
        widget.add_css_class("splash-surface");
        widget.set_hexpand(true);
        widget.set_vexpand(true);

        let center = GtkBox::new(Orientation::Vertical, 15);
        center.set_halign(Align::Center);
        center.set_valign(Align::Center);
        center.set_hexpand(true);
        center.set_vexpand(true);

        let logo = DrawingArea::new();
        logo.set_content_width(88);
        logo.set_content_height(88);
        logo.set_halign(Align::Center);
        logo.set_draw_func(|_, context, width, height| {
            draw_cube_mark(context, width, height);
        });

        let glow_title = Label::new(Some("IAlocal"));
        glow_title.add_css_class("splash-glow");
        glow_title.set_halign(Align::Center);
        glow_title.set_valign(Align::Center);
        let sharp_title = Label::new(Some("IAlocal"));
        sharp_title.add_css_class("splash-title");
        sharp_title.set_halign(Align::Center);
        sharp_title.set_valign(Align::Center);
        sharp_title.set_opacity(0.0);

        let title_layers = Overlay::new();
        title_layers.set_child(Some(&glow_title));
        title_layers.add_overlay(&sharp_title);
        title_layers.set_halign(Align::Center);
        title_layers.set_valign(Align::Center);
        title_layers.set_size_request(340, 54);

        let subtitle = Label::new(Some("AMBIENTE LOCAL DE INTELIGÊNCIA"));
        subtitle.add_css_class("splash-subtitle");
        subtitle.set_halign(Align::Center);

        let dots = DrawingArea::new();
        dots.set_content_width(360);
        dots.set_content_height(58);
        dots.set_halign(Align::Center);
        dots.set_draw_func(|_, context, width, height| {
            draw_wave_dots(context, width, height);
        });

        let caption = Label::new(Some("Preparando o ambiente local…"));
        caption.add_css_class("splash-caption");
        caption.set_halign(Align::Center);

        center.append(&logo);
        center.append(&title_layers);
        center.append(&subtitle);
        center.append(&dots);
        center.append(&caption);
        widget.append(&center);

        Self {
            widget,
            logo,
            dots,
            glow_title,
            sharp_title,
        }
    }

    /// Starts the blur-to-sharp reveal and keeps the loading wave moving.
    pub fn start(&self) {
        let reveal_started = Instant::now();
        let glow = self.glow_title.clone();
        let sharp = self.sharp_title.clone();

        glib::timeout_add_local(Duration::from_millis(16), move || {
            let progress = (reveal_started.elapsed().as_secs_f64() / 1.15).clamp(0.0, 1.0);
            let eased = 1.0 - (1.0 - progress).powi(3);
            glow.set_opacity(0.88 * (1.0 - eased));
            sharp.set_opacity(eased);

            if progress >= 1.0 {
                glib::ControlFlow::Break
            } else {
                glib::ControlFlow::Continue
            }
        });

        let dots = self.dots.clone();
        let dots_started = Instant::now();
        glib::timeout_add_local(Duration::from_millis(16), move || {
            dots.queue_draw();
            if dots_started.elapsed() >= Duration::from_millis(3_450) {
                glib::ControlFlow::Break
            } else {
                glib::ControlFlow::Continue
            }
        });

        // Keep the logo alive with its owning widget for the full intro.
        self.logo.queue_draw();
    }
}

fn install_css() {
    let provider = CssProvider::new();
    provider.load_from_data(SPLASH_CSS);

    if let Some(display) = gtk4::gdk::Display::default() {
        gtk4::style_context_add_provider_for_display(
            &display,
            &provider,
            gtk4::STYLE_PROVIDER_PRIORITY_APPLICATION,
        );
    }
}

fn draw_cube_mark(context: &gtk4::cairo::Context, width: i32, height: i32) {
    let cx = f64::from(width.max(1)) / 2.0;
    let cy = f64::from(height.max(1)) / 2.0;
    let top = (cx, cy - 28.0);
    let upper_right = (cx + 25.0, cy - 13.0);
    let middle_right = (cx + 25.0, cy + 15.0);
    let bottom = (cx, cy + 30.0);
    let middle_left = (cx - 25.0, cy + 15.0);
    let upper_left = (cx - 25.0, cy - 13.0);
    let center = (cx, cy);

    let segments = [
        (top, upper_right),
        (upper_right, center),
        (center, upper_left),
        (upper_left, top),
        (upper_left, middle_left),
        (middle_left, bottom),
        (bottom, middle_right),
        (middle_right, upper_right),
        (center, bottom),
    ];

    for (line_width, alpha) in [(9.0, 0.12), (2.2, 0.96)] {
        context.new_path();
        for (from, to) in segments {
            context.move_to(from.0, from.1);
            context.line_to(to.0, to.1);
        }
        context.set_line_width(line_width);
        context.set_line_cap(gtk4::cairo::LineCap::Round);
        context.set_line_join(gtk4::cairo::LineJoin::Round);
        context.set_source_rgba(0.08, 0.67, 1.0, alpha);
        let _ = context.stroke();
    }
}

fn draw_wave_dots(context: &gtk4::cairo::Context, width: i32, height: i32) {
    use std::f64::consts::TAU;

    let width = f64::from(width.max(1));
    let height = f64::from(height.max(1));
    let elapsed = STARTUP_ANIMATION_EPOCH
        .get_or_init(Instant::now)
        .elapsed()
        .as_secs_f64();
    let count = 13usize;
    let margin = 13.0;
    let travel = height * 0.56;
    let middle = height * 0.50;

    for index in 0..count {
        let phase = (elapsed * 0.62 + index as f64 * 0.105).fract();
        let (y, opacity) = if phase < 0.5 {
            let progress = phase / 0.5;
            (
                middle + travel * 0.5 - travel * progress,
                (1.0 - progress).powf(1.35),
            )
        } else {
            let progress = (phase - 0.5) / 0.5;
            (
                middle - travel * 0.5 + travel * progress,
                progress.powf(1.35),
            )
        };

        let x = margin + (width - margin * 2.0) * index as f64 / (count - 1) as f64;
        let pulse = 0.82 + 0.18 * (TAU * phase).sin().abs();
        let radius = 3.2 * pulse;

        context.set_source_rgba(0.06, 0.58, 1.0, opacity * 0.12);
        context.arc(x, y, radius * 3.2, 0.0, TAU);
        let _ = context.fill();

        context.set_source_rgba(0.16, 0.72, 1.0, opacity * 0.30);
        context.arc(x, y, radius * 1.8, 0.0, TAU);
        let _ = context.fill();

        context.set_source_rgba(0.72, 0.92, 1.0, opacity * 0.94);
        context.arc(x, y, radius, 0.0, TAU);
        let _ = context.fill();
    }
}

static STARTUP_ANIMATION_EPOCH: std::sync::OnceLock<Instant> = std::sync::OnceLock::new();

/// Plays a short, original synthesized startup cue using an available Linux
/// audio utility. Missing audio utilities or devices never block the launcher.
pub fn play_startup_sound() {
    if matches!(std::env::var("IALOCAL_LAUNCHER_MUTE").as_deref(), Ok("1")) {
        return;
    }

    thread::spawn(|| {
        let audio_path = std::env::temp_dir().join(format!(
            "ialocal-launcher-startup-{}.wav",
            std::process::id()
        ));

        let samples = synthesize_startup_wav();
        if std::fs::write(&audio_path, samples).is_err() {
            return;
        }

        // Audio is best-effort: unavailable players/devices never affect the UI.
        let _ = play_with_available_player(&audio_path);
        let _ = std::fs::remove_file(audio_path);
    });
}

fn play_with_available_player(path: &Path) -> bool {
    for player in ["pw-play", "paplay", "aplay", "ffplay"] {
        let mut command = Command::new(player);
        match player {
            "pw-play" => {
                command.arg("--volume=0.55").arg(path);
            }
            "paplay" => {
                command.arg("--volume=30000").arg(path);
            }
            "aplay" => {
                command.arg("-q").arg(path);
            }
            "ffplay" => {
                command
                    .args(["-nodisp", "-autoexit", "-loglevel", "quiet"])
                    .arg(path);
            }
            _ => continue,
        }

        let result = command
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn();

        if let Ok(mut child) = result {
            if child.wait().map(|status| status.success()).unwrap_or(false) {
                return true;
            }
        }
    }

    false
}

fn synthesize_startup_wav() -> Vec<u8> {
    const SAMPLE_RATE: u32 = 44_100;
    const CHANNELS: u16 = 2;
    const DURATION: f64 = 2.18;

    let frame_count = (SAMPLE_RATE as f64 * DURATION) as usize;
    let data_size = frame_count * CHANNELS as usize * 2;
    let mut wav = Vec::with_capacity(44 + data_size);

    wav.extend_from_slice(b"RIFF");
    wav.extend_from_slice(&((36 + data_size) as u32).to_le_bytes());
    wav.extend_from_slice(b"WAVEfmt ");
    wav.extend_from_slice(&16u32.to_le_bytes());
    wav.extend_from_slice(&1u16.to_le_bytes());
    wav.extend_from_slice(&CHANNELS.to_le_bytes());
    wav.extend_from_slice(&SAMPLE_RATE.to_le_bytes());
    wav.extend_from_slice(&(SAMPLE_RATE * CHANNELS as u32 * 2).to_le_bytes());
    wav.extend_from_slice(&(CHANNELS * 2).to_le_bytes());
    wav.extend_from_slice(&16u16.to_le_bytes());
    wav.extend_from_slice(b"data");
    wav.extend_from_slice(&(data_size as u32).to_le_bytes());

    let notes = [
        (174.61, 0.00, 1.72, 0.16),
        (261.63, 0.10, 1.55, 0.14),
        (392.00, 0.32, 1.28, 0.12),
        (523.25, 0.62, 1.08, 0.12),
        (659.25, 0.88, 0.88, 0.09),
        (783.99, 1.14, 0.70, 0.075),
        (1046.50, 1.34, 0.52, 0.045),
    ];

    for frame in 0..frame_count {
        let time = frame as f64 / SAMPLE_RATE as f64;
        let mut sample = 0.0f64;

        for (frequency, start, duration, gain) in notes {
            let local = time - start;
            if !(0.0..duration).contains(&local) {
                continue;
            }

            let attack = (local / 0.028).clamp(0.0, 1.0);
            let release = if local > duration - 0.20 {
                ((duration - local) / 0.20).clamp(0.0, 1.0)
            } else {
                1.0
            };
            let envelope = attack * (-local * 1.65).exp() * release;
            let phase = std::f64::consts::TAU * frequency * local;
            let bell = phase.sin() + 0.19 * (phase * 2.01).sin();
            sample += bell * gain * envelope;
        }

        let fade = if time > 1.82 {
            ((DURATION - time) / (DURATION - 1.82)).clamp(0.0, 1.0)
        } else {
            1.0
        };
        let value = (sample * fade * 0.92).clamp(-0.95, 0.95);
        let pcm = (value * i16::MAX as f64) as i16;

        // A subtle channel offset creates width without changing the melody.
        let right = ((value * 0.985) * i16::MAX as f64) as i16;
        wav.extend_from_slice(&pcm.to_le_bytes());
        wav.extend_from_slice(&right.to_le_bytes());
    }

    wav
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn startup_audio_is_a_valid_pcm_wave_file() {
        let wav = synthesize_startup_wav();
        assert_eq!(&wav[0..4], b"RIFF");
        assert_eq!(&wav[8..16], b"WAVEfmt ");
        assert_eq!(&wav[36..40], b"data");
        assert_eq!(u16::from_le_bytes([wav[22], wav[23]]), 2);
        assert_eq!(u16::from_le_bytes([wav[34], wav[35]]), 16);
        let frames = (44_100.0_f64 * 2.18) as usize;
        assert_eq!(wav.len(), 44 + frames * 2 * 2);
    }
}
