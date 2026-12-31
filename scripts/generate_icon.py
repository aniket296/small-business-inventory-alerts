"""Programmatic multi-resolution Windows .ico generator for Small Business Inventory Alerts.

Draws a Deep Espresso-Charcoal (#121110) rounded badge featuring an isometric/front
Industrial Teal (#14B8A6) warehouse crate and a crisp Industrial Amber (#F59E0B)
threshold alert bell badge, saved as multi-resolution assets/app_icon.ico.
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

BG_COLOR = (18, 17, 16, 255)         # #121110 Deep Espresso-Charcoal
PANEL_COLOR = (28, 26, 24, 255)      # #1C1A18 Elevated Surface
BORDER_COLOR = (48, 44, 40, 255)     # #302C28 Structural Border
TEAL_PRIMARY = (20, 184, 166, 255)   # #14B8A6 Industrial Teal
TEAL_DARK = (15, 118, 110, 255)      # #0F766E Deep Teal Shade
AMBER_ACCENT = (245, 158, 11, 255)   # #F59E0B Industrial Amber
CRIMSON_DOT = (244, 63, 94, 255)     # #F43F5E Rose-Crimson
CREAM_TEXT = (250, 247, 242, 255)    # #FAF7F2 Warm Cream


def render_icon_frame(size: int) -> Image.Image:
    """Render a crisp antialiased icon at 4x supersampling and downsample to `size`."""
    scale = 4
    canvas_size = size * scale
    img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(canvas_size * 0.06)
    radius = int(canvas_size * 0.22)

    # Outer rounded Deep Espresso-Charcoal badge
    draw.rounded_rectangle(
        [pad, pad, canvas_size - pad, canvas_size - pad],
        radius=radius,
        fill=BG_COLOR,
        outline=BORDER_COLOR,
        width=max(2, int(canvas_size * 0.025)),
    )

    # Subtle inner recessed surface
    inner_pad = int(canvas_size * 0.11)
    draw.rounded_rectangle(
        [inner_pad, inner_pad, canvas_size - inner_pad, canvas_size - inner_pad],
        radius=int(radius * 0.78),
        fill=PANEL_COLOR,
    )

    # Warehouse crate body (lower-left / center-left)
    crate_left = int(canvas_size * 0.18)
    crate_top = int(canvas_size * 0.34)
    crate_right = int(canvas_size * 0.70)
    crate_bottom = int(canvas_size * 0.80)
    crate_radius = max(2, int(canvas_size * 0.04))

    draw.rounded_rectangle(
        [crate_left, crate_top, crate_right, crate_bottom],
        radius=crate_radius,
        fill=TEAL_DARK,
        outline=TEAL_PRIMARY,
        width=max(2, int(canvas_size * 0.03)),
    )

    # Crate top lid flange
    lid_bottom = int(canvas_size * 0.45)
    draw.rounded_rectangle(
        [crate_left - int(canvas_size * 0.02), crate_top, crate_right + int(canvas_size * 0.02), lid_bottom],
        radius=max(2, int(canvas_size * 0.025)),
        fill=TEAL_PRIMARY,
    )

    # Crate vertical slat & stock barcode bars
    mid_x = (crate_left + crate_right) // 2
    slat_w = max(2, int(canvas_size * 0.035))
    draw.rectangle(
        [mid_x - slat_w // 2, lid_bottom, mid_x + slat_w // 2, crate_bottom - int(canvas_size * 0.02)],
        fill=BG_COLOR,
    )

    # Small stock level indicator bars on the crate face
    bar_y1 = int(canvas_size * 0.56)
    bar_y2 = int(canvas_size * 0.72)
    bar_x1 = int(canvas_size * 0.25)
    bar_x2 = int(canvas_size * 0.37)
    draw.rounded_rectangle(
        [bar_x1, bar_y1, bar_x2, bar_y2],
        radius=max(1, int(canvas_size * 0.015)),
        fill=CREAM_TEXT,
    )

    # Alert bell badge circle (upper-right)
    badge_cx = int(canvas_size * 0.72)
    badge_cy = int(canvas_size * 0.32)
    badge_r = int(canvas_size * 0.21)

    # Cutout ring around alert badge for separation
    ring_r = int(badge_r * 1.18)
    draw.ellipse(
        [badge_cx - ring_r, badge_cy - ring_r, badge_cx + ring_r, badge_cy + ring_r],
        fill=BG_COLOR,
    )
    draw.ellipse(
        [badge_cx - badge_r, badge_cy - badge_r, badge_cx + badge_r, badge_cy + badge_r],
        fill=AMBER_ACCENT,
    )

    # Stylized alert bell / exclamation mark inside Amber badge
    bell_top = badge_cy - int(badge_r * 0.55)
    bell_mid = badge_cy + int(badge_r * 0.22)
    bell_w = int(badge_r * 0.42)
    draw.pieslice(
        [badge_cx - bell_w, bell_top, badge_cx + bell_w, bell_top + bell_w * 2],
        start=180,
        end=360,
        fill=BG_COLOR,
    )
    draw.polygon(
        [
            (badge_cx - bell_w, bell_top + bell_w),
            (badge_cx + bell_w, bell_top + bell_w),
            (badge_cx + int(bell_w * 1.35), bell_mid),
            (badge_cx - int(bell_w * 1.35), bell_mid),
        ],
        fill=BG_COLOR,
    )
    # Bell clapper
    clap_r = max(2, int(badge_r * 0.16))
    draw.ellipse(
        [badge_cx - clap_r, bell_mid + int(clap_r * 0.3), badge_cx + clap_r, bell_mid + int(clap_r * 2.3)],
        fill=BG_COLOR,
    )

    # Crimson status ping dot on top-right edge of bell badge
    dot_cx = badge_cx + int(badge_r * 0.68)
    dot_cy = badge_cy - int(badge_r * 0.68)
    dot_r = max(2, int(badge_r * 0.28))
    draw.ellipse(
        [dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r],
        fill=CRIMSON_DOT,
        outline=BG_COLOR,
        width=max(1, int(canvas_size * 0.015)),
    )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def generate_icon(output_path: Path | None = None) -> Path:
    """Generate multi-resolution app_icon.ico and return its path."""
    project_root = Path(__file__).resolve().parent.parent
    target = output_path or (project_root / "assets" / "app_icon.ico")
    target.parent.mkdir(parents=True, exist_ok=True)

    sizes = [16, 32, 48, 256]
    base_img = render_icon_frame(256)
    additional_frames = [render_icon_frame(s) for s in sizes[:-1]]

    base_img.save(
        target,
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=additional_frames,
    )
    return target


if __name__ == "__main__":
    icon_file = generate_icon()
    print(f"Generated icon: {icon_file} ({icon_file.stat().st_size} bytes)")
