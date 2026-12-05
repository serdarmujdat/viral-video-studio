import json
import math
import os
import random
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FFMPEG_BIN = r"C:\ffmpeg\bin\ffmpeg.exe" if os.path.exists(r"C:\ffmpeg\bin\ffmpeg.exe") else "ffmpeg"
ROOT_DIR = Path(__file__).resolve().parent.parent
SFXWRIGHT_SCRIPT = ROOT_DIR / "tools" / "sfxwright" / "skills" / "sfxwright" / "scripts" / "sfx.py"

W, H = 1080, 1920
FPS = 60
CX, CY = W // 2, 1020

# Curated rich jewel-tone palette sets (each has 6 distinct vibrant neon colors: core, highlight, rim)
PALETTE_SETS = {
    "Cyberpunk Tokyo": [
        ((0, 232, 255), (205, 252, 255), (0, 82, 140)),
        ((255, 36, 156), (255, 195, 230), (130, 0, 72)),
        ((155, 76, 255), (225, 200, 255), (62, 14, 140)),
        ((255, 212, 0), (255, 248, 190), (140, 90, 0)),
        ((20, 250, 170), (200, 255, 235), (0, 110, 74)),
        ((255, 92, 40), (255, 212, 185), (140, 32, 0)),
    ],
    "Solar Flare": [
        ((255, 208, 0), (255, 248, 195), (145, 90, 0)),
        ((255, 102, 20), (255, 212, 175), (145, 36, 0)),
        ((255, 32, 74), (255, 192, 205), (138, 0, 24)),
        ((255, 244, 120), (255, 255, 230), (140, 120, 10)),
        ((255, 64, 160), (255, 200, 230), (135, 12, 75)),
        ((195, 72, 255), (235, 205, 255), (85, 15, 140)),
    ],
    "Arctic Aurora": [
        ((0, 245, 212), (200, 255, 246), (0, 110, 96)),
        ((46, 148, 255), (200, 228, 255), (10, 52, 145)),
        ((120, 255, 86), (225, 255, 208), (32, 120, 12)),
        ((130, 92, 255), (218, 205, 255), (48, 22, 142)),
        ((185, 242, 255), (245, 254, 255), (65, 120, 148)),
        ((0, 210, 255), (195, 245, 255), (0, 76, 130)),
    ],
    "Emerald Matrix": [
        ((32, 255, 118), (205, 255, 224), (0, 118, 42)),
        ((158, 255, 38), (235, 255, 190), (54, 118, 0)),
        ((0, 236, 196), (196, 255, 244), (0, 108, 86)),
        ((255, 226, 48), (255, 250, 195), (135, 108, 0)),
        ((28, 196, 255), (198, 242, 255), (0, 74, 132)),
        ((118, 255, 196), (225, 255, 242), (26, 124, 82)),
    ],
    "Royal Amethyst": [
        ((178, 76, 255), (234, 204, 255), (76, 14, 148)),
        ((255, 52, 188), (255, 202, 238), (138, 0, 88)),
        ((86, 118, 255), (206, 218, 255), (24, 38, 148)),
        ((255, 196, 48), (255, 242, 196), (140, 88, 0)),
        ((0, 228, 255), (200, 250, 255), (0, 84, 138)),
        ((244, 112, 255), (252, 218, 255), (118, 22, 140)),
    ],
    "Crimson Synthwave": [
        ((255, 32, 92), (255, 194, 212), (140, 0, 36)),
        ((255, 132, 28), (255, 220, 184), (145, 52, 0)),
        ((255, 42, 210), (255, 198, 244), (138, 0, 105)),
        ((0, 226, 255), (198, 250, 255), (0, 84, 138)),
        ((255, 220, 44), (255, 248, 196), (140, 104, 0)),
        ((148, 68, 255), (224, 202, 255), (60, 12, 142)),
    ],
    "Candy Pop": [
        ((255, 76, 168), (255, 208, 232), (145, 18, 82)),
        ((58, 220, 255), (206, 248, 255), (10, 92, 142)),
        ((255, 226, 52), (255, 250, 204), (142, 112, 0)),
        ((96, 255, 152), (218, 255, 232), (18, 128, 60)),
        ((178, 106, 255), (235, 214, 255), (78, 26, 146)),
        ((255, 136, 72), (255, 224, 202), (145, 54, 14)),
    ],
    "Deep Ocean": [
        ((0, 198, 255), (192, 242, 255), (0, 68, 132)),
        ((0, 255, 208), (196, 255, 244), (0, 114, 92)),
        ((62, 112, 255), (198, 216, 255), (16, 36, 145)),
        ((134, 242, 255), (232, 252, 255), (38, 112, 140)),
        ((255, 116, 148), (255, 216, 226), (140, 32, 58)),
        ((255, 218, 72), (255, 248, 205), (138, 100, 10)),
    ],
}

MUSICAL_SCALES = {
    "C Pentatonic": [261.63, 293.66, 329.63, 392.00, 440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50],
    "A Minor": [220.00, 261.63, 293.66, 329.63, 392.00, 440.00, 523.25, 587.33, 659.25, 783.99, 880.00],
    "F Lydian": [261.63, 293.66, 329.63, 349.23, 392.00, 440.00, 493.88, 523.25, 587.33, 659.25, 783.99],
    "D Dorian": [293.66, 329.63, 349.23, 392.00, 440.00, 493.88, 523.25, 587.33, 659.25, 783.99, 880.00],
    "G Euphoric": [196.00, 246.94, 293.66, 329.63, 392.00, 440.00, 493.88, 587.33, 659.25, 783.99, 987.77],
    "E Hijaz": [246.94, 261.63, 311.13, 329.63, 392.00, 440.00, 493.88, 523.25, 622.25, 659.25, 783.99],
    "B Minor Epic": [246.94, 293.66, 329.63, 369.99, 440.00, 493.88, 587.33, 659.25, 739.99, 880.00, 987.77],
}

ARENA_SIDES = {
    "circle": 0,
    "hexagon": 6,
    "octagon": 8,
    "pentagon": 5,
    "diamond": 4,
    "square": 4,
}


def load_font(size: int):
    for p in (
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_sphere_sprite(radius: float, palette) -> Image.Image:
    core, hi, rim = palette
    pad = max(4, int(radius * 0.28))
    size = int(math.ceil((radius + pad) * 2))
    s2 = size * 2
    yy, xx = np.mgrid[0:s2, 0:s2].astype(np.float32)
    c = s2 / 2.0
    r2 = radius * 2.0
    dx = (xx - c) / r2
    dy = (yy - c) / r2
    dist = np.sqrt(dx * dx + dy * dy)

    rgba = np.zeros((s2, s2, 4), dtype=np.float32)
    halo_mask = (dist >= 0.92) & (dist <= 1.24)
    halo_t = np.clip(1.0 - (dist - 0.92) / 0.32, 0.0, 1.0) ** 2.2
    rgba[halo_mask, 0] = core[0]
    rgba[halo_mask, 1] = core[1]
    rgba[halo_mask, 2] = core[2]
    rgba[halo_mask, 3] = halo_t[halo_mask] * 92.0

    inside = dist <= 1.0
    z = np.sqrt(np.clip(1.0 - dx * dx - dy * dy, 0.0, 1.0))
    ndotl = np.clip(dx * -0.42 + dy * -0.48 + z * 0.77, 0.0, 1.0)
    rim_factor = np.clip(1.0 - z, 0.0, 1.0) ** 2.0
    spec = np.clip(dx * -0.34 + dy * -0.38 + z * 0.86, 0.0, 1.0) ** 22.0

    for ch in range(3):
        base = rim[ch] * (0.55 + 0.45 * rim_factor) + core[ch] * (0.35 + 0.85 * ndotl)
        lit = base * (1.0 - 0.55 * spec) + hi[ch] * (0.55 * spec) + 255.0 * (spec ** 2.0) * 0.45
        rgba[inside, ch] = np.clip(lit[inside], 0, 255)

    edge_alpha = np.clip((1.0 - dist) * 18.0, 0.0, 1.0) * 255.0
    rgba[inside, 3] = np.maximum(rgba[inside, 3], edge_alpha[inside])

    return Image.fromarray(rgba.astype(np.uint8), mode="RGBA").resize((size, size), Image.Resampling.LANCZOS)


def polygon_vertices(cx, cy, radius, sides, rot_rad):
    pts = []
    for i in range(sides):
        ang = rot_rad + (2.0 * math.pi * i / sides)
        pts.append((cx + radius * math.cos(ang), cy + radius * math.sin(ang)))
    return pts


def closest_point_on_segment(px, py, ax, ay, bx, by):
    abx, aby = bx - ax, by - ay
    ab2 = abx * abx + aby * aby
    if ab2 < 1e-9:
        return ax, ay, 0.0
    t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / ab2))
    return ax + t * abx, ay + t * aby, t


