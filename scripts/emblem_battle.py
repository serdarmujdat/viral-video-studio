import json
import math
import os
import random
import re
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
CX, CY = W // 2, 1050
ARENA_R = 450.0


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


def build_emblem_disc(img_path: str, radius: int, ring_rgb, is_country: bool = True) -> Image.Image:
    """Create a crisp anti-aliased circular badge/flag fighter disc with glossy rim."""
    pad = 14
    size = (radius + pad) * 2
    s2 = size * 2
    r2 = radius * 2
    c = s2 // 2

    canvas = Image.new("RGBA", (s2, s2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Soft outer neon aura
    draw.ellipse([c - r2 - 20, c - r2 - 20, c + r2 + 20, c + r2 + 20], fill=(ring_rgb[0], ring_rgb[1], ring_rgb[2], 70))
    draw.ellipse([c - r2 - 10, c - r2 - 10, c + r2 + 10, c + r2 + 10], fill=(ring_rgb[0], ring_rgb[1], ring_rgb[2], 145))

    # Dark base inside disc
    inner_r = r2 - 10
    draw.ellipse([c - inner_r, c - inner_r, c + inner_r, c + inner_r], fill=(16, 20, 32, 255))

    # Paste real flag or team crest clipped cleanly to circle
    if img_path and os.path.exists(img_path):
        try:
            src = Image.open(img_path).convert("RGBA")
            target_d = inner_r * 2
            if is_country:
                # Cover-crop flag so full circular disc is vivid edge-to-edge
                sw, sh = src.size
                scale = max(target_d / max(1, sw), target_d / max(1, sh))
                nw, nh = max(1, int(sw * scale)), max(1, int(sh * scale))
                src = src.resize((nw, nh), Image.Resampling.LANCZOS)
                left = (nw - target_d) // 2
                top = (nh - target_d) // 2
                src = src.crop((left, top, left + target_d, top + target_d))
            else:
                # Contain-fit club crest cleanly with padding inside dark/light medallion
                pad_in = int(target_d * 0.14)
                max_box = target_d - pad_in * 2
                src.thumbnail((max_box, max_box), Image.Resampling.LANCZOS)
                bg = Image.new("RGBA", (target_d, target_d), (242, 246, 255, 245))
                bg.paste(src, ((target_d - src.width) // 2, (target_d - src.height) // 2), src)
                src = bg

            mask = Image.new("L", (target_d, target_d), 0)
            ImageDraw.Draw(mask).ellipse([0, 0, target_d - 1, target_d - 1], fill=255)
            canvas.paste(src, (c - inner_r, c - inner_r), mask)
        except Exception:
            draw.ellipse([c - inner_r, c - inner_r, c + inner_r, c + inner_r], fill=(ring_rgb[0], ring_rgb[1], ring_rgb[2], 255))
    else:
        draw.ellipse([c - inner_r, c - inner_r, c + inner_r, c + inner_r], fill=(ring_rgb[0], ring_rgb[1], ring_rgb[2], 255))

    # Crisp metallic white-neon outer border ring + glossy top highlight
    draw.ellipse([c - r2, c - r2, c + r2, c + r2], outline=(245, 250, 255, 245), width=10)
    draw.ellipse([c - r2 + 6, c - r2 + 6, c + r2 - 6, c + r2 - 6], outline=(ring_rgb[0], ring_rgb[1], ring_rgb[2], 235), width=6)

    return canvas.resize((size, size), Image.Resampling.LANCZOS)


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


def resample_pitch(arr: np.ndarray, ratio: float) -> np.ndarray:
    if len(arr) == 0 or abs(ratio - 1.0) < 0.01:
        return arr
    n = max(16, int(len(arr) / ratio))
    return np.interp(np.linspace(0, len(arr) - 1, n), np.arange(len(arr)), arr).astype(np.float32)


def synth_tone(freq: float, dur: float = 0.22, sr: int = 48000) -> np.ndarray:
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    env = np.exp(-t * 14.0) * (1.0 - np.exp(-t * 700.0))
    return ((0.72 * np.sin(2 * np.pi * freq * t) + 0.28 * np.sin(4 * np.pi * freq * t)) * env).astype(np.float32)


def synth_sub_drop(f0: float, f1: float, dur: float, sr: int = 48000) -> np.ndarray:
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    freqs = f0 * ((f1 / f0) ** (t / max(0.01, dur)))
    phase = 2 * np.pi * np.cumsum(freqs) / sr
    env = np.exp(-t * (4.2 / max(0.15, dur))) * (1.0 - np.exp(-t * 200.0))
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


def clean_display_name(raw_name: str, fallback: str) -> str:
    s = str(raw_name or fallback).strip()
    s = re.sub(r"^(?:the\s+)?(?:flag\s+of\s+(?:the\s+)?|flag\s+|logo\s+of\s+|crest\s+of\s+|bayra[gğ][ıi]\s+|armas[ıi]\s+)", "", s, flags=re.I)
    s = re.sub(r"\s+(?:flag|bayra[gğ][ıi]|armas[ıi]|logo|crest)$", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    return (s or fallback).upper()[:16]


def ensure_distinct_bright(rgb, fallback):
    r, g, b = [int(x) for x in rgb]
    if max(r, g, b) < 95:
        return fallback
    return (r, g, b)


def render_battle(spec: dict):
    seed = int(spec.get("seed", 777))
    random.seed(seed)
    np.random.seed(seed)

    f_a = spec["fighterA"]
    f_b = spec["fighterB"]
    work_dir = Path(spec["work_dir"])
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = Path(spec["output_mp4"])
    sfx_dir = Path(spec.get("sfx_dir", str(ROOT_DIR / "data" / "sfx_cache")))
    ensure_sfx_pack(sfx_dir)

    col_a = ensure_distinct_bright(f_a.get("primaryRgb", [0, 229, 255]), (0, 229, 255))
    col_b = ensure_distinct_bright(f_b.get("primaryRgb", [255, 58, 128]), (255, 58, 128))
    # Guarantee clear visual contrast if two teams share almost identical red/blue
    if sum(abs(col_a[i] - col_b[i]) for i in range(3)) < 110:
        col_b = ensure_distinct_bright(f_b.get("accentRgb", [255, 208, 0]), (255, 208, 0))
    if sum(abs(col_a[i] - col_b[i]) for i in range(3)) < 110:
        col_b = (0, 232, 255) if col_a[0] > 180 else (255, 72, 130)

    fighter_r = 72
    disc_a = build_emblem_disc(f_a.get("imagePath", ""), fighter_r, col_a, is_country=(f_a.get("kind") == "country"))
    disc_b = build_emblem_disc(f_b.get("imagePath", ""), fighter_r, col_b, is_country=(f_b.get("kind") == "country"))
    disc_half = disc_a.size[0] // 2

    font_xl = load_font(62)
    font_lg = load_font(42)
    font_md = load_font(30)
    font_sm = load_font(23)

    max_hp = 10
    fighters = [
        {
            "name": clean_display_name(f_a.get("name"), "TEAM A"),
            "x": CX - 205.0,
            "y": CY - 40.0,
            "vx": 310.0,
            "vy": -260.0,
            "hp": max_hp,
            "col": col_a,
            "disc": disc_a,
            "flash": 0.0,
            "fire_cd": 22,
            "shield": 0,
            "rapid": 0,
            "alive": True,
        },
        {
            "name": clean_display_name(f_b.get("name"), "TEAM B"),
            "x": CX + 205.0,
            "y": CY + 40.0,
            "vx": -295.0,
            "vy": 280.0,
            "hp": max_hp,
            "col": col_b,
            "disc": disc_b,
            "flash": 0.0,
            "fire_cd": 28,
            "shield": 0,
            "rapid": 0,
            "alive": True,
        },
    ]

    bullets = []      # [x, y, vx, vy, owner_idx, col, radius, life]
    powerups = []     # [x, y, kind, life]  kind: 'rapid' | 'shield' | 'heal'
    particles = []    # [x, y, vx, vy, col, life, ml, sz]
    shockwaves = []   # [x, y, r, max_r, col, alpha]
    pop_texts = []    # [x, y, vy, text, col, life]

    # Audio event logs
    shot_events = []
    hit_events = []
    bounce_events = []
    power_events = []
    ko_frame = None
    winner_idx = None

    max_frames = int(42.0 * FPS)
    dt = 1.0 / FPS
    screen_shake = 0.0
    arena_flash = 0.0
    arena_flash_col = (255, 255, 255)
    frame_rendered = 0

    video_only = work_dir / "battle_video_only.mp4"
    ff_cmd = [
        FFMPEG_BIN, "-nostdin", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        str(video_only),
    ]
    ff_proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    for frame in range(max_frames):
        t_sec = frame / FPS

        # Stop cleanly 3.2 seconds after knockout celebration!
        if ko_frame is not None and (frame - ko_frame) >= int(3.2 * FPS):
            break

        frame_rendered = frame + 1

        # Spawn exciting center power-ups every 4.2s while battle is live
        if ko_frame is None and frame > 150 and frame % int(4.2 * FPS) == 0 and len(powerups) < 2:
            pa = random.uniform(0, 2 * math.pi)
            pr = random.uniform(40, 220)
            pkind = random.choice(["rapid", "shield", "heal"])
            powerups.append([CX + math.cos(pa) * pr, CY + math.sin(pa) * pr, pkind, int(7 * FPS)])

        # Update fighters physics & shooting
        if ko_frame is None:
            for idx, fg in enumerate(fighters):
                opp = fighters[1 - idx]
                fg["flash"] *= 0.84
                if fg["shield"] > 0:
                    fg["shield"] -= 1
                if fg["rapid"] > 0:
                    fg["rapid"] -= 1

                # Gentle erratic agility steering so battles look dynamic and alive
                if frame % 45 == (idx * 22):
                    fg["vx"] += random.uniform(-160, 160)
                    fg["vy"] += random.uniform(-160, 160)

                # Maintain brisk arena speed
                sp = math.hypot(fg["vx"], fg["vy"])
                target_sp = 420.0 + min(140.0, t_sec * 5.0)
                if sp > 1.0:
                    sc = (sp * 0.94 + target_sp * 0.06) / sp
                    fg["vx"] *= sc
                    fg["vy"] *= sc

                fg["x"] += fg["vx"] * dt
                fg["y"] += fg["vy"] * dt

                # Arena circle bounce
                dx, dy = fg["x"] - CX, fg["y"] - CY
                d = math.hypot(dx, dy)
                if d > ARENA_R - fighter_r and d > 1e-4:
                    nx, ny = -dx / d, -dy / d
                    fg["x"] = CX - nx * (ARENA_R - fighter_r)
                    fg["y"] = CY - ny * (ARENA_R - fighter_r)
                    vn = fg["vx"] * nx + fg["vy"] * ny
                    if vn < 0:
                        fg["vx"] -= 1.92 * vn * nx
                        fg["vy"] -= 1.92 * vn * ny
                        bounce_events.append((frame, dx / ARENA_R))

                # Fire plasma projectiles toward opponent!
                fg["fire_cd"] -= 1
                if fg["fire_cd"] <= 0:
                    aim_ang = math.atan2(opp["y"] - fg["y"], opp["x"] - fg["x"]) + random.uniform(-0.18, 0.18)
                    bspd = 820.0
                    bx0 = fg["x"] + math.cos(aim_ang) * (fighter_r + 12)
                    by0 = fg["y"] + math.sin(aim_ang) * (fighter_r + 12)
                    bullets.append([bx0, by0, math.cos(aim_ang) * bspd, math.sin(aim_ang) * bspd, idx, fg["col"], 13, 130])
                    if fg["rapid"] > 0:
                        for off_a in (-0.22, 0.22):
                            bullets.append([bx0, by0, math.cos(aim_ang + off_a) * bspd, math.sin(aim_ang + off_a) * bspd, idx, fg["col"], 11, 120])
                    fg["fire_cd"] = 14 if fg["rapid"] > 0 else random.randint(24, 34)
                    shot_events.append((frame, idx, (fg["x"] - CX) / ARENA_R))

                # Collect power-ups
                for pu in powerups[:]:
                    if math.hypot(fg["x"] - pu[0], fg["y"] - pu[1]) < fighter_r + 28:
                        if pu[2] == "rapid":
                            fg["rapid"] = int(3.8 * FPS)
                            lbl = "⚡ RAPID FIRE!"
                        elif pu[2] == "shield":
                            fg["shield"] = int(3.5 * FPS)
                            lbl = "🛡️ SHIELD!"
                        else:
                            fg["hp"] = min(max_hp, fg["hp"] + 1)
                            lbl = "+1 HP ❤️"
                        pop_texts.append([fg["x"], fg["y"] - fighter_r - 20, -90.0, lbl, fg["col"], 48])
                        shockwaves.append([pu[0], pu[1], 18.0, 180.0, fg["col"], 240.0])
                        power_events.append((frame, idx))
                        powerups.remove(pu)

            # Fighter-fighter body collision (sparks + bounce!)
            dx_f = fighters[1]["x"] - fighters[0]["x"]
            dy_f = fighters[1]["y"] - fighters[0]["y"]
            df = math.hypot(dx_f, dy_f)
            if 1e-4 < df < fighter_r * 2:
                nx, ny = dx_f / df, dy_f / df
                ov = (fighter_r * 2 - df) * 0.5
                fighters[0]["x"] -= nx * ov
                fighters[0]["y"] -= ny * ov
                fighters[1]["x"] += nx * ov
                fighters[1]["y"] += ny * ov
                vn = (fighters[1]["vx"] - fighters[0]["vx"]) * nx + (fighters[1]["vy"] - fighters[0]["vy"]) * ny
                if vn < 0:
                    imp = -0.95 * vn
                    fighters[0]["vx"] -= imp * nx
                    fighters[0]["vy"] -= imp * ny
                    fighters[1]["vx"] += imp * nx
                    fighters[1]["vy"] += imp * ny
                    mx, my = (fighters[0]["x"] + fighters[1]["x"]) * 0.5, (fighters[0]["y"] + fighters[1]["y"]) * 0.5
                    shockwaves.append([mx, my, 16.0, 150.0, (255, 255, 255), 220.0])
                    bounce_events.append((frame, 0.0))

        # Update projectiles & hits
        next_bullets = []
        for b in bullets:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[7] -= 1
            if b[7] <= 0:
                continue
            # Ricochet once off arena wall!
            dx, dy = b[0] - CX, b[1] - CY
            d = math.hypot(dx, dy)
            if d > ARENA_R - b[6]:
                nx, ny = -dx / max(1.0, d), -dy / max(1.0, d)
                b[0] = CX - nx * (ARENA_R - b[6])
                b[1] = CY - ny * (ARENA_R - b[6])
                vn = b[2] * nx + b[3] * ny
                if vn < 0:
                    b[2] -= 2.0 * vn * nx
                    b[3] -= 2.0 * vn * ny
                b[7] = min(b[7], 36)

            hit = False
            if ko_frame is None:
                target_idx = 1 - b[4]
                tgt = fighters[target_idx]
                if math.hypot(b[0] - tgt["x"], b[1] - tgt["y"]) < fighter_r + b[6]:
                    hit = True
                    # Dramatic tension guardrail: keep match thrillingly close until t >= 19s!
                    if tgt["hp"] == 1 and t_sec < 19.0:
                        tgt["shield"] = max(tgt["shield"], 35)
                    if tgt["shield"] > 0:
                        pop_texts.append([tgt["x"], tgt["y"] - fighter_r - 12, -80.0, "BLOCKED!", (180, 235, 255), 32])
                        shockwaves.append([b[0], b[1], 12.0, 110.0, (180, 235, 255), 200.0])
                        bounce_events.append((frame, (tgt["x"] - CX) / ARENA_R))
                    else:
                        tgt["hp"] = max(0, tgt["hp"] - 1)
                        tgt["flash"] = 1.0
                        tgt["vx"] += b[2] * 0.28
                        tgt["vy"] += b[3] * 0.28
                        screen_shake = max(screen_shake, 11.0)
                        arena_flash = 0.7
                        arena_flash_col = b[5]
                        shockwaves.append([tgt["x"], tgt["y"], 25.0, 210.0, b[5], 245.0])
                        pop_texts.append([tgt["x"] + random.uniform(-25, 25), tgt["y"] - fighter_r - 14, -95.0, "-1", (255, 78, 108), 38])
                        for _ in range(22):
                            pa = random.uniform(0, 2 * math.pi)
                            ps = random.uniform(180, 620)
                            particles.append([b[0], b[1], math.cos(pa) * ps, math.sin(pa) * ps, b[5], 24, 24, random.randint(4, 8)])
                        hit_events.append((frame, target_idx, (tgt["x"] - CX) / ARENA_R))

                        if tgt["hp"] <= 0:
                            tgt["alive"] = False
                            ko_frame = frame
                            winner_idx = b[4]
                            screen_shake = 28.0
                            shockwaves.append([tgt["x"], tgt["y"], 30.0, 720.0, (255, 255, 255), 255.0])
                            shockwaves.append([tgt["x"], tgt["y"], 20.0, 560.0, fighters[winner_idx]["col"], 255.0])
                            for _ in range(120):
                                pa = random.uniform(0, 2 * math.pi)
                                ps = random.uniform(220, 1150)
                                c_p = random.choice([tgt["col"], fighters[winner_idx]["col"], (255, 255, 255)])
                                particles.append([tgt["x"], tgt["y"], math.cos(pa) * ps, math.sin(pa) * ps, c_p, 65, 65, random.randint(4, 11)])
            if not hit:
                next_bullets.append(b)
        bullets = next_bullets

        # Force dramatic sudden-death finish if still tied at 27.5s
        if ko_frame is None and frame >= int(27.5 * FPS):
            loser_idx = 0 if fighters[0]["hp"] <= fighters[1]["hp"] else 1
            winner_idx = 1 - loser_idx
            fighters[loser_idx]["hp"] = 0
            fighters[loser_idx]["alive"] = False
            ko_frame = frame
            screen_shake = 28.0
            for _ in range(110):
                pa = random.uniform(0, 2 * math.pi)
                ps = random.uniform(240, 1100)
                particles.append([fighters[loser_idx]["x"], fighters[loser_idx]["y"], math.cos(pa) * ps, math.sin(pa) * ps, fighters[winner_idx]["col"], 60, 60, random.randint(4, 10)])

        # Victory fireworks after KO
        if ko_frame is not None and (frame - ko_frame) % 18 == 0:
            fx = CX + random.uniform(-320, 320)
            fy = CY + random.uniform(-320, 260)
            wc = fighters[winner_idx]["col"]
            shockwaves.append([fx, fy, 10.0, 240.0, wc, 230.0])
            for _ in range(28):
                pa = random.uniform(0, 2 * math.pi)
                ps = random.uniform(160, 580)
                particles.append([fx, fy, math.cos(pa) * ps, math.sin(pa) * ps, random.choice([wc, (255, 255, 255), (255, 215, 0)]), 35, 35, random.randint(3, 7)])

        # Decay FX
        screen_shake *= 0.85
        arena_flash *= 0.85
        powerups = [[x, y, k, l - 1] for (x, y, k, l) in powerups if l > 1]
        shockwaves = [[x, y, r + (mr - r) * 0.14 + 14, mr, c, a * 0.87] for (x, y, r, mr, c, a) in shockwaves if a > 12 and r < mr * 1.15]
        particles = [[x + pvx * dt, y + pvy * dt, pvx, pvy + 420 * dt, c, l - 1, ml, sz] for (x, y, pvx, pvy, c, l, ml, sz) in particles if l > 1]
        pop_texts = [[x, y + vy * dt, vy * 0.94, txt, c, l - 1] for (x, y, vy, txt, c, l) in pop_texts if l > 1]

        # ==================== RENDER FRAME ====================
        sx_o = int(random.uniform(-screen_shake, screen_shake)) if screen_shake > 0.6 else 0
        sy_o = int(random.uniform(-screen_shake, screen_shake)) if screen_shake > 0.6 else 0
        img = Image.new("RGB", (W, H), (5, 7, 14))
        draw = ImageDraw.Draw(img, "RGBA")

        # Arena Circle
        rr = int(ARENA_R)
        draw.ellipse([CX + sx_o - rr, CY + sy_o - rr, CX + sx_o + rr, CY + sy_o + rr], fill=(9, 12, 22, 240))
        aura_c = arena_flash_col if arena_flash > 0.1 else (120, 155, 220)
        draw.ellipse([CX + sx_o - rr, CY + sy_o - rr, CX + sx_o + rr, CY + sy_o + rr], outline=(aura_c[0], aura_c[1], aura_c[2], int(75 + arena_flash * 165)), width=18)
        draw.ellipse([CX + sx_o - rr, CY + sy_o - rr, CX + sx_o + rr, CY + sy_o + rr], outline=(235, 244, 255, 240), width=6)

        # Center subtle VS reticle
        draw.ellipse([CX + sx_o - 80, CY + sy_o - 80, CX + sx_o + 80, CY + sy_o + 80], outline=(255, 255, 255, 22), width=3)

        # Shockwaves
        for (swx, swy, swr, _, swc, swa) in shockwaves:
            ir = int(swr)
            a = int(max(0, min(255, swa)))
            draw.ellipse([swx + sx_o - ir, swy + sy_o - ir, swx + sx_o + ir, swy + sy_o + ir], outline=(swc[0], swc[1], swc[2], a), width=max(2, int(8 * a / 255.0)))

        # Power-ups
        for (px, py, pk, _) in powerups:
            pc = (255, 214, 0) if pk == "rapid" else ((0, 232, 255) if pk == "shield" else (32, 245, 132))
            lbl = "⚡" if pk == "rapid" else ("S" if pk == "shield" else "+")
            draw.ellipse([px + sx_o - 30, py + sy_o - 30, px + sx_o + 30, py + sy_o + 30], fill=(pc[0], pc[1], pc[2], 70))
            draw.ellipse([px + sx_o - 22, py + sy_o - 22, px + sx_o + 22, py + sy_o + 22], fill=(16, 22, 36, 240), outline=(pc[0], pc[1], pc[2], 255), width=4)
            draw.text((px + sx_o - 8, py + sy_o - 16), lbl, font=font_md, fill=(255, 255, 255, 255))

        # Projectiles
        for (bxp, byp, bvx, bvy, _, bc, br, _) in bullets:
            # Neon tail streak
            draw.line([(bxp + sx_o, byp + sy_o), (bxp + sx_o - bvx * 0.028, byp + sy_o - bvy * 0.028)], fill=(bc[0], bc[1], bc[2], 140), width=br)
            draw.ellipse([bxp + sx_o - br - 5, byp + sy_o - br - 5, bxp + sx_o + br + 5, byp + sy_o + br + 5], fill=(bc[0], bc[1], bc[2], 95))
            draw.ellipse([bxp + sx_o - br, byp + sy_o - br, bxp + sx_o + br, byp + sy_o + br], fill=(255, 255, 255, 255), outline=(bc[0], bc[1], bc[2], 255), width=4)

        # Fighters (Real Flag / Club Crest Discs!)
        for idx, fg in enumerate(fighters):
            if not fg["alive"]:
                continue
            fx, fy = int(fg["x"] + sx_o), int(fg["y"] + sy_o)
            # Aiming turret barrel pointing at opponent
            opp = fighters[1 - idx]
            if ko_frame is None:
                ang = math.atan2(opp["y"] - fg["y"], opp["x"] - fg["x"])
                tx = fx + math.cos(ang) * (fighter_r + 22)
                ty = fy + math.sin(ang) * (fighter_r + 22)
                draw.line([(fx, fy), (tx, ty)], fill=(fg["col"][0], fg["col"][1], fg["col"][2], 220), width=18)
                draw.line([(fx, fy), (tx, ty)], fill=(255, 255, 255, 255), width=7)

            img.paste(fg["disc"], (fx - disc_half, fy - disc_half), fg["disc"])

            if fg["flash"] > 0.15:
                draw.ellipse([fx - fighter_r, fy - fighter_r, fx + fighter_r, fy + fighter_r], fill=(255, 255, 255, int(fg["flash"] * 175)))
            if fg["shield"] > 0:
                draw.ellipse([fx - fighter_r - 16, fy - fighter_r - 16, fx + fighter_r + 16, fy + fighter_r + 16], outline=(0, 235, 255, 225), width=6)

        # Sparks & Floating damage/powerup text
        for (px, py, _, _, pc, life, ml, sz) in particles:
            pa = int(255 * (life / max(1, ml)))
            draw.ellipse([px + sx_o - sz, py + sy_o - sz, px + sx_o + sz, py + sy_o + sz], fill=(pc[0], pc[1], pc[2], pa))

        for (tx, ty, _, txt, tc, life) in pop_texts:
            a = int(min(255, life * 8))
            tb = draw.textbbox((0, 0), txt, font=font_md)
            draw.text((tx - (tb[2] - tb[0]) / 2, ty), txt, font=font_md, fill=(tc[0], tc[1], tc[2], a))

        # ==================== TOP VERSUS HUD & HP BARS ====================
        # Fighter A (Left) VS Fighter B (Right)
        title_a = fighters[0]["name"]
        title_b = fighters[1]["name"]
        draw.text((70, 215), title_a, font=font_lg, fill=(col_a[0], col_a[1], col_a[2], 255))
        tb_b = draw.textbbox((0, 0), title_b, font=font_lg)
        draw.text((W - 70 - (tb_b[2] - tb_b[0]), 215), title_b, font=font_lg, fill=(col_b[0], col_b[1], col_b[2], 255))

        tb_vs = draw.textbbox((0, 0), "VS", font=font_md)
        draw.text((W // 2 - (tb_vs[2] - tb_vs[0]) // 2, 225), "VS", font=font_md, fill=(255, 255, 255, 220))

        # HP Bars + Numeric HP
        bar_w = 390
        # Left HP bar (A)
        draw.rounded_rectangle([70, 278, 70 + bar_w, 306], radius=10, fill=(24, 30, 48, 220))
        fa_w = int(bar_w * (fighters[0]["hp"] / max_hp))
        if fa_w > 8:
            draw.rounded_rectangle([70, 278, 70 + fa_w, 306], radius=10, fill=(col_a[0], col_a[1], col_a[2], 255))
        draw.text((70, 316), f"HP {fighters[0]['hp']}/{max_hp}", font=font_sm, fill=(220, 232, 250, 230))

        # Right HP bar (B)
        rx0 = W - 70 - bar_w
        draw.rounded_rectangle([rx0, 278, rx0 + bar_w, 306], radius=10, fill=(24, 30, 48, 220))
        fb_w = int(bar_w * (fighters[1]["hp"] / max_hp))
        if fb_w > 8:
            draw.rounded_rectangle([rx0 + bar_w - fb_w, 278, rx0 + bar_w, 306], radius=10, fill=(col_b[0], col_b[1], col_b[2], 255))
        hp_b_txt = f"HP {fighters[1]['hp']}/{max_hp}"
        tbhb = draw.textbbox((0, 0), hp_b_txt, font=font_sm)
        draw.text((W - 70 - (tbhb[2] - tbhb[0]), 316), hp_b_txt, font=font_sm, fill=(220, 232, 250, 230))

        # Winner Banner Overlay after KO!
        if ko_frame is not None and winner_idx is not None:
            w_fg = fighters[winner_idx]
            win_txt = f"WINNER: {w_fg['name']}!"
            tbw = draw.textbbox((0, 0), win_txt, font=font_xl)
            bw = tbw[2] - tbw[0] + 76
            bh = 112
            bx0 = W // 2 - bw // 2
            by0 = 415
            draw.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=24, fill=(10, 14, 24, 230), outline=(w_fg["col"][0], w_fg["col"][1], w_fg["col"][2], 255), width=5)
            draw.text((W // 2 - (tbw[2] - tbw[0]) // 2, by0 + 22), win_txt, font=font_xl, fill=(255, 255, 255, 255))

        ff_proc.stdin.write(img.tobytes())

        if frame % 180 == 0:
            print(f"PROGRESS {int(100 * frame / max_frames)}", flush=True)

    ff_proc.stdin.close()
    ff_err = ff_proc.stderr.read().decode("utf-8", errors="replace")
    ff_proc.wait()
    if ff_proc.returncode != 0:
        raise RuntimeError(f"FFmpeg battle encode failed: {ff_err[-500:]}")

    # ==================== SYNCED BATTLE AUDIO ====================
    print("PROGRESS 92 audio", flush=True)
    actual_dur = frame_rendered / FPS
    sr = 48000
    mix = np.zeros((int((actual_dur + 0.3) * sr), 2), dtype=np.float32)

    sfx_impact = load_wav_48k(sfx_dir, "burst_impact")
    sfx_beep = load_wav_48k(sfx_dir, "laser_beep")
    sfx_click = load_wav_48k(sfx_dir, "bounce_click")
    sfx_pluck = load_wav_48k(sfx_dir, "burst_pluck")
    sfx_boom = load_wav_48k(sfx_dir, "shatter_boom")

    for (f_i, who, pan) in shot_events:
        pos = int((f_i / FPS) * sr)
        pitch = 1.15 if who == 0 else 0.92
        add_stereo(mix, resample_pitch(sfx_beep, pitch), pos, gain=0.14, pan=pan * 0.6)

    for (f_i, pan) in bounce_events:
        pos = int((f_i / FPS) * sr)
        add_stereo(mix, sfx_click, pos, gain=0.18, pan=pan * 0.6)

    for (f_i, who) in power_events:
        pos = int((f_i / FPS) * sr)
        add_stereo(mix, resample_pitch(sfx_pluck, 1.25), pos, gain=0.38, pan=0.0)
        add_stereo(mix, synth_tone(659.25, 0.22, sr), pos, gain=0.22, pan=0.0)
        add_stereo(mix, synth_tone(880.0, 0.26, sr), pos + 3200, gain=0.22, pan=0.0)

    for (f_i, tgt_i, pan) in hit_events:
        pos = int((f_i / FPS) * sr)
        add_stereo(mix, synth_sub_drop(120.0, 42.0, 0.28, sr), pos, gain=0.48, pan=pan * 0.4)
        add_stereo(mix, resample_pitch(sfx_impact, 0.95 if tgt_i == 0 else 1.08), pos, gain=0.45, pan=pan * 0.5)

    if ko_frame is not None:
        ko_s = int((ko_frame / FPS) * sr)
        add_stereo(mix, synth_sub_drop(150.0, 30.0, 1.35, sr), ko_s, gain=0.82, pan=0.0)
        add_stereo(mix, sfx_boom, ko_s, gain=0.72, pan=0.0)
        # Victory fanfare chord!
        for step, freq in enumerate([523.25, 659.25, 783.99, 1046.50]):
            add_stereo(mix, synth_tone(freq, 0.55, sr), ko_s + 9600 + step * 3800, gain=0.26, pan=-0.3 + step * 0.2)

    mix = np.tanh(mix * 1.15) * 0.92
    audio_wav = work_dir / "battle_audio.wav"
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
    print(f"DONE {out_mp4} winner={fighters[winner_idx]['name'] if winner_idx is not None else 'NONE'}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: emblem_battle.py <spec.json>", file=sys.stderr)
        sys.exit(1)
    with open(sys.argv[1], "r", encoding="utf-8-sig") as f:
        render_battle(json.load(f))
