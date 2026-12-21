// SPDX-License-Identifier: GPL-3.0-only
//! Shared, canonical IAlocal brand asset used by the native Launcher surfaces.
use std::path::Path;

use gtk4::prelude::*;
use gtk4::{Align, Image};

pub const BRAND_ASSET_PATH: &str = "/usr/share/ialocal-launcher/brand-mark.svg";
pub const SOURCE_BRAND_ASSET_PATH: &str =
    concat!(env!("CARGO_MANIFEST_DIR"), "/data/ialocal-brand-mark.svg");
pub const BRAND_MARK_WIDTH: i32 = 56;
pub const BRAND_MARK_HEIGHT: i32 = 30;

pub const GTK_VISUAL_TOKENS: &str = r#"
@define-color ialocal-bg #080808;
@define-color ialocal-sidebar #0c0c0c;
@define-color ialocal-surface #111111;
@define-color ialocal-surface-hover #151515;
@define-color ialocal-border #2b2b2b;
@define-color ialocal-border-soft #202020;
@define-color ialocal-border-strong #444444;
@define-color ialocal-selected-surface #191919;
@define-color ialocal-selected-border #303030;
@define-color ialocal-text #f4f4f4;
@define-color ialocal-text-hover #dddddd;
@define-color ialocal-muted #999999;
@define-color ialocal-dim #686868;
@define-color ialocal-icon #aaaaaa;
"#;

/// Prepends the WebUI color system to a component-specific GTK stylesheet.
pub fn compose_stylesheet(component_css: &str) -> String {
    format!("{GTK_VISUAL_TOKENS}\n{component_css}")
}

/// Loads the exact geometric mark used by the IAlocal WebUI at its requested size.
/// The SVG has the same 56:30 crop as the website's .brand-mark viewport, so the
/// image never contributes its source PNG's natural 1238px width to GTK layout.
pub fn brand_mark(width: i32, height: i32) -> Image {
    let asset_path = if Path::new(BRAND_ASSET_PATH).is_file() {
        BRAND_ASSET_PATH
    } else {
        SOURCE_BRAND_ASSET_PATH
    };
    let image = Image::from_file(asset_path);
    image.set_pixel_size(width);
    image.set_size_request(width, height);
    image.set_halign(Align::Center);
    image.set_valign(Align::Center);
    image.set_hexpand(false);
    image.set_vexpand(false);
    image.add_css_class("ialocal-brand-mark-image");
    image
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn brand_asset_uses_the_webui_brand_mark_ratio() {
        assert_eq!(BRAND_MARK_WIDTH, 56);
        assert_eq!(BRAND_MARK_HEIGHT, 30);
        assert!(
            (BRAND_MARK_WIDTH as f32 / BRAND_MARK_HEIGHT as f32 - 56.0 / 30.0).abs() < f32::EPSILON
        );
    }

    #[test]
    fn gtk_palette_is_the_same_neutral_system_as_the_webui() {
        for token in [
            "@define-color ialocal-bg #080808;",
            "@define-color ialocal-sidebar #0c0c0c;",
            "@define-color ialocal-surface #111111;",
            "@define-color ialocal-surface-hover #151515;",
            "@define-color ialocal-border #2b2b2b;",
            "@define-color ialocal-selected-surface #191919;",
            "@define-color ialocal-selected-border #303030;",
            "@define-color ialocal-text #f4f4f4;",
            "@define-color ialocal-muted #999999;",
            "@define-color ialocal-dim #686868;",
        ] {
            assert!(
                GTK_VISUAL_TOKENS.contains(token),
                "missing visual token: {token}"
            );
        }
    }

    #[test]
    fn component_stylesheet_always_includes_shared_tokens() {
        let css = compose_stylesheet(".splash-surface { background-color: @ialocal-bg; }");
        assert!(css.starts_with(GTK_VISUAL_TOKENS));
        assert!(css.contains(".splash-surface"));
    }
}
