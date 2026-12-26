"""Generate polished light and dark Observatory Braille profile card SVGs.

Produces:
  - pictures/profile-card-dark.svg
  - pictures/profile-card-light.svg

Renders a ray-lit, Bayer-dithered celestial sphere with tilted orbital rings,
planet-cast ring occlusion/shadow, and subtle constellation beacons into a
high-resolution Unicode Braille (2x4 subpixel) grid using U+2800 blank cells
for pixel-exact cross-platform alignment.
"""

from __future__ import annotations

import math
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
PICTURES = ROOT / "pictures"

# Braille dot bit offsets inside a 2x4 cell:
#   (0,0)=0x01  (1,0)=0x08
#   (0,1)=0x02  (1,1)=0x10
#   (0,2)=0x04  (1,2)=0x20
#   (0,3)=0x40  (1,3)=0x80
BRAILLE_BITS = (
    (0x01, 0x08),
    (0x02, 0x10),
    (0x04, 0x20),
    (0x40, 0x80),
)

# 4x4 ordered Bayer dithering matrix normalized to [0, 1)
BAYER_4X4 = (
    (0 / 16, 8 / 16, 2 / 16, 10 / 16),
    (12 / 16, 4 / 16, 14 / 16, 6 / 16),
    (3 / 16, 11 / 16, 1 / 16, 9 / 16),
    (15 / 16, 7 / 16, 13 / 16, 5 / 16),
)

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "surface": "#161b22",
        "viewport_bg": "#0d1117",
        "border": "#30363d",
        "divider": "#21262d",
        "reticle": "#30363d",
        "glow": "#79c0ff",
        "glow_opacity": "0.08",
        "glow_warm": "#e3b341",
        "glow_warm_opacity": "0.06",
        "art_dim": "#3d444d",
        "art_main": "#8b949e",
        "art_bright": "#e6edf3",
        "accent": "#e3b341",
        "link": "#79c0ff",
        "title": "#f0f6fc",
        "muted": "#7d8590",
        "subtle": "#484f58",
        "label": "#7d8590",
        "value": "#e6edf3",
        "value_strong": "#f0f6fc",
        "sep": "#484f58",
        "dot_accent": "#e3b341",
    },
    "light": {
        "bg": "#ffffff",
        "surface": "#f6f8fa",
        "viewport_bg": "#ffffff",
        "border": "#d0d7de",
        "divider": "#d8dee4",
        "reticle": "#d0d7de",
        "glow": "#0969da",
        "glow_opacity": "0.05",
        "glow_warm": "#9a6700",
        "glow_warm_opacity": "0.04",
        "art_dim": "#adb5bd",
        "art_main": "#57606a",
        "art_bright": "#1f2328",
        "accent": "#9a6700",
        "link": "#0969da",
        "title": "#1f2328",
        "muted": "#656d76",
        "subtle": "#8c959f",
        "label": "#656d76",
        "value": "#24292f",
        "value_strong": "#1f2328",
        "sep": "#afb8c1",
        "dot_accent": "#9a6700",
    },
}


