"""Minimalist Gizmo desk-companion emblem shared by the app icon and system tray."""

import math

from PIL import Image, ImageDraw

_RGBA = tuple[int, int, int, int]


def _draw_capsule(
    draw: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    width: float,
    fill: _RGBA,
) -> None:
    """Draw a line segment with rounded end caps."""
    r = width / 2
    draw.line((p0, p1), fill=fill, width=max(1, round(width)))
    for x, y in (p0, p1):
        draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def render_gizmo_icon(size: int = 512, *, connected: bool = True) -> Image.Image:
    """Render the minimalist Gizmo desk-companion icon with crisp supersampling.

    Draws a flat, geometric silhouette of the hardware: dark matte chassis, OLED window with
    awake capsule eyes (or sleeping dashes when disconnected), green & red buttons, and a rotary
    encoder dial.
    """
    master_size = max(512, size)
    s = float(master_size)
    canvas = Image.new("RGBA", (master_size, master_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # --- 1. Matte dark chassis ---
    pad = s * 0.055
    body_box = (pad, pad, s - pad, s - pad)
    body_radius = s * 0.225
    body_fill: _RGBA = (26, 31, 40, 255) if connected else (24, 27, 34, 255)
    draw.rounded_rectangle(body_box, radius=body_radius, fill=body_fill)

    rim = Image.new("RGBA", (master_size, master_size), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(
        body_box,
        radius=body_radius,
        outline=(255, 255, 255, 32 if connected else 22),
        width=max(2, round(s * 0.014)),
    )
    canvas = Image.alpha_composite(canvas, rim)
    draw = ImageDraw.Draw(canvas)

    # --- 2. Clean OLED window with awake / sleeping companion eyes ---
    screen_box = (s * 0.165, s * 0.175, s * 0.835, s * 0.52)
    screen_radius = s * 0.075
    draw.rounded_rectangle(screen_box, radius=screen_radius, fill=(11, 14, 20, 255))

    screen_rim = Image.new("RGBA", (master_size, master_size), (0, 0, 0, 0))
    ImageDraw.Draw(screen_rim).rounded_rectangle(
        screen_box,
        radius=screen_radius,
        outline=(255, 255, 255, 26 if connected else 18),
        width=max(2, round(s * 0.011)),
    )
    canvas = Image.alpha_composite(canvas, screen_rim)
    draw = ImageDraw.Draw(canvas)

    eye_cy = (screen_box[1] + screen_box[3]) / 2
    eye_xs = (s * 0.375, s * 0.625)
    if connected:
        eye_w, eye_h = s * 0.072, s * 0.155
        for cx in eye_xs:
            draw.rounded_rectangle(
                (cx - eye_w / 2, eye_cy - eye_h / 2, cx + eye_w / 2, eye_cy + eye_h / 2),
                radius=eye_w / 2,
                fill=(237, 240, 245, 255),
            )
    else:
        eye_w, eye_h = s * 0.13, s * 0.044
        for cx in eye_xs:
            draw.rounded_rectangle(
                (cx - eye_w / 2, eye_cy - eye_h / 2, cx + eye_w / 2, eye_cy + eye_h / 2),
                radius=eye_h / 2,
                fill=(130, 140, 155, 255),
            )

    # --- 3. Bottom controls: green button, red button, rotary encoder ---
    controls_y = s * 0.705
    btn_r = s * 0.07

    green: _RGBA = (56, 193, 114, 255) if connected else (84, 110, 96, 255)
    red: _RGBA = (224, 90, 90, 255) if connected else (120, 88, 92, 255)

    for cx, color in ((s * 0.26, green), (s * 0.45, red)):
        draw.ellipse((cx - btn_r, controls_y - btn_r, cx + btn_r, controls_y + btn_r), fill=color)

    # Rotary encoder dial
    knob_cx = s * 0.715
    knob_r = s * 0.118
    ring_color: _RGBA = (218, 226, 236, 255) if connected else (130, 140, 154, 255)
    knob_fill: _RGBA = (36, 43, 56, 255) if connected else (32, 36, 44, 255)
    draw.ellipse(
        (knob_cx - knob_r, controls_y - knob_r, knob_cx + knob_r, controls_y + knob_r),
        fill=knob_fill,
        outline=ring_color,
        width=max(3, round(s * 0.022)),
    )

    # Clean encoder index notch (~1:30 o'clock)
    angle = math.radians(-45)
    inner = knob_r * 0.28
    outer = knob_r * 0.64
    _draw_capsule(
        draw,
        (knob_cx + math.cos(angle) * inner, controls_y + math.sin(angle) * inner),
        (knob_cx + math.cos(angle) * outer, controls_y + math.sin(angle) * outer),
        width=s * 0.024,
        fill=ring_color,
    )

    if size != master_size:
        return canvas.resize((size, size), Image.Resampling.LANCZOS)
    return canvas
