"""Generate the application icon in PNG, ICO and ICNS formats.

The icon is a rounded gradient tile with a white Wi-Fi symbol and an amber
sign-in badge (an arrow entering a doorway) in the lower-right corner.

Run from the repository root:

    python tools/generate_icon.py
"""

from __future__ import annotations

import io
import math
import struct
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
PACKAGE = ROOT / "src" / "public_wifi_portal"

# Supersampled canvas; the final icon is downscaled to 1024.
S = 2048
FINAL_SIZE = 1024
PACKAGE_SIZE = 256

GRADIENT_START = (37, 99, 235)    # blue-600
GRADIENT_END = (6, 182, 212)      # cyan-500
INK = (30, 27, 75, 255)           # indigo-950
AMBER = (245, 158, 11, 255)       # amber-500


def lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    """Linearly interpolate between two RGB colors."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def diagonal_gradient(size: int) -> Image.Image:
    """Top-left to bottom-right color gradient."""
    small = 512
    gradient = Image.new("RGB", (small, small))
    pixels = gradient.load()
    for y in range(small):
        for x in range(small):
            pixels[x, y] = lerp(GRADIENT_START, GRADIENT_END, (x + y) / (2 * (small - 1)))
    return gradient.resize((size, size), Image.Resampling.BICUBIC)


def rounded_mask(width: int, height: int, radius: int) -> Image.Image:
    """Anti-aliased rounded-rectangle mask."""
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, width - 1, height - 1], radius=radius, fill=255
    )
    return mask


def _arc_points(
    cx: float,
    cy: float,
    radius: float,
    start_deg: float,
    end_deg: float,
    steps: int,
) -> list[tuple[float, float]]:
    """Sample points along a circular arc (degrees, counter-clockwise in math sense)."""
    points = []
    for index in range(steps + 1):
        angle = math.radians(start_deg + (end_deg - start_deg) * index / steps)
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def _draw_wifi(draw: ImageDraw.ImageDraw, size: int) -> None:
    """Draw white Wi-Fi arcs and the dot, centered in the upper part of the tile."""
    cx = size * 0.5
    cy = size * 0.645
    thickness = int(size * 0.062)

    # Three arcs fanning upward from the dot. In image coordinates 270° is up,
    # so the arcs span 225°..315° around the vertical axis. Each arc is a
    # filled annular sector, which stays smooth at every size.
    for radius_factor in (0.15, 0.255, 0.36):
        radius = size * radius_factor
        outer = radius + thickness / 2
        inner = radius - thickness / 2
        outer_points = _arc_points(cx, cy, outer, 225, 315, 64)
        inner_points = _arc_points(cx, cy, inner, 315, 225, 64)
        draw.polygon(outer_points + inner_points, fill=(255, 255, 255, 255))
        for angle_deg in (225, 315):
            angle = math.radians(angle_deg)
            px = cx + radius * math.cos(angle)
            py = cy + radius * math.sin(angle)
            cap = thickness / 2
            draw.ellipse(
                [px - cap, py - cap, px + cap, py + cap],
                fill=(255, 255, 255, 255),
            )

    # The Wi-Fi dot.
    dot_radius = size * 0.068
    draw.ellipse(
        [cx - dot_radius, cy - dot_radius, cx + dot_radius, cy + dot_radius],
        fill=(255, 255, 255, 255),
    )


def _draw_login_badge(draw: ImageDraw.ImageDraw, size: int) -> None:
    """Draw an amber circular badge with an arrow entering a doorway."""
    badge_radius = int(0.115 * size)
    bx = int(0.755 * size)
    by = int(0.755 * size)
    ring = badge_radius + max(4, int(0.018 * size))

    draw.ellipse(
        [bx - ring, by - ring, bx + ring, by + ring],
        fill=(255, 255, 255, 255),
    )
    draw.ellipse(
        [bx - badge_radius, by - badge_radius, bx + badge_radius, by + badge_radius],
        fill=AMBER,
    )

    line = max(4, int(0.019 * size))
    # Door frame on the right: an open-bottom bracket the arrow enters.
    door_left = bx + int(0.018 * size)
    door_right = bx + int(0.062 * size)
    door_top = by - int(0.047 * size)
    door_bottom = by + int(0.047 * size)
    draw.line(
        [(door_left, door_top), (door_right, door_top),
         (door_right, door_bottom), (door_left, door_bottom)],
        fill=INK,
        width=line,
        joint="curve",
    )

    # Arrow pointing right into the doorway.
    shaft_start = bx - int(0.062 * size)
    shaft_end = bx - int(0.008 * size)
    draw.line([(shaft_start, by), (shaft_end, by)], fill=INK, width=line)
    head = int(0.034 * size)
    draw.polygon(
        [
            (shaft_end + int(0.006 * size), by),
            (shaft_end - int(0.022 * size), by - head),
            (shaft_end - int(0.022 * size), by + head),
        ],
        fill=INK,
    )


def draw_icon(size: int = S) -> Image.Image:
    """Render the icon at the given (supersampled) size."""
    background = diagonal_gradient(size).convert("RGBA")
    tile_radius = int(size * 0.22)
    tile_mask = rounded_mask(size, size, tile_radius)
    background.putalpha(tile_mask)

    # Soft top-left highlight.
    highlight = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(highlight).ellipse(
        [int(-0.35 * size), int(-0.55 * size), int(0.95 * size), int(0.45 * size)],
        fill=(255, 255, 255, 40),
    )
    highlight = highlight.filter(ImageFilter.GaussianBlur(int(0.04 * size)))
    highlight.putalpha(ImageChops.multiply(highlight.getchannel("A"), tile_mask))
    background = Image.alpha_composite(background, highlight)

    # Subtle shadow under the Wi-Fi symbol for depth.
    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    _draw_wifi(shadow_draw, size)
    shadow = shadow.filter(ImageFilter.GaussianBlur(int(0.012 * size)))
    shadow = ImageChops.offset(shadow, 0, int(0.012 * size))
    shadow.putalpha(ImageChops.multiply(shadow.getchannel("A"), tile_mask))
    background = Image.alpha_composite(background, shadow)

    draw = ImageDraw.Draw(background)
    _draw_wifi(draw, size)
    _draw_login_badge(draw, size)

    return background.resize((FINAL_SIZE, FINAL_SIZE), Image.Resampling.LANCZOS)


def write_icns(image: Image.Image, path: Path) -> None:
    """Write an ICNS container with standard PNG-based chunk types."""
    chunks = []
    for size, chunk_type in (
        (16, b"icp4"),
        (32, b"icp5"),
        (64, b"icp6"),
        (128, b"ic07"),
        (256, b"ic08"),
        (512, b"ic09"),
        (1024, b"ic10"),
    ):
        buffer = io.BytesIO()
        image.resize((size, size), Image.Resampling.LANCZOS).save(
            buffer, format="PNG"
        )
        payload = buffer.getvalue()
        chunks.append(chunk_type + struct.pack(">I", len(payload) + 8) + payload)

    body = b"".join(chunks)
    path.write_bytes(b"icns" + struct.pack(">I", len(body) + 8) + body)


def main() -> None:
    """Generate every icon artifact."""
    ASSETS.mkdir(exist_ok=True)
    PACKAGE.mkdir(parents=True, exist_ok=True)

    icon = draw_icon()
    icon.save(ASSETS / "icon.png", optimize=True)
    icon.save(
        ASSETS / "icon.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    write_icns(icon, ASSETS / "icon.icns")
    package_icon = icon.resize(
        (PACKAGE_SIZE, PACKAGE_SIZE), Image.Resampling.LANCZOS
    )
    package_icon.save(PACKAGE / "icon.png", optimize=True)
    package_icon.save(ROOT / "packaging" / "linux" / "public-wifi-portal.png", optimize=True)

    print(f"Wrote {ASSETS / 'icon.png'}")
    print(f"Wrote {ASSETS / 'icon.ico'}")
    print(f"Wrote {ASSETS / 'icon.icns'}")
    print(f"Wrote {PACKAGE / 'icon.png'}")
    print(f"Wrote {ROOT / 'packaging' / 'linux' / 'public-wifi-portal.png'}")


if __name__ == "__main__":
    main()