def build_observatory_braille(cols: int = 44, rows: int = 17) -> list[list[tuple[str, str]]]:
    """Rasterize a Bayer-shaded 3D celestial sphere + tilted ring system into Braille.

    Each cell is (braille_char, layer) where layer is one of:
      "dim" | "main" | "bright" | "accent" | "accent2"
    """
    w = cols * 2   # 88 subpixels wide
    h = rows * 4   # 68 subpixels tall

    # Layer priority grids: 0=empty, 1=dim, 2=main, 3=bright, 4=accent, 5=accent2
    grid = [[0] * w for _ in range(h)]

    cx = w * 0.50
    cy = h * 0.51
    # Compensate slightly wider Braille glyphs so the sphere renders as a true circle
    x_aspect = 0.88

    def set_px(ix: int, iy: int, level: int) -> None:
        if 0 <= ix < w and 0 <= iy < h and level > grid[iy][ix]:
            grid[iy][ix] = level

    def plot(x: float, y: float, level: int) -> None:
        ix = int(round(cx + (x - cx) * x_aspect))
        iy = int(round(y))
        set_px(ix, iy, level)

    def normalize(vx: float, vy: float, vz: float) -> tuple[float, float, float]:
        n = math.sqrt(vx * vx + vy * vy + vz * vz)
        return (vx / n, vy / n, vz / n)

    # Key directional light from upper-right-front (creates dramatic crescent limb)
    lx, ly, lz = normalize(0.62, -0.48, 0.62)
    # Subtle rim/fill light from lower-left back
    fx, fy, fz = normalize(-0.70, 0.55, 0.35)

    sphere_r = 18.5

    # 1. Ray-shaded celestial sphere with ordered 4x4 Bayer dithering
    for iy in range(h):
        for ix in range(w):
            # Map subpixel back into isotropic sphere coordinates
            dx = (ix - cx) / x_aspect
            dy = iy - cy
            d2 = dx * dx + dy * dy
            if d2 <= sphere_r * sphere_r:
                dz = math.sqrt(max(0.0, sphere_r * sphere_r - d2))
                nx, ny, nz = dx / sphere_r, dy / sphere_r, dz / sphere_r

                # Lambertian diffuse + soft specular highlight + atmospheric rim
                diff = max(0.0, nx * lx + ny * ly + nz * lz)
                # Specular (Blinn-Phong half vector with view=(0,0,1))
                hx, hy, hz = normalize(lx, ly, lz + 1.0)
                spec = max(0.0, nx * hx + ny * hy + nz * hz) ** 14
                rim = (1.0 - nz) ** 2.6 * max(0.0, nx * fx + ny * fy + 0.55)

                lum = 0.06 + 0.82 * (diff ** 1.15) + 0.30 * spec + 0.24 * rim
                threshold = BAYER_4X4[iy & 3][ix & 3]

                # Crisp silhouette edge on lit side, delicate outline on dark limb
                dist = math.sqrt(d2)
                if dist >= sphere_r - 0.95:
                    if diff > 0.12:
                        set_px(ix, iy, 3 if diff > 0.45 else 2)
                    elif (ix + iy) % 2 == 0:
                        set_px(ix, iy, 1)
                elif lum > 0.68 and lum > threshold + 0.10:
                    set_px(ix, iy, 3)
                elif lum > 0.34 and lum > threshold:
                    set_px(ix, iy, 2)
                elif lum > 0.14 and lum * 1.65 > threshold:
                    set_px(ix, iy, 1)

    # 2. 3D tilted orbital ring system (multi-band Saturnian / observatory rings)
    tilt_x = math.radians(69)
    tilt_z = math.radians(-18)

    def project(px: float, py: float, pz: float, rx: float, rz: float) -> tuple[float, float, float]:
        y1 = py * math.cos(rx) - pz * math.sin(rx)
        z1 = py * math.sin(rx) + pz * math.cos(rx)
        x2 = px * math.cos(rz) - y1 * math.sin(rz)
        y2 = px * math.sin(rz) + y1 * math.cos(rz)
        return x2, y2, z1

    # First carve a crisp 1px silhouette clearance where the foreground ring band
    # crosses in front of the planet, so the front ring reads cleanly in 3D space.
    for ring_r in (27.5, 29.5, 32.5, 34.5):
        for i in range(420):
            t = math.radians(i * (360.0 / 420.0))
            x2, y2, depth = project(ring_r * math.cos(t), ring_r * math.sin(t), 0.0, tilt_x, tilt_z)
            if depth > 0 and math.hypot(x2, y2) < sphere_r + 1.0:
                ix = int(round(cx + x2 * x_aspect))
                iy = int(round(cy + y2))
                for oy in (-1, 0, 1):
                    if 0 <= ix < w and 0 <= iy + oy < h:
                        grid[iy + oy][ix] = 0

    # Primary ring bands: inner delicate track, main bright ring, outer sweeping orbit
    ring_specs = [
        (26.5, tilt_x, tilt_z, "band", 1),
        (28.5, tilt_x, tilt_z, "band", 2),
        (33.0, tilt_x, tilt_z, "band", 2),
        (34.5, tilt_x, tilt_z, "band", 3),
        (41.5, tilt_x, tilt_z, "dashed", 1),
        # Counter-inclined subtle telemetry orbit
        (30.0, math.radians(74), math.radians(28), "sparse", 1),
    ]

    for ring_r, rx_off, rz_off, style, base_lvl in ring_specs:
        steps = 520
        for i in range(steps):
            if style == "dashed" and (i // 5) % 2 == 1:
                continue
            if style == "sparse" and i % 3 != 0:
                continue

            t = math.radians(i * (360.0 / steps))
            px = ring_r * math.cos(t)
            py = ring_r * math.sin(t)
            x2, y2, depth = project(px, py, 0.0, rx_off, rz_off)

            # True 3D occlusion: hide ring behind the planet sphere
            dist_center = math.hypot(x2, y2)
            if depth < 0 and dist_center < sphere_r + 0.35:
                continue

            # Cast planet shadow on the back-left portion of the rings
            in_shadow = False
            if depth < 0:
                dot_l = x2 * (-lx) + y2 * (-ly)
                if dot_l > 0:
                    perp = math.hypot(x2 + lx * dot_l, y2 + ly * dot_l)
                    if perp < sphere_r * 0.92:
                        in_shadow = True

            if in_shadow:
                if i % 3 == 0:
                    plot(cx + x2, cy + y2, 1)
                continue

            lvl = base_lvl
            if depth < -3.0:
                lvl = max(1, base_lvl - 1)
            elif depth > 6.0 and base_lvl >= 2:
                lvl = min(3, base_lvl + (1 if style == "band" and ring_r > 32 else 0))

            plot(cx + x2, cy + y2, lvl)

    # 3. Delicate starfield (carefully composed, balanced empty space)
    stars = [
        (7, 6, 2), (16, 11, 1), (27, 5, 1), (75, 7, 2), (82, 15, 1),
        (6, 54, 1), (14, 61, 2), (72, 58, 1), (80, 49, 2), (64, 9, 1),
        (22, 56, 1), (56, 62, 1), (4, 33, 1), (83, 35, 1),
    ]
    for sx, sy, slvl in stars:
        set_px(sx, sy, slvl)

    # 4. Warm golden observatory beacons cleanly placed along open ring arcs
    beacons = [
        (22, 34.5, tilt_x, tilt_z, 1.25, 4),   # primary bright beacon (right)
        (202, 34.5, tilt_x, tilt_z, 1.0, 5),   # secondary beacon (left)
        (136, 30.0, math.radians(74), math.radians(28), 0.9, 5),  # upper-left node
        (344, 41.5, tilt_x, tilt_z, 0.85, 4),  # outer orbit beacon (far right)
    ]
    for angle_deg, ring_r, rx_off, rz_off, rad, lvl in beacons:
        t = math.radians(angle_deg)
        x2, y2, _ = project(ring_r * math.cos(t), ring_r * math.sin(t), 0.0, rx_off, rz_off)
        bx, by = cx + x2, cy + y2
        for oy in (-1, 0, 1):
            for ox in (-1, 0, 1):
                if math.hypot(ox, oy) <= rad:
                    plot(bx + ox, by + oy, lvl)

    # Convert 2x4 subpixels into Braille cells
    level_names = {1: "dim", 2: "main", 3: "bright", 4: "accent", 5: "accent2"}
    matrix: list[list[tuple[str, str]]] = []
    for r in range(rows):
        row_cells: list[tuple[str, str]] = []
        for c in range(cols):
            code = 0x2800
            max_lvl = 0
            for dy in range(4):
                for dx in range(2):
                    val = grid[r * 4 + dy][c * 2 + dx]
                    if val > 0:
                        code |= BRAILLE_BITS[dy][dx]
                        if val > max_lvl:
                            max_lvl = val
            layer = level_names.get(max_lvl, "dim")
            row_cells.append((chr(code), layer))
        matrix.append(row_cells)
    return matrix


def render_braille_rows(matrix: list[list[tuple[str, str]]], center_x: float, y0: float, line_h: float) -> str:
    out: list[str] = []
    for idx, row_cells in enumerate(matrix):
        runs: list[tuple[str, str]] = []
        for ch, layer in row_cells:
            if runs and runs[-1][0] == layer:
                runs[-1] = (layer, runs[-1][1] + ch)
            else:
                runs.append((layer, ch))
        tspans = "".join(
            f'<tspan class="art-{layer}">{escape(text)}</tspan>' for layer, text in runs
        )
        out.append(
            f'  <text class="mono" x="{center_x:.1f}" y="{y0 + idx * line_h:.1f}" font-size="9.4" '
            f'text-anchor="middle" xml:space="preserve">{tspans}</text>'
        )
    return "\n".join(out)


def render_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    matrix = build_observatory_braille(cols=44, rows=17)
    braille_block = render_braille_rows(matrix, center_x=166.0, y0=48.0, line_h=10.5)

    # Viewport bounding box on the left side: x=14..318, y=14..242 (width=304, height=228)
    vx, vy, vw, vh = 14, 14, 304, 228
    # Minimal corner reticle length
    cl = 9

    info_x = 346
    val_x = 434
    right_edge = 830

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="860" height="256" viewBox="0 0 860 256" role="img" aria-label="Hanyu (whanyu1212) — Applied AI Engineer in Singapore">
  <defs>
    <radialGradient id="obs-glow-{theme_name}" cx="50%" cy="48%" r="52%">
      <stop offset="0%" stop-color="{t['glow']}" stop-opacity="{t['glow_opacity']}" />
      <stop offset="55%" stop-color="{t['glow_warm']}" stop-opacity="{t['glow_warm_opacity']}" />
      <stop offset="100%" stop-color="{t['viewport_bg']}" stop-opacity="0" />
    </radialGradient>
  </defs>
  <style>
    .mono {{ font-family: 'SF Mono', 'JetBrains Mono', ui-monospace, Menlo, Consolas, 'DejaVu Sans Mono', monospace; white-space: pre; }}
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif; }}
    .card {{ fill: {t['surface']}; stroke: {t['border']}; stroke-width: 1; }}
    .viewport {{ fill: {t['viewport_bg']}; stroke: {t['divider']}; stroke-width: 1; }}
    .reticle {{ stroke: {t['reticle']}; stroke-width: 1; fill: none; }}
    .div {{ stroke: {t['divider']}; stroke-width: 1; }}
    .art-dim {{ fill: {t['art_dim']}; }}
    .art-main {{ fill: {t['art_main']}; }}
    .art-bright {{ fill: {t['art_bright']}; }}
    .art-accent {{ fill: {t['accent']}; animation: pulseA 5.5s ease-in-out infinite; }}
    .art-accent2 {{ fill: {t['accent']}; animation: pulseB 7s ease-in-out infinite; }}
    .title {{ fill: {t['title']}; font-weight: 650; letter-spacing: -0.02em; }}
    .muted {{ fill: {t['muted']}; }}
    .subtle {{ fill: {t['subtle']}; }}
    .label {{ fill: {t['label']}; letter-spacing: 0.04em; }}
    .val {{ fill: {t['value']}; }}
    .val-strong {{ fill: {t['value_strong']}; font-weight: 600; }}
    .sep {{ fill: {t['sep']}; }}
    .link {{ fill: {t['link']}; }}
    .dot {{ fill: {t['dot_accent']}; }}
    @keyframes pulseA {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.45; }}
    }}
    @keyframes pulseB {{
      0%, 100% {{ opacity: 0.55; }}
      50% {{ opacity: 1; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .art-accent, .art-accent2 {{ animation: none; opacity: 1; }}
    }}
  </style>

  <!-- Outer Card -->
  <rect class="card" x="0.5" y="0.5" width="859" height="255" rx="12" />

  <!-- Left Observatory Instrument Viewport -->
  <rect class="viewport" x="{vx}.5" y="{vy}.5" width="{vw}" height="{vh}" rx="8" />
  <rect x="{vx + 1}" y="{vy + 1}" width="{vw - 2}" height="{vh - 2}" rx="7" fill="url(#obs-glow-{theme_name})" />

  <!-- Corner Reticle Brackets -->
  <path class="reticle" d="M {vx + 8} {vy + 8 + cl} L {vx + 8} {vy + 8} L {vx + 8 + cl} {vy + 8}" />
  <path class="reticle" d="M {vx + vw - 8 - cl} {vy + 8} L {vx + vw - 8} {vy + 8} L {vx + vw - 8} {vy + 8 + cl}" />
  <path class="reticle" d="M {vx + 8} {vy + vh - 8 - cl} L {vx + 8} {vy + vh - 8} L {vx + 8 + cl} {vy + vh - 8}" />
  <path class="reticle" d="M {vx + vw - 8 - cl} {vy + vh - 8} L {vx + vw - 8} {vy + vh - 8} L {vx + vw - 8} {vy + vh - 8 - cl}" />

  <!-- Subtle Viewport Telemetry Labels -->
  <text class="mono subtle" x="{vx + 22}" y="{vy + 20}" font-size="8.5" letter-spacing="0.8">OBS-01</text>
  <text class="mono subtle" x="{vx + vw - 22}" y="{vy + 20}" font-size="8.5" text-anchor="end" letter-spacing="0.8">UTC+8</text>

  <!-- Bayer-Dithered Orbital Braille Art -->
{braille_block}

  <text class="mono subtle" x="166" y="{vy + vh - 10}" font-size="8.5" text-anchor="middle" letter-spacing="1.1">01°21′N · 103°49′E</text>

  <!-- Right Identity & Spec Block -->
  <text class="sans title" x="{info_x}" y="47" font-size="22">Hanyu</text>
  <text class="mono muted" x="{info_x + 74}" y="46" font-size="12.5">@whanyu1212</text>
  <circle class="dot" cx="{right_edge - 73}" cy="42" r="2.5" />
  <text class="mono muted" x="{right_edge}" y="46" font-size="11.5" text-anchor="end">Singapore</text>

  <line class="div" x1="{info_x}" y1="66" x2="{right_edge}" y2="66" />

  <text class="mono label" x="{info_x}" y="99" font-size="11">ROLE</text>
  <text class="mono val-strong" x="{val_x}" y="99" font-size="13">Applied AI Engineer</text>

  <text class="mono label" x="{info_x}" y="127" font-size="11">FOCUS</text>
  <text class="mono val" x="{val_x}" y="127" font-size="13">Agent systems <tspan class="sep">·</tspan> Evals &amp; RL <tspan class="sep">·</tspan> Production AI</text>

  <text class="mono label" x="{info_x}" y="155" font-size="11">STACK</text>
  <text class="mono val" x="{val_x}" y="155" font-size="13">Python <tspan class="sep">·</tspan> TypeScript <tspan class="sep">·</tspan> Rust <tspan class="sep">·</tspan> Swift</text>

  <text class="mono label" x="{info_x}" y="183" font-size="11">NOW</text>
  <text class="mono" x="{val_x}" y="183" font-size="13"><tspan class="val-strong">Wisp</tspan> <tspan class="muted">(coding agent)</tspan> <tspan class="sep">·</tspan> <tspan class="val-strong">Unbottle</tspan> <tspan class="muted">(iOS)</tspan></text>

  <line class="div" x1="{info_x}" y1="205" x2="{right_edge}" y2="205" />

  <text class="mono link" x="{info_x}" y="229" font-size="12">↗ observatory-azure.vercel.app</text>
  <text class="mono subtle" x="{right_edge}" y="229" font-size="11" text-anchor="end">interactive portfolio</text>
</svg>
"""


def main() -> None:
    PICTURES.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        out = PICTURES / f"profile-card-{theme}.svg"
        out.write_text(render_svg(theme), encoding="utf-8")
        print(f"Wrote {out}")


if __name__ == "__main__":
    main()