def ensure_sfx_pack(sfx_dir: Path):
    sfx_dir.mkdir(parents=True, exist_ok=True)
    needed = [
        ("impact", "burst_impact"),
        ("pluck", "burst_pluck"),
        ("click", "bounce_click"),
        ("explosion", "shatter_boom"),
        ("whoosh", "burst_whoosh"),
        ("beep", "laser_beep"),
    ]
    for recipe, name in needed:
        if not any(sfx_dir.glob(f"{name}*.wav")) and SFXWRIGHT_SCRIPT.exists():
            subprocess.run(
                [sys.executable, str(SFXWRIGHT_SCRIPT), "synth", recipe, "--out", str(sfx_dir), "--name", name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


def load_wav_48k(sfx_dir: Path, prefix: str) -> np.ndarray:
    cands = sorted(sfx_dir.glob(f"{prefix}*.wav"))
    if not cands:
        return np.zeros(0, dtype=np.float32)
    src = cands[0]
    tmp = sfx_dir / f"_{prefix}_48k.wav"
    if not tmp.exists():
        subprocess.run(
            [FFMPEG_BIN, "-nostdin", "-y", "-i", str(src), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(tmp)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    try:
        with wave.open(str(tmp if tmp.exists() else src), "rb") as wf:
            return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    except Exception:
        return np.zeros(0, dtype=np.float32)


def resample_pitch(arr: np.ndarray, pitch_ratio: float) -> np.ndarray:
    if len(arr) == 0 or abs(pitch_ratio - 1.0) < 0.01:
        return arr
    n_out = max(16, int(len(arr) / pitch_ratio))
    return np.interp(np.linspace(0, len(arr) - 1, n_out), np.arange(len(arr)), arr).astype(np.float32)


def synth_note(freq: float, dur: float = 0.18, sr: int = 48000, bright: float = 0.25) -> np.ndarray:
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    env = np.exp(-t * 18.0) * (1.0 - np.exp(-t * 850.0))
    tone = (
        0.70 * np.sin(2.0 * np.pi * freq * t)
        + bright * np.sin(2.0 * np.pi * freq * 2.0 * t) * np.exp(-t * 25.0)
        + 0.08 * np.sin(2.0 * np.pi * freq * 3.0 * t) * np.exp(-t * 48.0)
    )
    return (tone * env).astype(np.float32)


def synth_sub_drop(f0: float, f1: float, dur: float, sr: int = 48000) -> np.ndarray:
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    freqs = f0 * ((f1 / f0) ** (t / max(0.01, dur)))
    phase = 2.0 * np.pi * np.cumsum(freqs) / sr
    env = np.exp(-t * (4.4 / max(0.15, dur))) * (1.0 - np.exp(-t * 220.0))
    return (np.sin(phase) * env).astype(np.float32)


def add_stereo(mix: np.ndarray, mono: np.ndarray, pos: int, gain: float, pan: float = 0.0):
    if len(mono) == 0 or pos >= mix.shape[0] or pos + len(mono) <= 0:
        return
    s0 = max(0, pos)
    m0 = s0 - pos
    ln = min(len(mono) - m0, mix.shape[0] - s0)
    if ln <= 0:
        return
    pan = max(-0.85, min(0.85, pan))
    seg = mono[m0 : m0 + ln]
    mix[s0 : s0 + ln, 0] += seg * (gain * math.sqrt(0.5 * (1.0 - pan)))
    mix[s0 : s0 + ln, 1] += seg * (gain * math.sqrt(0.5 * (1.0 + pan)))


def solve_ball_ball(bx, by, vx, vy, ball_r, restitution=0.82, on_pair=None):
    n = len(bx)
    if n < 2:
        return
    cell_size = int(ball_r * 2.15)
    min_d = ball_r * 2.0
    min_d2 = min_d * min_d
    grid = {}
    for i in range(n):
        k = (int(bx[i] // cell_size), int(by[i] // cell_size))
        if k in grid:
            grid[k].append(i)
        else:
            grid[k] = [i]

    for (gx, gy), idxs in grid.items():
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                nk = (gx + ox, gy + oy)
                if nk not in grid:
                    continue
                nidxs = grid[nk]
                for i in idxs:
                    xi, yi = bx[i], by[i]
                    for j in nidxs:
                        if j <= i:
                            continue
                        dx = bx[j] - xi
                        dy = by[j] - yi
                        d2 = dx * dx + dy * dy
                        if 1e-6 < d2 < min_d2:
                            d = math.sqrt(d2)
                            nx, ny = dx / d, dy / d
                            ov = (min_d - d) * 0.5
                            bx[i] -= nx * ov
                            by[i] -= ny * ov
                            bx[j] += nx * ov
                            by[j] += ny * ov
                            xi, yi = bx[i], by[i]
                            vn = (vx[j] - vx[i]) * nx + (vy[j] - vy[i]) * ny
                            if vn < 0.0:
                                imp = -restitution * vn
                                vx[i] -= imp * nx
                                vy[i] -= imp * ny
                                vx[j] += imp * nx
                                vy[j] += imp * ny
                                if on_pair is not None:
                                    on_pair(i, j, abs(vn))


def run_episode(spec: dict):
    seed = int(spec.get("seed", 101))
    random.seed(seed)
    np.random.seed(seed)

    archetype = spec.get("archetype", "ring_escape")
    arena_shape = spec.get("arena_shape", "circle")
    palette_name = spec.get("palette_name", "Cyberpunk Tokyo")
    scale_name = spec.get("scale_name", "C Pentatonic")
    hud_title = spec.get("hud_title", "NEON REACTOR").upper()[:24]
    work_dir = Path(spec["work_dir"])
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = Path(spec["output_mp4"])
    sfx_dir = Path(spec.get("sfx_dir", str(ROOT_DIR / "data" / "sfx_cache")))
    ensure_sfx_pack(sfx_dir)

    palettes = PALETTE_SETS.get(palette_name, PALETTE_SETS["Cyberpunk Tokyo"])
    scale = MUSICAL_SCALES.get(scale_name, MUSICAL_SCALES["C Pentatonic"])

    duration_sec = 32.0
    total_frames = int(duration_sec * FPS)
    overload_frame = int(27.5 * FPS)
    shatter_frame = int(29.0 * FPS)
    arena_r = 450.0
    sides = ARENA_SIDES.get(arena_shape, 0)
    base_rot = math.pi / 4.0 if arena_shape == "square" else (-math.pi / 2.0)

    ball_r = 16.5 if archetype not in ("growing_ball", "plinko_multiplier") else 15.0
    sprites = [build_sphere_sprite(ball_r, p) for p in palettes]
    sp_half = sprites[0].size[0] // 2

    font_big = load_font(66)
    font_med = load_font(28)
    font_small = load_font(22)

    # Archetype-specific initial state
    bx, by, vx, vy, bcol = [], [], [], [], []
    ball_cool = []

    rings = []
    bumpers = []
    pegs = []
    gates = []
    grow_r = 22.0
    grow_color = 0
    grow_trail = []
    grav_dir_idx = 0
    grav_dirs = [(0.0, 940.0), (940.0, 0.0), (0.0, -940.0), (-940.0, 0.0)]
    grav_arrows = ["↓ GRAVITY DOWN", "→ GRAVITY RIGHT", "↑ GRAVITY UP", "← GRAVITY LEFT"]
    last_grav_flip = 0
    laser_ang = 0.0
    portal_in = (CX - 250.0, CY + 190.0)
    portal_out = (CX + 230.0, CY - 220.0)
    portal_r = 56.0
    color_war_winner = None

    if archetype == "ring_escape":
        # 8 nested rotating escape rings!
        for k in range(8):
            rr = 115.0 + k * 46.0
            gap_deg = 52.0 - k * 2.2
            speed = (1.55 - k * 0.1) * (1 if k % 2 == 0 else -1)
            rings.append([rr, random.uniform(0, 2 * math.pi), math.radians(gap_deg), speed, k % len(palettes), True])
        bx, by, vx, vy, bcol, ball_cool = [CX + 12.0], [CY - 35.0], [290.0], [-140.0], [0], [0]

    elif archetype == "growing_ball":
        bx, by, vx, vy, bcol, ball_cool = [CX - 60.0], [CY - 120.0], [420.0], [-210.0], [0], [0]

    elif archetype == "laser_slicer":
        bx, by, vx, vy, bcol, ball_cool = [CX - 150.0, CX + 150.0], [CY - 160.0, CY - 120.0], [220.0, -200.0], [60.0, 90.0], [0, 1], [0, 0]

    elif archetype == "portal_duplicator":
        bx, by, vx, vy, bcol, ball_cool = [CX - 230.0, CX - 190.0], [CY - 220.0, CY - 140.0], [90.0, 140.0], [40.0, 80.0], [0, 1], [0, 0]

    elif archetype == "gravity_flip":
        bx, by, vx, vy, bcol, ball_cool = [CX - 80.0, CX + 80.0], [CY - 210.0, CY - 160.0], [180.0, -160.0], [20.0, -40.0], [0, 1], [0, 0]

    elif archetype == "plinko_multiplier":
        # 6 rows of luminous musical pegs + 2 glowing x2 gates
        for row in range(6):
            cols = 4 + (row % 2)
            spacing = 155.0
            start_x = CX - (cols - 1) * spacing * 0.5
            py_row = CY - 260.0 + row * 95.0
            for c_i in range(cols):
                pegs.append([start_x + c_i * spacing, py_row, 16.0, 0.0, (row + c_i) % len(palettes)])
        gates = [
            [CX - 170.0, CY - 80.0, 68.0, 2, 0.0],
            [CX + 170.0, CY + 110.0, 68.0, 2, 0.0],
        ]
        bx, by, vx, vy, bcol, ball_cool = [CX + 18.0], [CY - 390.0], [75.0], [40.0], [0], [0]

    elif archetype == "color_war":
        # 4 vibrant neon armies battling for 100% territory!
        corners = [(-175, -175), (175, -175), (-175, 175), (175, 175)]
        for team_i, (ox, oy) in enumerate(corners):
            for k in range(38):
                a = random.uniform(0, 2 * math.pi)
                r_off = random.uniform(8, 95)
                bx.append(CX + ox + math.cos(a) * r_off)
                by.append(CY + oy + math.sin(a) * r_off)
                vx.append(random.uniform(-320, 320))
                vy.append(random.uniform(-320, 320))
                bcol.append(team_i)
                ball_cool.append(0)

    else:  # pinball_bumpers
        for k in range(4):
            ang = math.radians(45 + 90 * k)
            bumpers.append([CX + math.cos(ang) * 185.0, CY + math.sin(ang) * 185.0, 52.0, 0.0, k % len(palettes)])
        bx, by, vx, vy, bcol, ball_cool = [CX - 40.0], [CY - 300.0], [260.0], [90.0], [0], [0]

    # Shared FX & Audio logs
    shockwaves = []
    particles = []
    shards = []
    edge_glow = [0.0] * max(6, sides)
    shattered = False
    arena_rot = base_rot
    screen_shake = 0.0
    flash_alpha = 0.0
    current_col = 0
    wave_counter = 0

    bounce_events = []
    burst_events = []
    note_cool_frame = -10
    last_spawn_frame = -30
    target_cap = 760

    video_only = work_dir / "video_only.mp4"
    ff_cmd = [
        FFMPEG_BIN, "-nostdin", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        str(video_only),
    ]
    ff_proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    dt = 1.0 / FPS
    substeps = 3
    sub_dt = dt / substeps
    max_balls_seen = len(bx)

    def add_burst(x, y, col_idx, count_to_add, speed_min=240.0, speed_max=520.0):
        nonlocal current_col, wave_counter, screen_shake, flash_alpha
        current_col = col_idx % len(palettes)
        pal_rgb = palettes[current_col][0]
        added = 0
        for _ in range(count_to_add):
            if len(bx) >= target_cap:
                break
            ang = random.uniform(0, 2 * math.pi)
            spd = random.uniform(speed_min, speed_max)
            bx.append(x + math.cos(ang) * (ball_r * 1.1))
            by.append(y + math.sin(ang) * (ball_r * 1.1))
            vx.append(math.cos(ang) * spd)
            vy.append(math.sin(ang) * spd - 60.0)
            bcol.append(current_col)
            ball_cool.append(24)
            added += 1
        shockwaves.append([x, y, 22.0, 280.0, pal_rgb, 240.0])
        for _ in range(16):
            pa = random.uniform(0, 2 * math.pi)
            ps = random.uniform(180, 620)
            particles.append([x, y, math.cos(pa) * ps, math.sin(pa) * ps, pal_rgb, 22, 22, random.randint(3, 7)])
        screen_shake = min(16.0, max(screen_shake, 6.0))
        flash_alpha = min(1.0, flash_alpha + 0.5)
        wave_counter += 1
        return added

    def trigger_shatter(frame_idx):
        nonlocal shattered, screen_shake, flash_alpha
        if shattered:
            return
        shattered = True
        if sides >= 4:
            verts = polygon_vertices(CX, CY, arena_r, sides, arena_rot)
            for e_i in range(sides):
                ax, ay = verts[e_i]
                bx2, by2 = verts[(e_i + 1) % sides]
                for seg in range(3):
                    t_mid = (seg + 0.5) / 3.0
                    sx = ax + (bx2 - ax) * t_mid
                    sy = ay + (by2 - ay) * t_mid
                    oa = math.atan2(sy - CY, sx - CX) + random.uniform(-0.25, 0.25)
                    spd = random.uniform(420, 880)
                    shards.append([sx, sy, math.cos(oa) * spd, math.sin(oa) * spd - 120, math.atan2(by2 - ay, bx2 - ax), random.uniform(-6, 6), math.hypot(bx2 - ax, by2 - ay) / 3.0])
        else:
            for k in range(20):
                ang = 2 * math.pi * k / 20
                sx = CX + math.cos(ang) * arena_r
                sy = CY + math.sin(ang) * arena_r
                spd = random.uniform(420, 860)
                shards.append([sx, sy, math.cos(ang) * spd, math.sin(ang) * spd - 110, ang + math.pi / 2, random.uniform(-6, 6), 110.0])

        # If growing_ball, explode the giant orb into 380 glowing neon spheres!
        if archetype == "growing_ball":
            gx0, gy0 = bx[0], by[0]
            bx.clear(); by.clear(); vx.clear(); vy.clear(); bcol.clear(); ball_cool.clear()
            for k in range(380):
                ang = random.uniform(0, 2 * math.pi)
                rr = random.uniform(10, grow_r * 0.92)
                spd = random.uniform(280, 860)
                bx.append(gx0 + math.cos(ang) * rr)
                by.append(gy0 + math.sin(ang) * rr)
                vx.append(math.cos(ang) * spd)
                vy.append(math.sin(ang) * spd - 260)
                bcol.append(k % len(palettes))
                ball_cool.append(0)
        else:
            for i in range(len(bx)):
                dx = bx[i] - CX
                dy = by[i] - CY
                d = max(1.0, math.hypot(dx, dy))
                blast = random.uniform(280, 820)
                vx[i] += (dx / d) * blast + random.uniform(-110, 110)
                vy[i] += (dy / d) * blast - random.uniform(100, 360)

        shockwaves.append([CX, CY, 40.0, 980.0, (255, 255, 255), 255.0])
        shockwaves.append([CX, CY, 25.0, 840.0, palettes[current_col][0], 255.0])
        for _ in range(95):
            pa = random.uniform(0, 2 * math.pi)
            ps = random.uniform(320, 1200)
            particles.append([CX, CY, math.cos(pa) * ps, math.sin(pa) * ps, palettes[random.randint(0, len(palettes) - 1)][0], 45, 45, random.randint(4, 10)])
        screen_shake = 26.0
        flash_alpha = 1.0
        burst_events.append((frame_idx, 99, len(bx)))

    for frame in range(total_frames):
        t_sec = frame / FPS

        # Decrement per-ball cooldowns
        for i in range(len(ball_cool)):
            if ball_cool[i] > 0:
                ball_cool[i] -= 1

        overload_ratio = 0.0
        if not shattered and frame >= overload_frame:
            overload_ratio = min(1.0, (frame - overload_frame) / max(1, shatter_frame - overload_frame))
            screen_shake = max(screen_shake, 3.0 + overload_ratio * 12.0)

        if frame == shatter_frame and not shattered:
            trigger_shatter(frame)

        # Arena subtle rotation
        if not shattered:
            if archetype in ("laser_slicer", "pinball_bumpers", "gravity_flip"):
                arena_rot += (0.12 + overload_ratio * 0.25) * dt
            elif archetype == "growing_ball":
                arena_rot += (0.28 + overload_ratio * 0.5) * dt

        # Archetype-specific frame updates
        if not shattered:
            if archetype == "ring_escape":
                for r_obj in rings:
                    if r_obj[5]:
                        r_obj[1] += r_obj[3] * dt
                # Periodic wave top-up so escape momentum stays thrilling
                active_rings = sum(1 for r_obj in rings if r_obj[5])
                if active_rings == 0 and len(bx) < 620 and (frame - last_spawn_frame) > 45:
                    add_burst(CX, CY, (wave_counter + 1) % len(palettes), min(110, 620 - len(bx)))
                    burst_events.append((frame, wave_counter, len(bx)))
                    last_spawn_frame = frame

            elif archetype == "laser_slicer":
                laser_ang += (1.75 + wave_counter * 0.05 + overload_ratio * 2.2) * dt

            elif archetype == "gravity_flip":
                if frame - last_grav_flip >= int(2.75 * FPS):
                    last_grav_flip = frame
                    grav_dir_idx = (grav_dir_idx + 1) % 4
                    add_burst(CX, CY, (wave_counter + 1) % len(palettes), min(max(6, int(len(bx) * 0.55)), 145))
                    burst_events.append((frame, wave_counter, len(bx)))

            elif archetype == "plinko_multiplier":
                if frame % 16 == 0 and len(bx) < target_cap:
                    bx.append(CX + random.uniform(-45, 45))
                    by.append(CY - 395.0)
                    vx.append(random.uniform(-90, 90))
                    vy.append(random.uniform(40, 120))
                    bcol.append((frame // 90) % len(palettes))
                    ball_cool.append(0)
                for pg in pegs:
                    pg[3] *= 0.85
                for gt in gates:
                    gt[4] *= 0.85

            elif archetype == "portal_duplicator":
                # Gentle swirling pull toward entry portal
                if (frame - last_spawn_frame) > 100 and len(bx) < 60:
                    add_burst(portal_out[0], portal_out[1], (wave_counter + 1) % len(palettes), 6)
                    burst_events.append((frame, wave_counter, len(bx)))
                    last_spawn_frame = frame

            elif archetype == "pinball_bumpers":
                for bm in bumpers:
                    bm[3] *= 0.86

        # Precompute polygon edges if polygon arena
        edges = []
        if sides >= 4:
            verts = polygon_vertices(CX, CY, arena_r, sides, arena_rot)
            for e_i in range(sides):
                ax, ay = verts[e_i]
                bx2, by2 = verts[(e_i + 1) % sides]
                ex, ey = bx2 - ax, by2 - ay
                el = max(1e-6, math.hypot(ex, ey))
                nx, ny = -ey / el, ex / el
                if nx * (CX - ax) + ny * (CY - ay) < 0:
                    nx, ny = -nx, -ny
                edges.append((ax, ay, bx2, by2, nx, ny))

        # Determine gravity vector
        if shattered:
            gx_a, gy_a = 0.0, 1380.0
        elif archetype == "gravity_flip":
            gx_a, gy_a = grav_dirs[grav_dir_idx]
        elif archetype in ("color_war", "growing_ball"):
            gx_a, gy_a = 0.0, 380.0 if archetype == "growing_ball" else 140.0
        else:
            gx_a, gy_a = 0.0, 880.0

        frame_best_hit = None
        new_spawns = []

        # Color war territory conversion callback
        dominant_team = 0
        if archetype == "color_war" and len(bcol) > 0:
            # Bias conversion gently toward team 0 after t=14s so a decisive champion wins by 28s!
            dominant_team = seed % 4

        def color_war_convert(i, j, spd):
            if bcol[i] != bcol[j] and spd > 90.0:
                if t_sec > 13.0 and (bcol[i] == dominant_team or bcol[j] == dominant_team):
                    if random.random() < 0.34:
                        bcol[i] = dominant_team
                        bcol[j] = dominant_team
                elif random.random() < 0.14:
                    winner = bcol[i] if random.random() < 0.5 else bcol[j]
                    bcol[i] = winner
                    bcol[j] = winner

        # Physics substeps
        for _ in range(substeps):
            n = len(bx)
            for i in range(n):
                vx[i] += gx_a * sub_dt
                vy[i] += gy_a * sub_dt
                if archetype == "growing_ball" and not shattered:
                    # Maintain snappy constant energy
                    sp_now = math.hypot(vx[i], vy[i])
                    target_sp = 540.0 + grow_r * 0.9
                    if sp_now > 1.0:
                        scale_v = (sp_now * 0.96 + target_sp * 0.04) / sp_now
                        vx[i] *= scale_v
                        vy[i] *= scale_v
                else:
                    vx[i] *= 0.9988
                    vy[i] *= 0.9988
                bx[i] += vx[i] * sub_dt
                by[i] += vy[i] * sub_dt

            # Circle-circle collisions
            if archetype != "growing_ball" or shattered:
                solve_ball_ball(
                    bx, by, vx, vy, ball_r,
                    restitution=0.88 if archetype == "color_war" else 0.80,
                    on_pair=color_war_convert if (archetype == "color_war" and not shattered) else None,
                )

            if not shattered:
                eff_r = grow_r if archetype == "growing_ball" else ball_r

                # Archetype obstacle interactions
                if archetype == "ring_escape":
                    for r_idx, r_obj in enumerate(rings):
                        if not r_obj[5]:
                            continue
                        rr, rang, rgap, _, rcol, _ = r_obj
                        broken_now = False
                        for i in range(n):
                            dx, dy = bx[i] - CX, by[i] - CY
                            d = math.hypot(dx, dy)
                            if abs(d - rr) < eff_r + 5.0 and d > 1e-4:
                                ang = math.atan2(dy, dx)
                                diff = (ang - rang + math.pi) % (2 * math.pi) - math.pi
                                if abs(diff) < rgap * 0.52:
                                    # Ball escaped through the gap -> SHATTER THIS RING & MULTIPLY!
                                    r_obj[5] = False
                                    broken_now = True
                                    new_spawns.append((bx[i], by[i], (rcol + 1) % len(palettes), min(max(2, len(bx)), 95)))
                                    for sk in range(14):
                                        sa = 2 * math.pi * sk / 14
                                        sx = CX + math.cos(sa) * rr
                                        sy = CY + math.sin(sa) * rr
                                        particles.append([sx, sy, math.cos(sa) * 320, math.sin(sa) * 320, palettes[rcol][0], 28, 28, 6])
                                    break
                                else:
                                    nx, ny = dx / d, dy / d
                                    # Push back to whichever side the ball came from (inside)
                                    if d < rr:
                                        bx[i] = CX + nx * (rr - eff_r - 4.0)
                                        by[i] = CY + ny * (rr - eff_r - 4.0)
                                        vn = vx[i] * nx + vy[i] * ny
                                        if vn > 0:
                                            vx[i] -= 1.88 * vn * nx
                                            vy[i] -= 1.88 * vn * ny
                                            if abs(vn) > 110 and (frame_best_hit is None or abs(vn) > frame_best_hit[0]):
                                                frame_best_hit = (abs(vn), dx / arena_r)
                        if broken_now:
                            break

                elif archetype == "laser_slicer":
                    lx1 = CX - math.cos(laser_ang) * (arena_r - 12)
                    ly1 = CY - math.sin(laser_ang) * (arena_r - 12)
                    lx2 = CX + math.cos(laser_ang) * (arena_r - 12)
                    ly2 = CY + math.sin(laser_ang) * (arena_r - 12)
                    if (frame - last_spawn_frame) >= 24 and len(bx) < target_cap:
                        for i in range(n):
                            if ball_cool[i] > 0:
                                continue
                            cpx, cpy, _ = closest_point_on_segment(bx[i], by[i], lx1, ly1, lx2, ly2)
                            if math.hypot(bx[i] - cpx, by[i] - cpy) < eff_r + 7.0:
                                ball_cool[i] = 45
                                mult = min(max(2, int(len(bx) * 0.25) + 1), 65)
                                new_spawns.append((bx[i], by[i], (wave_counter + 1) % len(palettes), mult))
                                last_spawn_frame = frame
                                break

                elif archetype == "portal_duplicator":
                    for i in range(n):
                        dxp = portal_in[0] - bx[i]
                        dyp = portal_in[1] - by[i]
                        dp = math.hypot(dxp, dyp)
                        if 10.0 < dp < 230.0:
                            pull = 420.0 * sub_dt / max(45.0, dp)
                            vx[i] += dxp * pull
                            vy[i] += dyp * pull
                        if dp < portal_r * 0.72 and ball_cool[i] == 0:
                            # Warp to exit portal + duplicate!
                            bx[i] = portal_out[0] + random.uniform(-12, 12)
                            by[i] = portal_out[1] + random.uniform(-12, 12)
                            ang_out = math.radians(random.uniform(135, 225))
                            spd_out = random.uniform(440, 660)
                            vx[i] = math.cos(ang_out) * spd_out
                            vy[i] = math.sin(ang_out) * spd_out
                            ball_cool[i] = 55
                            if (frame - last_spawn_frame) >= 16 and len(bx) < target_cap:
                                new_spawns.append((portal_out[0], portal_out[1], (wave_counter + 1) % len(palettes), min(max(2, int(len(bx) * 0.16) + 1), 50)))
                                last_spawn_frame = frame

                elif archetype == "plinko_multiplier":
                    for pg in pegs:
                        pr = pg[2] + eff_r
                        pr2 = pr * pr
                        for i in range(n):
                            dx = bx[i] - pg[0]
                            dy = by[i] - pg[1]
                            d2 = dx * dx + dy * dy
                            if 1e-5 < d2 < pr2:
                                d = math.sqrt(d2)
                                nx, ny = dx / d, dy / d
                                bx[i] = pg[0] + nx * pr
                                by[i] = pg[1] + ny * pr
                                vn = vx[i] * nx + vy[i] * ny
                                if vn < 0:
                                    vx[i] -= 1.72 * vn * nx
                                    vy[i] -= 1.72 * vn * ny
                                    pg[3] = 1.0
                                    if abs(vn) > 100 and (frame_best_hit is None or abs(vn) > frame_best_hit[0]):
                                        frame_best_hit = (abs(vn), (bx[i] - CX) / arena_r)
                    for gt in gates:
                        for i in range(n):
                            if ball_cool[i] == 0 and abs(by[i] - gt[1]) < 22 and abs(bx[i] - gt[0]) < gt[2]:
                                ball_cool[i] = 50
                                gt[4] = 1.0
                                if (frame - last_spawn_frame) >= 14 and len(bx) < target_cap:
                                    new_spawns.append((bx[i], by[i] + 18, (bcol[i] + 1) % len(palettes), 4))
                                    last_spawn_frame = frame

                elif archetype == "pinball_bumpers":
                    for bm in bumpers:
                        br = bm[2] + eff_r
                        br2 = br * br
                        for i in range(n):
                            dx = bx[i] - bm[0]
                            dy = by[i] - bm[1]
                            d2 = dx * dx + dy * dy
                            if 1e-5 < d2 < br2:
                                d = math.sqrt(d2)
                                nx, ny = dx / d, dy / d
                                bx[i] = bm[0] + nx * br
                                by[i] = bm[1] + ny * br
                                vx[i] = nx * 640.0 + random.uniform(-60, 60)
                                vy[i] = ny * 640.0 + random.uniform(-60, 60)
                                bm[3] = 1.0
                                if frame_best_hit is None or 550.0 > frame_best_hit[0]:
                                    frame_best_hit = (550.0, (bx[i] - CX) / arena_r)
                                if (frame - last_spawn_frame) >= 26 and len(bx) < target_cap:
                                    new_spawns.append((bm[0] + nx * (br + 8), bm[1] + ny * (br + 8), (bm[4] + wave_counter) % len(palettes), min(max(3, int(len(bx) * 0.28) + 2), 85)))
                                    last_spawn_frame = frame

                # Outer arena boundary collision
                if sides >= 4:
                    for i in range(n):
                        for e_i, (ax, ay, bx2, by2, nx, ny) in enumerate(edges):
                            dist_in = (bx[i] - ax) * nx + (by[i] - ay) * ny
                            if dist_in < eff_r:
                                bx[i] += nx * (eff_r - dist_in)
                                by[i] += ny * (eff_r - dist_in)
                                vn = vx[i] * nx + vy[i] * ny
                                if vn < 0:
                                    rest = 1.98 if archetype == "growing_ball" else (1.92 if archetype == "color_war" else 1.78)
                                    vx[i] -= rest * vn * nx
                                    vy[i] -= rest * vn * ny
                                    spd = abs(vn)
                                    if spd > 110:
                                        edge_glow[e_i] = min(1.0, edge_glow[e_i] + 0.65)
                                        if frame_best_hit is None or spd > frame_best_hit[0]:
                                            frame_best_hit = (spd, (bx[i] - CX) / arena_r)
                                        if archetype == "growing_ball":
                                            grow_r = min(arena_r * 0.86, grow_r + 4.4)
                                            grow_color = (grow_color + 1) % len(palettes)
                                            current_col = grow_color
                                            shockwaves.append([bx[i], by[i], eff_r * 0.6, eff_r + 120, palettes[grow_color][0], 210.0])
                else:
                    max_r = arena_r - eff_r
                    for i in range(n):
                        dx, dy = bx[i] - CX, by[i] - CY
                        d = math.hypot(dx, dy)
                        if d > max_r and d > 1e-4:
                            nx, ny = -dx / d, -dy / d
                            bx[i] = CX - nx * max_r
                            by[i] = CY - ny * max_r
                            vn = vx[i] * nx + vy[i] * ny
                            if vn < 0:
                                rest = 1.98 if archetype == "growing_ball" else (1.92 if archetype == "color_war" else 1.78)
                                vx[i] -= rest * vn * nx
                                vy[i] -= rest * vn * ny
                                spd = abs(vn)
                                if spd > 110:
                                    edge_glow[0] = min(1.0, edge_glow[0] + 0.65)
                                    if frame_best_hit is None or spd > frame_best_hit[0]:
                                        frame_best_hit = (spd, dx / arena_r)
                                    if archetype == "growing_ball":
                                        grow_r = min(arena_r * 0.88, grow_r + 4.6)
                                        grow_color = (grow_color + 1) % len(palettes)
                                        current_col = grow_color
                                        shockwaves.append([bx[i], by[i], eff_r * 0.6, eff_r + 120, palettes[grow_color][0], 210.0])
            else:
                # Post-shatter screen side bounce so waterfall stays visible and dramatic!
                for i in range(n):
                    if bx[i] < ball_r:
                        bx[i] = ball_r
                        vx[i] = abs(vx[i]) * 0.72
                    elif bx[i] > W - ball_r:
                        bx[i] = W - ball_r
                        vx[i] = -abs(vx[i]) * 0.72

        # Apply deferred bursts
        for (sx, sy, sc, cnt) in new_spawns[:2]:
            added = add_burst(sx, sy, sc, cnt)
            if added > 0:
                burst_events.append((frame, wave_counter, len(bx)))

        if archetype == "growing_ball" and not shattered:
            grow_trail.append((bx[0], by[0], grow_r, grow_color))
            if len(grow_trail) > 14:
                grow_trail.pop(0)

        max_balls_seen = max(max_balls_seen, len(bx))

        # Audio bounce trigger
        min_gap = max(2, 6 - wave_counter // 3)
        if frame_best_hit is not None and (frame - note_cool_frame) >= min_gap:
            bounce_events.append((frame, frame_best_hit[0], frame_best_hit[1], wave_counter))
            note_cool_frame = frame

        # Decay visual FX
        screen_shake *= 0.85
        flash_alpha *= 0.84
        for e_i in range(len(edge_glow)):
            edge_glow[e_i] *= 0.86

        shockwaves = [[x, y, r + (mr - r) * 0.14 + 14, mr, c, a * 0.87] for (x, y, r, mr, c, a) in shockwaves if a > 12 and r < mr * 1.15]
        particles = [[x + pvx * dt, y + pvy * dt, pvx, pvy + 460 * dt, c, l - 1, ml, sz] for (x, y, pvx, pvy, c, l, ml, sz) in particles if l > 1]
        for sh in shards:
            sh[0] += sh[2] * dt
            sh[1] += sh[3] * dt
            sh[3] += 1300 * dt
            sh[4] += sh[5] * dt

        # ==================== RENDER FRAME ====================
        sx_o = int(random.uniform(-screen_shake, screen_shake)) if screen_shake > 0.6 else 0
        sy_o = int(random.uniform(-screen_shake, screen_shake)) if screen_shake > 0.6 else 0
        img = Image.new("RGB", (W, H), (4, 5, 10))
        draw = ImageDraw.Draw(img, "RGBA")

        theme_rgb = palettes[current_col][0]
        if overload_ratio > 0.05 and not shattered:
            theme_rgb = (255, int(60 * (1 - overload_ratio)), int(90 * (1 - overload_ratio)))

        # Compute progress metric (0.0 -> 1.0)
        if archetype == "growing_ball":
            fill_pct = min(1.0, (grow_r - 20.0) / max(1.0, arena_r * 0.84 - 20.0))
        elif archetype == "ring_escape":
            broken = sum(1 for r_obj in rings if not r_obj[5])
            fill_pct = min(1.0, max(broken / max(1, len(rings)), len(bx) / 620.0))
        elif archetype == "color_war":
            dom_cnt = sum(1 for c in bcol if c == dominant_team)
            fill_pct = min(1.0, dom_cnt / max(1, len(bcol)))
        else:
            fill_pct = min(1.0, len(bx) / float(target_cap))

        # Shockwaves
        for (swx, swy, swr, _, swc, swa) in shockwaves:
            rr = int(swr)
            a = int(max(0, min(255, swa)))
            draw.ellipse([swx + sx_o - rr, swy + sy_o - rr, swx + sx_o + rr, swy + sy_o + rr], outline=(swc[0], swc[1], swc[2], a), width=max(2, int(8 * a / 255.0)))

        # Outer Arena Boundary
        if not shattered:
            if sides >= 4:
                sverts = [(vx_p + sx_o, vy_p + sy_o) for (vx_p, vy_p) in polygon_vertices(CX, CY, arena_r, sides, arena_rot)]
                draw.polygon(sverts, fill=(7, 9, 17, 225))
                prog_edges = fill_pct * sides
                for e_i in range(sides):
                    p1, p2 = sverts[e_i], sverts[(e_i + 1) % sides]
                    eg = edge_glow[e_i]
                    draw.line([p1, p2], fill=(theme_rgb[0], theme_rgb[1], theme_rgb[2], int(80 + eg * 140)), width=16)
                    draw.line([p1, p2], fill=(220, 236, 255, int(195 + eg * 60)), width=6)
                    ef = max(0.0, min(1.0, prog_edges - e_i))
                    if ef > 0.01:
                        qx = p1[0] + (p2[0] - p1[0]) * ef
                        qy = p1[1] + (p2[1] - p1[1]) * ef
                        bc = (255, 55, 92, 255) if (fill_pct > 0.85 or overload_ratio > 0) else (theme_rgb[0], theme_rgb[1], theme_rgb[2], 255)
                        draw.line([p1, (qx, qy)], fill=bc, width=8)
                for (vx_p, vy_p) in sverts:
                    draw.ellipse([vx_p - 8, vy_p - 8, vx_p + 8, vy_p + 8], fill=(255, 255, 255, 240))
            else:
                rr = int(arena_r)
                eg = edge_glow[0]
                draw.ellipse([CX + sx_o - rr, CY + sy_o - rr, CX + sx_o + rr, CY + sy_o + rr], fill=(7, 9, 17, 225))
                draw.ellipse([CX + sx_o - rr, CY + sy_o - rr, CX + sx_o + rr, CY + sy_o + rr], outline=(theme_rgb[0], theme_rgb[1], theme_rgb[2], int(85 + eg * 140)), width=16)
                draw.ellipse([CX + sx_o - rr, CY + sy_o - rr, CX + sx_o + rr, CY + sy_o + rr], outline=(225, 240, 255, 230), width=6)
                if fill_pct > 0.01:
                    bc = (255, 55, 92, 255) if (fill_pct > 0.85 or overload_ratio > 0) else (theme_rgb[0], theme_rgb[1], theme_rgb[2], 255)
                    draw.arc([CX + sx_o - rr, CY + sy_o - rr, CX + sx_o + rr, CY + sy_o + rr], start=-90, end=-90 + fill_pct * 360.0, fill=bc, width=8)
        else:
            for (shx, shy, _, _, sha, _, shlen) in shards:
                hx, hy = math.cos(sha) * shlen * 0.5, math.sin(sha) * shlen * 0.5
                draw.line([(shx - hx, shy - hy), (shx + hx, shy + hy)], fill=(theme_rgb[0], theme_rgb[1], theme_rgb[2], 140), width=15)
                draw.line([(shx - hx, shy - hy), (shx + hx, shy + hy)], fill=(255, 255, 255, 245), width=6)

        # Archetype interior elements
        if not shattered:
            if archetype == "ring_escape":
                for (rr, rang, rgap, _, rcol, alive) in rings:
                    if not alive:
                        continue
                    rc = palettes[rcol][0]
                    start_deg = math.degrees(rang + rgap * 0.5)
                    end_deg = math.degrees(rang + 2 * math.pi - rgap * 0.5)
                    ir = int(rr)
                    draw.arc([CX + sx_o - ir, CY + sy_o - ir, CX + sx_o + ir, CY + sy_o + ir], start=start_deg, end=end_deg, fill=(rc[0], rc[1], rc[2], 120), width=16)
                    draw.arc([CX + sx_o - ir, CY + sy_o - ir, CX + sx_o + ir, CY + sy_o + ir], start=start_deg, end=end_deg, fill=(245, 252, 255, 240), width=6)

            elif archetype == "laser_slicer":
                p1 = (CX + sx_o - math.cos(laser_ang) * (arena_r - 12), CY + sy_o - math.sin(laser_ang) * (arena_r - 12))
                p2 = (CX + sx_o + math.cos(laser_ang) * (arena_r - 12), CY + sy_o + math.sin(laser_ang) * (arena_r - 12))
                draw.line([p1, p2], fill=(255, 42, 130, 120), width=28)
                draw.line([p1, p2], fill=(255, 110, 185, 235), width=11)
                draw.line([p1, p2], fill=(255, 255, 255, 255), width=4)
                draw.ellipse([CX + sx_o - 26, CY + sy_o - 26, CX + sx_o + 26, CY + sy_o + 26], fill=(20, 24, 38, 255), outline=(255, 255, 255, 255), width=4)

            elif archetype == "portal_duplicator":
                for (ptx, pty, pc, lbl) in [
                    (portal_in[0] + sx_o, portal_in[1] + sy_o, (0, 230, 255), "IN"),
                    (portal_out[0] + sx_o, portal_out[1] + sy_o, (255, 48, 178), "×2"),
                ]:
                    pr = int(portal_r)
                    draw.ellipse([ptx - pr - 10, pty - pr - 10, ptx + pr + 10, pty + pr + 10], outline=(pc[0], pc[1], pc[2], 120), width=12)
                    draw.ellipse([ptx - pr, pty - pr, ptx + pr, pty + pr], fill=(12, 16, 28, 230), outline=(255, 255, 255, 240), width=5)
                    tb = draw.textbbox((0, 0), lbl, font=font_med)
                    draw.text((ptx - (tb[2] - tb[0]) / 2, pty - (tb[3] - tb[1]) / 2 - 4), lbl, font=font_med, fill=(pc[0], pc[1], pc[2], 255))

            elif archetype == "plinko_multiplier":
                for (px, py, pr, glow, pcol) in pegs:
                    pc = palettes[pcol][0]
                    ir = int(pr + glow * 5)
                    draw.ellipse([px + sx_o - ir - 6, py + sy_o - ir - 6, px + sx_o + ir + 6, py + sy_o + ir + 6], fill=(pc[0], pc[1], pc[2], int(70 + glow * 150)))
                    draw.ellipse([px + sx_o - ir, py + sy_o - ir, px + sx_o + ir, py + sy_o + ir], fill=(235, 248, 255, 255))
                for (gx, gy, gw, mult, gg) in gates:
                    draw.line([(gx + sx_o - gw, gy + sy_o), (gx + sx_o + gw, gy + sy_o)], fill=(0, 240, 255, int(150 + gg * 105)), width=14)
                    draw.line([(gx + sx_o - gw, gy + sy_o), (gx + sx_o + gw, gy + sy_o)], fill=(255, 255, 255, 255), width=4)
                    draw.text((gx + sx_o - 18, gy + sy_o - 34), f"×{mult}", font=font_small, fill=(0, 245, 255, 255))

            elif archetype == "pinball_bumpers":
                for (bmx, bmy, bmr, bg, bcol_i) in bumpers:
                    bc = palettes[bcol_i][0]
                    ir = int(bmr + bg * 10)
                    draw.ellipse([bmx + sx_o - ir - 12, bmy + sy_o - ir - 12, bmx + sx_o + ir + 12, bmy + sy_o + ir + 12], fill=(bc[0], bc[1], bc[2], int(75 + bg * 155)))
                    draw.ellipse([bmx + sx_o - ir, bmy + sy_o - ir, bmx + sx_o + ir, bmy + sy_o + ir], fill=(18, 24, 38, 255), outline=(250, 254, 255, 255), width=5)
                    draw.ellipse([bmx + sx_o - ir // 2, bmy + sy_o - ir // 2, bmx + sx_o + ir // 2, bmy + sy_o + ir // 2], fill=(bc[0], bc[1], bc[2], 255))

        # Draw Balls!
        if archetype == "growing_ball" and not shattered:
            # Silky neon ghost trails + growing 3D-glowing orb
            for idx_t, (tx, ty, tr, tc) in enumerate(grow_trail[:-1]):
                a = int(12 + (idx_t / max(1, len(grow_trail))) * 65)
                c_t = palettes[tc][0]
                ir = int(tr)
                draw.ellipse([tx + sx_o - ir, ty + sy_o - ir, tx + sx_o + ir, ty + sy_o + ir], fill=(c_t[0], c_t[1], c_t[2], a))
            gx0, gy0 = bx[0] + sx_o, by[0] + sy_o
            ir = int(grow_r)
            c_main, c_hi, c_rim = palettes[grow_color]
            draw.ellipse([gx0 - ir - 14, gy0 - ir - 14, gx0 + ir + 14, gy0 + ir + 14], fill=(c_main[0], c_main[1], c_main[2], 90))
            draw.ellipse([gx0 - ir, gy0 - ir, gx0 + ir, gy0 + ir], fill=(c_main[0], c_main[1], c_main[2], 255), outline=(c_hi[0], c_hi[1], c_hi[2], 255), width=6)
            hi_r = max(6, int(ir * 0.28))
            draw.ellipse([gx0 - int(ir * 0.48) - hi_r, gy0 - int(ir * 0.48) - hi_r, gx0 - int(ir * 0.48) + hi_r, gy0 - int(ir * 0.48) + hi_r], fill=(255, 255, 255, 190))
        else:
            for i in range(len(bx)):
                px = int(bx[i] + sx_o) - sp_half
                py = int(by[i] + sy_o) - sp_half
                if -50 < px < W + 10 and -50 < py < H + 10:
                    sp = sprites[bcol[i] % len(sprites)]
                    img.paste(sp, (px, py), sp)

        # Neon spark particles
        for (px, py, _, _, pc, life, ml, psz) in particles:
            pa = int(255 * (life / max(1, ml)))
            draw.ellipse([px + sx_o - psz, py + sy_o - psz, px + sx_o + psz, py + sy_o + psz], fill=(pc[0], pc[1], pc[2], pa))

        # ==================== MINIMAL VIRAL HUD ====================
        tb_title = draw.textbbox((0, 0), hud_title, font=font_small)
        draw.text((W // 2 - (tb_title[2] - tb_title[0]) // 2, 185), hud_title, font=font_small, fill=(148, 168, 200, 210))

        if archetype == "growing_ball" and not shattered:
            main_stat = f"{int(round(fill_pct * 100))}%"
        elif archetype == "ring_escape" and not shattered:
            rem = sum(1 for r_obj in rings if r_obj[5])
            main_stat = f"{len(bx)}" if rem == 0 else f"{len(bx)}  •  {rem} RINGS"
        else:
            main_stat = f"{len(bx)}"

        tb_m = draw.textbbox((0, 0), main_stat, font=font_big)
        draw.text((W // 2 - (tb_m[2] - tb_m[0]) // 2, 224), main_stat, font=font_big, fill=(245, 250, 255, 255))

        pct_i = 100 if (shattered or overload_ratio > 0) else min(99, int(round(fill_pct * 100)))
        if shattered:
            sub_txt = "SHATTERED!"
        elif overload_ratio > 0:
            sub_txt = "OVERLOAD 100%"
        elif archetype == "gravity_flip":
            sub_txt = f"{grav_arrows[grav_dir_idx]}  •  {pct_i}%"
        else:
            sub_txt = f"CHARGE  {pct_i}%"

        tb_s = draw.textbbox((0, 0), sub_txt, font=font_small)
        sub_c = (255, 72, 110, 255) if (shattered or overload_ratio > 0) else (theme_rgb[0], theme_rgb[1], theme_rgb[2], 240)
        draw.text((W // 2 - (tb_s[2] - tb_s[0]) // 2, 312), sub_txt, font=font_small, fill=sub_c)

        bar_w, bar_h = 460, 12
        bx0, by0 = W // 2 - bar_w // 2, 352
        draw.rounded_rectangle([bx0, by0, bx0 + bar_w, by0 + bar_h], radius=6, fill=(24, 30, 46, 215))
        if archetype == "color_war" and len(bcol) > 0 and not shattered:
            # Multi-color live territory bar!
            cx_bar = bx0
            for t_i in range(4):
                frac = sum(1 for c in bcol if c == t_i) / len(bcol)
                fw = int(bar_w * frac)
                if fw > 2:
                    tc = palettes[t_i][0]
                    draw.rectangle([cx_bar, by0, min(bx0 + bar_w, cx_bar + fw), by0 + bar_h], fill=(tc[0], tc[1], tc[2], 255))
                    cx_bar += fw
        else:
            fw = int(bar_w * (1.0 if (shattered or overload_ratio > 0) else fill_pct))
            if fw > 6:
                draw.rounded_rectangle([bx0, by0, bx0 + fw, by0 + bar_h], radius=6, fill=sub_c)

        # Clean 0.5s fade-out on final frames
        if frame > total_frames - 30:
            fade_a = int(255 * ((frame - (total_frames - 30)) / 30.0))
            draw.rectangle([0, 0, W, H], fill=(0, 0, 0, min(255, fade_a)))

        ff_proc.stdin.write(img.tobytes())

        if frame % 180 == 0:
            pct_done = int(100 * frame / total_frames)
            print(f"PROGRESS {pct_done} balls={len(bx)}", flush=True)

    ff_proc.stdin.close()
    ff_err = ff_proc.stderr.read().decode("utf-8", errors="replace")
    ff_proc.wait()
    if ff_proc.returncode != 0:
        raise RuntimeError(f"FFmpeg encode error: {ff_err[-500:]}")

    # ==================== SYNCED ASMR + SFXWRIGHT AUDIO ====================
    print("PROGRESS 92 audio", flush=True)
    sr = 48000
    n_samples = int((duration_sec + 0.3) * sr)
    mix = np.zeros((n_samples, 2), dtype=np.float32)

    sfx_impact = load_wav_48k(sfx_dir, "burst_impact")
    sfx_pluck = load_wav_48k(sfx_dir, "burst_pluck")
    sfx_click = load_wav_48k(sfx_dir, "bounce_click")
    sfx_boom = load_wav_48k(sfx_dir, "shatter_boom")
    sfx_whoosh = load_wav_48k(sfx_dir, "burst_whoosh")
    sfx_beep = load_wav_48k(sfx_dir, "laser_beep")

    for idx_e, (f_idx, spd, pan, w_i) in enumerate(bounce_events):
        pos = int((f_idx / FPS) * sr)
        n_idx = (w_i + (idx_e % 6)) % len(scale)
        vel = min(1.0, max(0.28, spd / 540.0))
        add_stereo(mix, synth_note(scale[n_idx], dur=0.17, sr=sr), pos, gain=0.22 * vel, pan=pan * 0.65)
        if len(sfx_click) > 0:
            add_stereo(mix, resample_pitch(sfx_click, 0.85 + n_idx * 0.04), pos, gain=0.13 * vel, pan=pan * 0.5)

    for (f_idx, w_i, _) in burst_events:
        if w_i == 99:
            continue
        pos = int((f_idx / FPS) * sr)
        pitch = 0.88 + (w_i % 10) * 0.05
        add_stereo(mix, synth_sub_drop(105 + (w_i % 8) * 6, 40, 0.34, sr=sr), pos, gain=0.48, pan=0.0)
        if len(sfx_impact) > 0:
            add_stereo(mix, resample_pitch(sfx_impact, pitch), pos, gain=0.40, pan=0.0)
        if archetype == "laser_slicer" and len(sfx_beep) > 0:
            add_stereo(mix, resample_pitch(sfx_beep, 0.9 + (w_i % 6) * 0.08), pos, gain=0.26, pan=0.0)
        elif len(sfx_pluck) > 0:
            add_stereo(mix, resample_pitch(sfx_pluck, pitch), pos + 250, gain=0.30, pan=0.0)

    # Tension riser before shatter
    r_s0 = int((overload_frame / FPS) * sr)
    r_dur = (shatter_frame - overload_frame) / FPS
    rn = int(r_dur * sr)
    rt = np.arange(rn, dtype=np.float32) / sr
    rf = 110.0 * ((520.0 / 110.0) ** (rt / max(0.1, r_dur)))
    rph = 2.0 * np.pi * np.cumsum(rf) / sr
    riser = np.sin(rph) * ((rt / max(0.1, r_dur)) ** 1.6) * (0.5 + 0.5 * np.sin(2 * np.pi * (9 + 16 * rt / r_dur) * rt))
    add_stereo(mix, riser.astype(np.float32), r_s0, gain=0.36, pan=0.0)
    if len(sfx_whoosh) > 0:
        add_stereo(mix, sfx_whoosh, int(r_s0 + rn * 0.45), gain=0.40, pan=0.0)

    # Shatter boom + waterfall chimes
    sh_s0 = int((shatter_frame / FPS) * sr)
    add_stereo(mix, synth_sub_drop(140.0, 32.0, 1.3, sr=sr), sh_s0, gain=0.78, pan=0.0)
    if len(sfx_boom) > 0:
        add_stereo(mix, sfx_boom, sh_s0, gain=0.65, pan=0.0)
    for k in range(36):
        off = int((0.08 + k * 0.062 + random.uniform(0, 0.02)) * sr)
        add_stereo(mix, synth_note(scale[random.randint(3, len(scale) - 1)], dur=0.14, sr=sr), sh_s0 + off, gain=max(0.03, 0.20 * (1 - k / 40.0)), pan=random.uniform(-0.75, 0.75))

    # Smooth audio fade-out at end
    fade_n = int(0.6 * sr)
    if fade_n < mix.shape[0]:
        mix[-fade_n:, 0] *= np.linspace(1.0, 0.0, fade_n)
        mix[-fade_n:, 1] *= np.linspace(1.0, 0.0, fade_n)

    mix = np.tanh(mix * 1.15) * 0.92
    audio_wav = work_dir / "audio.wav"
    with wave.open(str(audio_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())

    print("PROGRESS 96 mastering", flush=True)
    subprocess.run(
        [
            FFMPEG_BIN, "-nostdin", "-y",
            "-i", str(video_only),
            "-i", str(audio_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"DONE {out_mp4} max_balls={max_balls_seen}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: physics_factory.py <spec.json>", file=sys.stderr)
        sys.exit(1)
    with open(sys.argv[1], "r", encoding="utf-8-sig") as f:
        run_episode(json.load(f))
