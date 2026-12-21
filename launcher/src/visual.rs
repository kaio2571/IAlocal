// SPDX-License-Identifier: GPL-3.0-only
//! Shared, canonical IAlocal brand asset used by the native Launcher surfaces.
use gtk4::prelude::*;
use gtk4::{Align, Image};

pub const BRAND_ASSET_PATH: &str = "/usr/share/ialocal-launcher/brand-mark.svg";
pub const BRAND_MARK_WIDTH: i32 = 56;
pub const BRAND_MARK_HEIGHT: i32 = 30;

/// Loads the exact geometric mark used by the IAlocal WebUI at its requested size.
/// The SVG has the same 56:30 crop as the website's .brand-mark viewport, so the
/// image never contributes its source PNG's natural 1238px width to GTK layout.
pub fn brand_mark(width: i32, height: i32) -> Image {
    let image = Image::from_file(BRAND_ASSET_PATH);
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
        assert!((BRAND_MARK_WIDTH as f32 / BRAND_MARK_HEIGHT as f32 - 56.0 / 30.0).abs() < f32::EPSILON);
    }
}
