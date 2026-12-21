// SPDX-License-Identifier: GPL-3.0-only
//! Shared visual assets used by the native Launcher surfaces.
use gtk4::prelude::*;
use gtk4::{Align, Box as GtkBox, Image, Orientation, Overlay, Overflow};

pub const BRAND_ASSET_PATH: &str = "/usr/share/ialocal-launcher/brand.png";

/// Displays the exact geometric brand asset used by the IAlocal WebUI.
/// The image is intentionally zoomed and clipped to the site's 56:30 brand mark.
pub fn brand_mark(width: i32, height: i32, image_size: i32) -> Overlay {
    let frame = Overlay::new();
    frame.add_css_class("ialocal-brand-mark-frame");
    frame.set_size_request(width, height);
    frame.set_overflow(Overflow::Hidden);

    let background = GtkBox::new(Orientation::Horizontal, 0);
    background.set_size_request(width, height);
    background.add_css_class("ialocal-brand-mark-background");
    frame.set_child(Some(&background));

    let image = Image::from_file(BRAND_ASSET_PATH);
    image.set_pixel_size(image_size);
    image.set_halign(Align::Center);
    image.set_valign(Align::Center);
    image.add_css_class("ialocal-brand-mark-image");
    frame.add_overlay(&image);
    frame
}
