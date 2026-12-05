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


def load_font(size: int):
    for p in (
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\impact.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def load_condensed_font(size: int):
    for p in (
        r"C:\Windows\Fonts\impact.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def clean_name(raw: str) -> str:
    s = str(raw or "").strip()
    s = re.sub(r"^(?:the\s+)?(?:flag\s+of\s+(?:the\s+)?|flag\s+|logo\s+of\s+|crest\s+of\s+|bayra[gğ][ıi]\s+|armas[ıi]\s+)", "", s, flags=re.I)
    s = re.sub(r"\s+(?:flag|bayra[gğ][ıi]|armas[ıi]|logo|crest)$", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def make_flag_circle(img_path: str, radius: int, with_eyes: bool = False, ring_rgb=None, is_country: bool = True) -> Image.Image:
    pad = 8 if ring_rgb else 2
    size = (radius + pad) * 2
    s2 = size * 2
    r2 = radius * 2
    c = s2 // 2

    canvas = Image.new("RGBA", (s2, s2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    if ring_rgb:
        draw.ellipse([c - r2 - 12, c - r2 - 12, c + r2 + 12, c + r2 + 12], fill=(ring_rgb[0], ring_rgb[1], ring_rgb[2], 95))
        draw.ellipse([c - r2 - 5, c - r2 - 5, c + r2 + 5, c + r2 + 5], fill=(ring_rgb[0], ring_rgb[1], ring_rgb[2], 210))

    d2 = r2 * 2
    if img_path and os.path.exists(img_path):
        try:
            src = Image.open(img_path).convert("RGBA")
            if is_country:
                sw, sh = src.size
                sc = max(d2 / max(1, sw), d2 / max(1, sh))
                nw, nh = max(1, int(sw * sc)), max(1, int(sh * sc))
                src = src.resize((nw, nh), Image.Resampling.LANCZOS)
                src = src.crop(((nw - d2) // 2, (nh - d2) // 2, (nw - d2) // 2 + d2, (nh - d2) // 2 + d2))
            else:
                pad_in = int(d2 * 0.14)
                src.thumbnail((d2 - pad_in * 2, d2 - pad_in * 2), Image.Resampling.LANCZOS)
                bg = Image.new("RGBA", (d2, d2), (242, 246, 255, 255))
                bg.paste(src, ((d2 - src.width) // 2, (d2 - src.height) // 2), src)
                src = bg
            mask = Image.new("L", (d2, d2), 0)
            ImageDraw.Draw(mask).ellipse([0, 0, d2 - 1, d2 - 1], fill=255)
            canvas.paste(src, (c - r2, c - r2), mask)
        except Exception:
            draw.ellipse([c - r2, c - r2, c + r2, c + r2], fill=(90, 140, 220, 255))
    else:
        draw.ellipse([c - r2, c - r2, c + r2, c + r2], fill=(90, 140, 220, 255))

    # Crisp rim outline
    draw.ellipse([c - r2, c - r2, c + r2, c + r2], outline=(255, 255, 255, 210), width=4)

    # Cute expressive countryball eyes (matches 1000149959 & 1000149963!)
    if with_eyes:
        ex_off = int(r2 * 0.28)
        ey = c - int(r2 * 0.08)
        ew = max(5, int(r2 * 0.20))
        eh = max(6, int(r2 * 0.25))
        for side in (-1, 1):
            ex = c + side * ex_off
            draw.ellipse([ex - ew, ey - eh, ex + ew, ey + eh], fill=(255, 255, 255, 255), outline=(15, 18, 28, 255), width=3)
            pr = max(2, int(ew * 0.48))
            draw.ellipse([ex - pr + 1, ey - pr + 1, ex + pr + 1, ey + pr + 1], fill=(12, 14, 20, 255))

    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def ensure_sfx(sfx_dir: Path):
    sfx_dir.mkdir(parents=True, exist_ok=True)
    for recipe, name in [
        ("impact", "burst_impact"),
        ("pluck", "burst_pluck"),
        ("click", "bounce_click"),
        ("explosion", "shatter_boom"),
        ("whoosh", "burst_whoosh"),
        ("beep", "laser_beep"),
    ]:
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


def synth_harp(freq: float, dur: float = 0.24, sr: int = 48000) -> np.ndarray:
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    env = np.exp(-t * 14.0) * (1.0 - np.exp(-t * 1000.0))
    tone = (
        0.65 * np.sin(2 * np.pi * freq * t)
        + 0.24 * np.sin(4 * np.pi * freq * t) * np.exp(-t * 22.0)
        + 0.11 * np.sin(6 * np.pi * freq * t) * np.exp(-t * 36.0)
    )
    return (tone * env).astype(np.float32)


def synth_bubble_pop(freq: float = 520.0, sr: int = 48000) -> np.ndarray:
    dur = 0.09
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    f = freq * (1.0 + 1.45 * (t / dur))
    ph = 2 * np.pi * np.cumsum(f) / sr
    env = np.exp(-t * 38.0) * (1.0 - np.exp(-t * 1400.0))
    return (np.sin(ph) * env).astype(np.float32)


def synth_sub(f0: float, f1: float, dur: float, sr: int = 48000) -> np.ndarray:
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    f = f0 * ((f1 / f0) ** (t / max(0.01, dur)))
    ph = 2 * np.pi * np.cumsum(f) / sr
    env = np.exp(-t * (4.5 / max(0.12, dur))) * (1.0 - np.exp(-t * 240.0))
    return (np.sin(ph) * env).astype(np.float32)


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


def mux_final(video_only: Path, mix: np.ndarray, out_mp4: Path, work_dir: Path, sr: int = 48000):
    mix = np.tanh(mix * 1.15) * 0.92
    audio_wav = work_dir / "audio_48k.wav"
    with wave.open(str(audio_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())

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


def dist_point_to_segment(px, py, ax, ay, bx, by):
    abx, aby = bx - ax, by - ay
    ab2 = abx * abx + aby * aby
    if ab2 < 1e-8:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / ab2))
    return math.hypot(px - (ax + t * abx), py - (ay + t * aby))


# ==============================================================================
# FORMAT 1: FLAG WARS — LAST FLAG WITH STRINGS WINS (Matches 1000149942!)
# ==============================================================================
def render_string_wars(spec: dict):
    seed = int(spec.get("seed", 142))
    random.seed(seed)
    np.random.seed(seed)

    work_dir = Path(spec["work_dir"])
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = Path(spec["output_mp4"])
    sfx_dir = Path(spec.get("sfx_dir", str(ROOT_DIR / "data" / "sfx_cache")))
    ensure_sfx(sfx_dir)

    fighters_in = spec.get("fighters", [])
    if len(fighters_in) < 3:
        raise ValueError("string_wars needs 3 fighters")
    fighters_in = fighters_in[:3]

    cx, cy = W // 2, 990
    arena_r = 445.0
    ball_r = 34.0

    # Distinct vivid string colors for the 3 countries/teams
    fallback_cols = [(32, 232, 118), (255, 212, 24), (255, 52, 78)]
    colors = []
    for idx, f in enumerate(fighters_in):
        rgb = f.get("primaryRgb") or fallback_cols[idx]
        c = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
        if max(c) < 110 or any(sum(abs(c[k] - prev[k]) for k in range(3)) < 120 for prev in colors):
            c = fallback_cols[idx]
        colors.append(c)

    balls = []
    for idx, f in enumerate(fighters_in):
        ang = math.radians(-50 + idx * 120)
        # Start each fighter with 56 glowing strings anchored around its wall arc for ~32-42s epic battle!
        anchors = []
        for s_i in range(56):
            a_ang = ang - 0.56 + (1.12 * s_i / 55.0)
            anchors.append((cx + math.cos(a_ang) * arena_r, cy + math.sin(a_ang) * arena_r))
        vel_ang = ang + math.pi + random.uniform(-0.55, 0.55)
        spd = 480.0
        balls.append({
            "name": clean_name(f["name"]).upper(),
            "x": cx + math.cos(ang) * (arena_r - ball_r - 25),
            "y": cy + math.sin(ang) * (arena_r - ball_r - 25),
            "vx": math.cos(vel_ang) * spd,
            "vy": math.sin(vel_ang) * spd,
            "col": colors[idx],
            "anchors": anchors,
            "alive": True,
            "sprite": make_flag_circle(f.get("imagePath", ""), int(ball_r), with_eyes=False, ring_rgb=colors[idx], is_country=(f.get("kind", "country") == "country")),
            "hud_icon": make_flag_circle(f.get("imagePath", ""), 30, with_eyes=False, ring_rgb=colors[idx], is_country=(f.get("kind", "country") == "country")),
            "hud_dead": make_flag_circle(f.get("imagePath", ""), 30, with_eyes=False, ring_rgb=(90, 95, 108), is_country=(f.get("kind", "country") == "country")).convert("LA").convert("RGBA"),
        })

    sp_half = balls[0]["sprite"].size[0] // 2
    hi_half = balls[0]["hud_icon"].size[0] // 2
    font_title = load_condensed_font(68)
    font_sub = load_font(34)
    font_num = load_font(54)
    font_win = load_condensed_font(76)

    particles = []
    shockwaves = []
    cut_events = []    # (frame, pan, pitch_idx)
    wall_events = []   # (frame, pan)
    elim_events = []   # (frame, name)
    status_banner = ("Last flag with strings wins", (200, 212, 232), 0)
    win_frame = None
    winner = None

    max_frames = int(46.0 * FPS)
    dt = 1.0 / FPS
    rendered = 0
    cut_sound_cd = -10

    video_only = work_dir / "sw_video.mp4"
    ff_proc = subprocess.Popen(
        [FFMPEG_BIN, "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(video_only)],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )

    for frame in range(max_frames):
        if win_frame is not None and frame - win_frame >= int(2.8 * FPS):
            break
        rendered = frame + 1
        t_sec = frame / FPS

        alive_balls = [b for b in balls if b["alive"]]
        if len(alive_balls) == 1 and win_frame is None:
            win_frame = frame
            winner = alive_balls[0]
            status_banner = (f"{winner['name']} WINS!", winner["col"], 999)
            elim_events.append((frame, "WIN"))

        # Move alive balls
        for b in balls:
            if not b["alive"]:
                continue
            b["vy"] += 260.0 * dt
            # Keep lively speed
            sp = math.hypot(b["vx"], b["vy"])
            target_sp = 510.0 + min(220.0, t_sec * 8.0)
            if sp > 1.0:
                sc = (sp * 0.96 + target_sp * 0.04) / sp
                b["vx"] *= sc
                b["vy"] *= sc
            b["x"] += b["vx"] * dt
            b["y"] += b["vy"] * dt

            dx, dy = b["x"] - cx, b["y"] - cy
            d = math.hypot(dx, dy)
            if d > arena_r - ball_r and d > 1e-4:
                nx, ny = -dx / d, -dy / d
                b["x"] = cx - nx * (arena_r - ball_r)
                b["y"] = cy - ny * (arena_r - ball_r)
                vn = b["vx"] * nx + b["vy"] * ny
                if vn < 0:
                    b["vx"] -= 2.0 * vn * nx
                    b["vy"] -= 2.0 * vn * ny
                    # Slight angle perturbation so it never gets stuck in a static orbit
                    ang_v = math.atan2(b["vy"], b["vx"]) + random.uniform(-0.14, 0.14)
                    sp_v = math.hypot(b["vx"], b["vy"])
                    b["vx"], b["vy"] = math.cos(ang_v) * sp_v, math.sin(ang_v) * sp_v
                # Attach +2 new strings at wall bounce point (keeps momentum alive for 30-42s!)
                if win_frame is None and len(b["anchors"]) < 74 and (t_sec < 30.0):
                    wx = cx + (dx / d) * arena_r
                    wy = cy + (dy / d) * arena_r
                    b["anchors"].append((wx, wy))
                    if len(b["anchors"]) < 74:
                        a2 = math.atan2(dy, dx) + random.uniform(-0.08, 0.08)
                        b["anchors"].append((cx + math.cos(a2) * arena_r, cy + math.sin(a2) * arena_r))
                wall_events.append((frame, dx / arena_r))

        # Ball-ball elastic bounce
        for i in range(len(balls)):
            if not balls[i]["alive"]:
                continue
            for j in range(i + 1, len(balls)):
                if not balls[j]["alive"]:
                    continue
                dx = balls[j]["x"] - balls[i]["x"]
                dy = balls[j]["y"] - balls[i]["y"]
                d = math.hypot(dx, dy)
                if 1e-4 < d < ball_r * 2:
                    nx, ny = dx / d, dy / d
                    ov = (ball_r * 2 - d) * 0.5
                    balls[i]["x"] -= nx * ov; balls[i]["y"] -= ny * ov
                    balls[j]["x"] += nx * ov; balls[j]["y"] += ny * ov
                    vn = (balls[j]["vx"] - balls[i]["vx"]) * nx + (balls[j]["vy"] - balls[i]["vy"]) * ny
                    if vn < 0:
                        balls[i]["vx"] += vn * nx; balls[i]["vy"] += vn * ny
                        balls[j]["vx"] -= vn * nx; balls[j]["vy"] -= vn * ny

        # THE STRING-CUTTING MECHANIC! When ball A crosses ball B's strings -> SNAP!
        # Cut sequentially (max 1-2 strings per 6-frame window) for musical harp arpeggio & ~32-42s drama!
        if win_frame is None:
            for cutter in balls:
                if not cutter["alive"]:
                    continue
                if frame - cutter.get("cut_cd", -10) < 6:
                    continue
                max_cuts_now = 1 if t_sec < 26.0 else 2
                did_cut = False
                for victim in balls:
                    if victim is cutter or not victim["alive"]:
                        continue
                    kept = []
                    cut_count = 0
                    for (ax, ay) in victim["anchors"]:
                        if cut_count < max_cuts_now and dist_point_to_segment(cutter["x"], cutter["y"], ax, ay, victim["x"], victim["y"]) < ball_r * 0.98:
                            cut_count += 1
                            did_cut = True
                            # Spawn glowing snap sparks right at cut point!
                            for _ in range(4):
                                pa = random.uniform(0, 2 * math.pi)
                                ps = random.uniform(120, 420)
                                particles.append([cutter["x"], cutter["y"], math.cos(pa) * ps, math.sin(pa) * ps, victim["col"], 22, 22, 4])
                        else:
                            kept.append((ax, ay))
                    if cut_count > 0:
                        victim["anchors"] = kept
                        if frame - cut_sound_cd >= 2:
                            cut_events.append((frame, (cutter["x"] - cx) / arena_r, len(kept)))
                            cut_sound_cd = frame
                        if len(victim["anchors"]) == 0:
                            victim["alive"] = False
                            shockwaves.append([victim["x"], victim["y"], 20.0, 220.0, victim["col"], 255.0])
                            for _ in range(42):
                                pa = random.uniform(0, 2 * math.pi)
                                ps = random.uniform(180, 680)
                                particles.append([victim["x"], victim["y"], math.cos(pa) * ps, math.sin(pa) * ps, victim["col"], 36, 36, random.randint(3, 7)])
                            status_banner = (f"{victim['name']} IS OUT", (255, 58, 76), 130)
                            elim_events.append((frame, victim["name"]))
                if did_cut:
                    cutter["cut_cd"] = frame

            # Sudden-death accelerator if still >1 alive after 36s so every video has a decisive winner!
            if t_sec > 36.0 and frame % 10 == 0:
                alive_now = [b for b in balls if b["alive"]]
                if len(alive_now) > 1:
                    weakest = min(alive_now, key=lambda x: len(x["anchors"]))
                    if weakest["anchors"]:
                        weakest["anchors"].pop()
                        cut_events.append((frame, 0.0, len(weakest["anchors"])))
                        if len(weakest["anchors"]) == 0:
                            weakest["alive"] = False
                            shockwaves.append([weakest["x"], weakest["y"], 20.0, 240.0, weakest["col"], 255.0])
                            status_banner = (f"{weakest['name']} IS OUT", (255, 58, 76), 130)
                            elim_events.append((frame, weakest["name"]))

        if status_banner[2] > 0 and win_frame is None:
            rem = status_banner[2] - 1
            status_banner = (status_banner[0], status_banner[1], rem) if rem > 0 else ("Last flag with strings wins", (200, 212, 232), 0)

        particles = [[x + pvx * dt, y + pvy * dt, pvx, pvy + 220 * dt, c, l - 1, ml, sz] for (x, y, pvx, pvy, c, l, ml, sz) in particles if l > 1]
        shockwaves = [[x, y, r + (mr - r) * 0.16 + 10, mr, c, a * 0.87] for (x, y, r, mr, c, a) in shockwaves if a > 12]

        # Render pitch-black OLED frame!
        img = Image.new("RGB", (W, H), (0, 0, 0))
        draw = ImageDraw.Draw(img, "RGBA")

        # Top Title & Status
        tb = draw.textbbox((0, 0), "FLAG WARS", font=font_title)
        draw.text((W // 2 - (tb[2] - tb[0]) // 2, 280), "FLAG WARS", font=font_title, fill=(255, 255, 255, 255))

        sub_txt, sub_col, _ = status_banner
        f_sub = font_win if win_frame is not None else font_sub
        tbs = draw.textbbox((0, 0), sub_txt, font=f_sub)
        draw.text((W // 2 - (tbs[2] - tbs[0]) // 2, 370), sub_txt, font=f_sub, fill=(sub_col[0], sub_col[1], sub_col[2], 255))

        # Draw all glowing laser strings (crisp luminous fan lines!)
        for b in balls:
            if not b["alive"]:
                continue
            bc = b["col"]
            bxp, byp = b["x"], b["y"]
            for (ax, ay) in b["anchors"]:
                draw.line([(ax, ay), (bxp, byp)], fill=(bc[0], bc[1], bc[2], 145), width=3)

        # Crisp white circle boundary
        rr = int(arena_r)
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(245, 248, 255, 255), width=5)

        # Shockwaves & sparks
        for (swx, swy, swr, _, swc, swa) in shockwaves:
            ir = int(swr)
            draw.ellipse([swx - ir, swy - ir, swx + ir, swy + ir], outline=(swc[0], swc[1], swc[2], int(swa)), width=5)
        for (px, py, _, _, pc, l, ml, sz) in particles:
            draw.ellipse([px - sz, py - sz, px + sz, py + sz], fill=(pc[0], pc[1], pc[2], int(255 * l / max(1, ml))))

        # Draw alive flag orbs
        for b in balls:
            if b["alive"]:
                img.paste(b["sprite"], (int(b["x"]) - sp_half, int(b["y"]) - sp_half), b["sprite"])

        # Bottom Live Flag Counters (matches 1000149942!)
        xs = [250, 540, 830]
        for idx, b in enumerate(balls):
            icon = b["hud_icon"] if b["alive"] else b["hud_dead"]
            img.paste(icon, (xs[idx] - hi_half, 1545 - hi_half), icon)
            val_txt = str(len(b["anchors"])) if b["alive"] else "OUT"
            val_col = b["col"] if b["alive"] else (120, 126, 138)
            tbv = draw.textbbox((0, 0), val_txt, font=font_num)
            draw.text((xs[idx] - (tbv[2] - tbv[0]) // 2, 1600), val_txt, font=font_num, fill=(val_col[0], val_col[1], val_col[2], 255))

        ff_proc.stdin.write(img.tobytes())
        if frame % 180 == 0:
            print(f"PROGRESS {int(100 * frame / max_frames)}", flush=True)

    ff_proc.stdin.close()
    ff_proc.wait()

    # Synced Harp/Kalimba String-Cut Audio!
    print("PROGRESS 92 audio", flush=True)
    sr = 48000
    mix = np.zeros((int((rendered / FPS + 0.3) * sr), 2), dtype=np.float32)
    scale = [329.63, 392.00, 440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50, 1174.66]
    sfx_boom = load_wav_48k(sfx_dir, "shatter_boom")
    sfx_impact = load_wav_48k(sfx_dir, "burst_impact")

    for (f_i, pan) in wall_events:
        add_stereo(mix, synth_sub(95.0, 48.0, 0.14, sr), int((f_i / FPS) * sr), gain=0.22, pan=pan * 0.5)

    for (f_i, pan, rem_cnt) in cut_events:
        freq = scale[min(len(scale) - 1, max(0, (50 - rem_cnt) // 5))]
        add_stereo(mix, synth_harp(freq, 0.22, sr), int((f_i / FPS) * sr), gain=0.28, pan=pan * 0.65)

    for (f_i, tag) in elim_events:
        pos = int((f_i / FPS) * sr)
        if tag == "WIN":
            for st, fr in enumerate([523.25, 659.25, 783.99, 1046.50]):
                add_stereo(mix, synth_harp(fr, 0.7, sr), pos + st * 3200, gain=0.32, pan=-0.3 + st * 0.2)
        else:
            add_stereo(mix, synth_sub(130.0, 34.0, 0.65, sr), pos, gain=0.65, pan=0.0)
            if len(sfx_impact) > 0:
                add_stereo(mix, sfx_impact, pos, gain=0.55, pan=0.0)
            elif len(sfx_boom) > 0:
                add_stereo(mix, sfx_boom, pos, gain=0.45, pan=0.0)

    print("PROGRESS 96 mastering", flush=True)
    mux_final(video_only, mix, out_mp4, work_dir, sr)
    print(f"DONE {out_mp4} winner={winner['name'] if winner else 'NONE'}", flush=True)


# ==============================================================================
# FORMAT 2: LAST ONE INSIDE IS OUT — ROTATING RING (Matches 1000149959!)
# ==============================================================================
def render_ring_elimination(spec: dict):
    seed = int(spec.get("seed", 259))
    random.seed(seed)
    np.random.seed(seed)

    work_dir = Path(spec["work_dir"])
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = Path(spec["output_mp4"])
    ep_num = int(spec.get("episode_num", random.randint(12, 88)))
    flags_pack = spec.get("flags", [])
    if len(flags_pack) < 12:
        raise ValueError("ring_elimination needs flags pack")

    random.shuffle(flags_pack)
    selected = flags_pack[:64]

    cx, cy = W // 2, 1015
    ring_r = 455.0
    ball_r = 25.0
    gap_rad = math.radians(16.0)

    balls = []
    for idx, fl in enumerate(selected):
        ang = random.uniform(0, 2 * math.pi)
        rr = random.uniform(25.0, ring_r - 75.0)
        balls.append({
            "name": clean_name(fl["name"]).upper(),
            "path": fl["path"],
            "x": cx + math.cos(ang) * rr,
            "y": cy + math.sin(ang) * rr,
            "vx": random.uniform(-140, 140),
            "vy": random.uniform(-80, 80),
            "escaped": False,
            "sprite": make_flag_circle(fl["path"], int(ball_r), with_eyes=True),
            "mini": make_flag_circle(fl["path"], 16, with_eyes=False),
        })

    sp_half = balls[0]["sprite"].size[0] // 2
    font_h1 = load_condensed_font(78)
    font_h2 = load_font(30)
    font_h3 = load_font(26)
    font_sm = load_font(22)
    font_tag = load_font(20)
    font_elim = load_condensed_font(74)

    pop_events = []
    final8 = None
    loser = None
    end_frame = None
    last_escape_frame = -30
    ring_ang = math.radians(115)

    max_frames = int(46.0 * FPS)
    dt = 1.0 / FPS
    substeps = 2
    sub_dt = dt / substeps
    rendered = 0
    cell_size = int(ball_r * 2.15)
    min_d = ball_r * 2.0
    min_d2 = min_d * min_d

    video_only = work_dir / "re_video.mp4"
    ff_proc = subprocess.Popen(
        [FFMPEG_BIN, "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(video_only)],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )

    for frame in range(max_frames):
        if end_frame is not None and frame - end_frame >= int(2.6 * FPS):
            break
        rendered = frame + 1
        t_sec = frame / FPS

        # Rotate ring steadily so gap sweeps through bottom pool
        ring_ang += 1.95 * dt

        inside_list = [b for b in balls if not b["escaped"]]
        if len(inside_list) <= 8 and final8 is None:
            final8 = list(inside_list)
        if len(inside_list) == 1 and end_frame is None:
            loser = inside_list[0]
            end_frame = frame

        # Ensure decisive finish before 42s if final balls stubbornly bounce
        if end_frame is None and t_sec > 38.0 and frame % 18 == 0 and len(inside_list) > 1:
            inside_list[0]["escaped"] = True
            inside_list[0]["vy"] = 500.0
            pop_events.append((frame, 0.0, len(inside_list)))

        for _ in range(substeps):
            for b in balls:
                b["vy"] += 880.0 * sub_dt
                b["vx"] *= 0.996
                b["vy"] *= 0.996
                b["x"] += b["vx"] * sub_dt
                b["y"] += b["vy"] * sub_dt

            # Spatial hash collisions among inside balls
            grid = {}
            for idx_b, b in enumerate(balls):
                if b["escaped"]:
                    continue
                k = (int(b["x"] // cell_size), int(b["y"] // cell_size))
                grid.setdefault(k, []).append(idx_b)

            for (gx, gy), idxs in grid.items():
                for ox in (-1, 0, 1):
                    for oy in (-1, 0, 1):
                        nidxs = grid.get((gx + ox, gy + oy))
                        if not nidxs:
                            continue
                        for i in idxs:
                            bi = balls[i]
                            for j in nidxs:
                                if j <= i:
                                    continue
                                bj = balls[j]
                                dx, dy = bj["x"] - bi["x"], bj["y"] - bi["y"]
                                d2 = dx * dx + dy * dy
                                if 1e-6 < d2 < min_d2:
                                    d = math.sqrt(d2)
                                    nx, ny = dx / d, dy / d
                                    ov = (min_d - d) * 0.5
                                    bi["x"] -= nx * ov; bi["y"] -= ny * ov
                                    bj["x"] += nx * ov; bj["y"] += ny * ov
                                    vn = (bj["vx"] - bi["vx"]) * nx + (bj["vy"] - bi["vy"]) * ny
                                    if vn < 0:
                                        imp = -0.78 * vn
                                        bi["vx"] -= imp * nx; bi["vy"] -= imp * ny
                                        bj["vx"] += imp * nx; bj["vy"] += imp * ny

            # Ring boundary + gap escape check
            for b in balls:
                if b["escaped"]:
                    continue
                dx, dy = b["x"] - cx, b["y"] - cy
                d = math.hypot(dx, dy)
                if d > ring_r - ball_r and d > 1e-4:
                    ang = math.atan2(dy, dx)
                    diff = (ang - ring_ang + math.pi) % (2 * math.pi) - math.pi
                    can_escape = (frame - last_escape_frame >= (26 if t_sec < 26.0 else 12))
                    if end_frame is None and can_escape and abs(diff) < gap_rad * 0.54 and len([x for x in balls if not x["escaped"]]) > 1:
                        b["escaped"] = True
                        b["vy"] = max(b["vy"], 220.0)
                        last_escape_frame = frame
                        pop_events.append((frame, dx / ring_r, sum(1 for x in balls if x["escaped"])))
                    else:
                        nx, ny = -dx / d, -dy / d
                        b["x"] = cx - nx * (ring_r - ball_r)
                        b["y"] = cy - ny * (ring_r - ball_r)
                        vn = b["vx"] * nx + b["vy"] * ny
                        if vn < 0:
                            b["vx"] -= 1.65 * vn * nx
                            b["vy"] -= 1.65 * vn * ny
                            # Subtle tangential drag from rotating ring wall!
                            b["vx"] += -ny * 45.0
                            b["vy"] += nx * 45.0

        # Render pitch-black OLED frame!
        img = Image.new("RGB", (W, H), (0, 0, 0))
        draw = ImageDraw.Draw(img, "RGBA")

        # Bold Header: "LAST ONE INSIDE IS OUT" (OUT in crimson!)
        t1 = "LAST ONE INSIDE IS "
        t2 = "OUT"
        b1 = draw.textbbox((0, 0), t1, font=font_h1)
        b2 = draw.textbbox((0, 0), t2, font=font_h1)
        total_w = (b1[2] - b1[0]) + (b2[2] - b2[0])
        x0 = W // 2 - total_w // 2
        draw.text((x0, 210), t1, font=font_h1, fill=(255, 255, 255, 255))
        draw.text((x0 + (b1[2] - b1[0]), 210), t2, font=font_h1, fill=(255, 48, 66, 255))

        n_in = sum(1 for x in balls if not x["escaped"])
        n_safe = len(balls) - n_in
        sub1 = f"EP {ep_num}  •  {n_in} INSIDE  •  {n_safe} SAFE"
        bs1 = draw.textbbox((0, 0), sub1, font=font_h2)
        draw.text((W // 2 - (bs1[2] - bs1[0]) // 2, 314), sub1, font=font_h2, fill=(185, 195, 212, 255))

        sub2 = "FAVORİ ÜLKENİ YORUMA YAZ!"
        bs2 = draw.textbbox((0, 0), sub2, font=font_h3)
        draw.text((W // 2 - (bs2[2] - bs2[0]) // 2, 366), sub2, font=font_h3, fill=(235, 240, 250, 235))

        # Rotating White Ring with Gap
        rr = int(ring_r)
        if end_frame is None:
            st_deg = math.degrees(ring_ang + gap_rad * 0.5)
            en_deg = math.degrees(ring_ang + 2 * math.pi - gap_rad * 0.5)
            draw.arc([cx - rr, cy - rr, cx + rr, cy + rr], start=0, end=360, fill=(45, 48, 56, 120), width=8)
            draw.arc([cx - rr, cy - rr, cx + rr, cy + rr], start=st_deg, end=en_deg, fill=(250, 252, 255, 255), width=9)
        else:
            draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(255, 255, 255, 255), width=8)

        # Draw Countryballs!
        if end_frame is None:
            for b in balls:
                if -60 < b["y"] < H + 60:
                    img.paste(b["sprite"], (int(b["x"]) - sp_half, int(b["y"]) - sp_half), b["sprite"])
                    # Show floating name tag when <= 4 flags remain!
                    if not b["escaped"] and n_in <= 4:
                        tb = draw.textbbox((0, 0), b["name"], font=font_tag)
                        draw.text((b["x"] - (tb[2] - tb[0]) / 2, b["y"] - ball_r - 26), b["name"], font=font_tag, fill=(255, 255, 255, 245))
        elif loser is not None:
            # Big Dramatic Eliminated Country Reveal inside center circle!
            try:
                big_flag = Image.open(loser["path"]).convert("RGBA")
                big_flag.thumbnail((340, 220), Image.Resampling.LANCZOS)
                img.paste(big_flag, (cx - big_flag.width // 2, cy - 175), big_flag)
            except Exception:
                pass
            tbn = draw.textbbox((0, 0), loser["name"], font=font_elim)
            draw.text((cx - (tbn[2] - tbn[0]) // 2, cy + 75), loser["name"], font=font_elim, fill=(255, 255, 255, 255))
            tbe = draw.textbbox((0, 0), "ELIMINATED", font=font_h1)
            draw.text((cx - (tbe[2] - tbe[0]) // 2, cy + 165), "ELIMINATED", font=font_h1, fill=(255, 48, 66, 255))

        # Bottom Final-8 Live Checklist Grid (matches 1000149959!)
        if final8 is not None:
            cols = 4
            cw, ch = 236, 56
            gx0 = (W - (cols * cw + (cols - 1) * 14)) // 2
            gy0 = 1560
            for i, fb in enumerate(final8[:8]):
                r_i, c_i = divmod(i, cols)
                x_box = gx0 + c_i * (cw + 14)
                y_box = gy0 + r_i * (ch + 14)
                is_elim = (end_frame is not None and fb is loser)
                border_c = (255, 52, 70, 255) if is_elim else ((32, 220, 120, 220) if fb["escaped"] else (85, 92, 110, 180))
                draw.rounded_rectangle([x_box, y_box, x_box + cw, y_box + ch], radius=10, fill=(14, 16, 22, 235), outline=border_c, width=2)
                img.paste(fb["mini"], (x_box + 8, y_box + 10), fb["mini"])
                draw.text((x_box + 50, y_box + 16), fb["name"][:10], font=font_sm, fill=(240, 244, 252, 255))
                if fb["escaped"]:
                    draw.rounded_rectangle([x_box + cw - 34, y_box + 14, x_box + cw - 8, y_box + 40], radius=6, fill=(22, 198, 102, 255))
                    # Crisp vector checkmark (never tofu box!)
                    cx_k, cy_k = x_box + cw - 21, y_box + 27
                    draw.line([(cx_k - 7, cy_k), (cx_k - 2, cy_k + 5), (cx_k + 7, cy_k - 6)], fill=(255, 255, 255, 255), width=3)

        ff_proc.stdin.write(img.tobytes())
        if frame % 180 == 0:
            print(f"PROGRESS {int(100 * frame / max_frames)}", flush=True)

    ff_proc.stdin.close()
    ff_proc.wait()

    print("PROGRESS 92 audio", flush=True)
    sr = 48000
    mix = np.zeros((int((rendered / FPS + 0.3) * sr), 2), dtype=np.float32)
    for (f_i, pan, idx_esc) in pop_events:
        freq = 360.0 + (idx_esc % 12) * 42.0
        add_stereo(mix, synth_bubble_pop(freq, sr), int((f_i / FPS) * sr), gain=0.28, pan=pan * 0.6)
    if end_frame is not None:
        pos = int((end_frame / FPS) * sr)
        add_stereo(mix, synth_sub(140.0, 38.0, 0.9, sr), pos, gain=0.72, pan=0.0)

    print("PROGRESS 96 mastering", flush=True)
    mux_final(video_only, mix, out_mp4, work_dir, sr)
    print(f"DONE {out_mp4} eliminated={loser['name'] if loser else 'NONE'}", flush=True)


# ==============================================================================
# FORMAT 3: LAST ONE INSIDE IS OUT — PORTALS & RAMPS (Matches 1000149963!)
# ==============================================================================
def render_portal_elimination(spec: dict):
    seed = int(spec.get("seed", 363))
    random.seed(seed)
    np.random.seed(seed)

    work_dir = Path(spec["work_dir"])
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = Path(spec["output_mp4"])
    ep_num = int(spec.get("episode_num", random.randint(20, 99)))
    flags_pack = spec.get("flags", [])
    if len(flags_pack) < 12:
        raise ValueError("portal_elimination needs flags pack")

    random.shuffle(flags_pack)
    selected = flags_pack[:60]

    ball_r = 24.0
    left_x, right_x = 30.0, W - 30.0
    top_y, bot_y = 520.0, 1735.0
    safe_x1, safe_x2 = W // 2 - 68, W // 2 + 68

    # Slanted ramps + glowing pegs (matches 1000149963!)
    ramps = [
        (left_x, 960.0, 520.0, 1135.0),
        (right_x, 1215.0, 620.0, 1340.0),
        (left_x, 1665.0, safe_x1 - 24, 1742.0),
        (right_x, 1665.0, safe_x2 + 24, 1742.0),
    ]
    pegs = [
        [240.0, 760.0, 34.0, 0.0],
        [540.0, 720.0, 34.0, 0.0],
        [840.0, 780.0, 34.0, 0.0],
        [720.0, 1020.0, 34.0, 0.0],
        [180.0, 1260.0, 34.0, 0.0],
        [520.0, 1390.0, 34.0, 0.0],
        [710.0, 1525.0, 34.0, 0.0],
        [330.0, 1525.0, 34.0, 0.0],
    ]

    balls = []
    for fl in selected:
        balls.append({
            "name": clean_name(fl["name"]).upper(),
            "path": fl["path"],
            "x": random.uniform(left_x + 50, right_x - 50),
            "y": random.uniform(top_y + 45, 920.0),
            "vx": random.uniform(-160, 160),
            "vy": random.uniform(-40, 80),
            "escaped": False,
            "sprite": make_flag_circle(fl["path"], int(ball_r), with_eyes=True),
        })

    sp_half = balls[0]["sprite"].size[0] // 2
    font_h1 = load_condensed_font(78)
    font_h2 = load_font(30)
    font_h3 = load_font(26)
    font_safe = load_condensed_font(44)
    font_tag = load_font(22)
    font_elim = load_condensed_font(74)

    pop_events = []
    warp_events = []
    loser = None
    end_frame = None
    last_safe_frame = -30
    max_frames = int(46.0 * FPS)
    dt = 1.0 / FPS
    substeps = 2
    sub_dt = dt / substeps
    rendered = 0
    cell_size = int(ball_r * 2.15)
    min_d = ball_r * 2.0
    min_d2 = min_d * min_d

    video_only = work_dir / "pe_video.mp4"
    ff_proc = subprocess.Popen(
        [FFMPEG_BIN, "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(video_only)],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )

    for frame in range(max_frames):
        if end_frame is not None and frame - end_frame >= int(2.6 * FPS):
            break
        rendered = frame + 1
        t_sec = frame / FPS

        inside_list = [b for b in balls if not b["escaped"]]
        if len(inside_list) == 1 and end_frame is None:
            loser = inside_list[0]
            end_frame = frame
        if end_frame is None and t_sec > 38.0 and frame % 18 == 0 and len(inside_list) > 1:
            inside_list[0]["escaped"] = True
            inside_list[0]["x"] = W / 2
            inside_list[0]["y"] = bot_y + 20
            pop_events.append((frame, 0.0, len(balls) - len(inside_list)))

        for pg in pegs:
            pg[3] *= 0.85

        for _ in range(substeps):
            for b in balls:
                b["vy"] += 920.0 * sub_dt
                b["vx"] *= 0.996
                b["vy"] *= 0.996
                b["x"] += b["vx"] * sub_dt
                b["y"] += b["vy"] * sub_dt

            grid = {}
            for i, b in enumerate(balls):
                if b["escaped"]:
                    continue
                grid.setdefault((int(b["x"] // cell_size), int(b["y"] // cell_size)), []).append(i)
            for (gx, gy), idxs in grid.items():
                for ox in (-1, 0, 1):
                    for oy in (-1, 0, 1):
                        nidxs = grid.get((gx + ox, gy + oy))
                        if not nidxs:
                            continue
                        for i in idxs:
                            bi = balls[i]
                            for j in nidxs:
                                if j <= i:
                                    continue
                                bj = balls[j]
                                dx, dy = bj["x"] - bi["x"], bj["y"] - bi["y"]
                                d2 = dx * dx + dy * dy
                                if 1e-6 < d2 < min_d2:
                                    d = math.sqrt(d2)
                                    nx, ny = dx / d, dy / d
                                    ov = (min_d - d) * 0.5
                                    bi["x"] -= nx * ov; bi["y"] -= ny * ov
                                    bj["x"] += nx * ov; bj["y"] += ny * ov
                                    vn = (bj["vx"] - bi["vx"]) * nx + (bj["vy"] - bi["vy"]) * ny
                                    if vn < 0:
                                        imp = -0.78 * vn
                                        bi["vx"] -= imp * nx; bi["vy"] -= imp * ny
                                        bj["vx"] += imp * nx; bj["vy"] += imp * ny

            for b in balls:
                if b["escaped"]:
                    continue
                # Side walls
                if b["x"] < left_x + ball_r:
                    b["x"] = left_x + ball_r; b["vx"] = abs(b["vx"]) * 0.82
                elif b["x"] > right_x - ball_r:
                    b["x"] = right_x - ball_r; b["vx"] = -abs(b["vx"]) * 0.82
                if b["y"] < top_y + ball_r:
                    b["y"] = top_y + ball_r; b["vy"] = abs(b["vy"]) * 0.7

                # Pegs
                for pg in pegs:
                    dx, dy = b["x"] - pg[0], b["y"] - pg[1]
                    pr = pg[2] + ball_r
                    d2 = dx * dx + dy * dy
                    if 1e-5 < d2 < pr * pr:
                        d = math.sqrt(d2)
                        nx, ny = dx / d, dy / d
                        b["x"] = pg[0] + nx * pr
                        b["y"] = pg[1] + ny * pr
                        vn = b["vx"] * nx + b["vy"] * ny
                        if vn < 0:
                            b["vx"] -= 1.85 * vn * nx
                            b["vy"] -= 1.85 * vn * ny
                            pg[3] = 1.0

                # Ramps
                for (ax, ay, bx2, by2) in ramps:
                    abx, aby = bx2 - ax, by2 - ay
                    ab2 = abx * abx + aby * aby
                    t = max(0.0, min(1.0, ((b["x"] - ax) * abx + (b["y"] - ay) * aby) / ab2))
                    cpx, cpy = ax + t * abx, ay + t * aby
                    dx, dy = b["x"] - cpx, b["y"] - cpy
                    d = math.hypot(dx, dy)
                    if 1e-4 < d < ball_r + 4.0:
                        nx, ny = dx / d, dy / d
                        b["x"] = cpx + nx * (ball_r + 4.0)
                        b["y"] = cpy + ny * (ball_r + 4.0)
                        vn = b["vx"] * nx + b["vy"] * ny
                        if vn < 0:
                            b["vx"] -= 1.65 * vn * nx
                            b["vy"] -= 1.65 * vn * ny

                # Bottom Exit & Teleport Portals!
                if b["y"] > bot_y - 10:
                    can_safe = (frame - last_safe_frame >= (28 if t_sec < 28.0 else 12))
                    if safe_x1 < b["x"] < safe_x2 and can_safe and end_frame is None and len([x for x in balls if not x["escaped"]]) > 1:
                        b["escaped"] = True
                        b["vy"] = max(b["vy"], 280.0)
                        last_safe_frame = frame
                        pop_events.append((frame, 0.0, sum(1 for x in balls if x["escaped"])))
                    elif safe_x1 < b["x"] < safe_x2:
                        # Bounced back into portal loop for longer suspense!
                        side = -1 if b["x"] < W / 2 else 1
                        b["y"] = bot_y - 18
                        b["vx"] = side * random.uniform(220, 380)
                        b["vy"] = -random.uniform(220, 360)
                    elif b["x"] < safe_x1 and b["y"] > bot_y - 42:
                        # Cyan Left Portal -> Top Left Portal!
                        b["x"] = random.uniform(110, 290)
                        b["y"] = top_y + 38
                        b["vx"] = random.uniform(40, 220)
                        b["vy"] = random.uniform(60, 180)
                        warp_events.append((frame, -0.6))
                    elif b["x"] > safe_x2 and b["y"] > bot_y - 42:
                        # Magenta Right Portal -> Top Right Portal!
                        b["x"] = random.uniform(W - 290, W - 110)
                        b["y"] = top_y + 38
                        b["vx"] = random.uniform(-220, -40)
                        b["vy"] = random.uniform(60, 180)
                        warp_events.append((frame, 0.6))

        # Render frame
        img = Image.new("RGB", (W, H), (0, 0, 0))
        draw = ImageDraw.Draw(img, "RGBA")

        t1, t2 = "LAST ONE INSIDE IS ", "OUT"
        b1 = draw.textbbox((0, 0), t1, font=font_h1)
        b2 = draw.textbbox((0, 0), t2, font=font_h1)
        x0 = W // 2 - ((b1[2] - b1[0]) + (b2[2] - b2[0])) // 2
        draw.text((x0, 200), t1, font=font_h1, fill=(255, 255, 255, 255))
        draw.text((x0 + (b1[2] - b1[0]), 200), t2, font=font_h1, fill=(255, 48, 66, 255))

        n_in = sum(1 for x in balls if not x["escaped"])
        n_safe = len(balls) - n_in
        sub1 = f"EP {ep_num}  •  {n_in} INSIDE  •  {n_safe} SAFE"
        bs1 = draw.textbbox((0, 0), sub1, font=font_h2)
        draw.text((W // 2 - (bs1[2] - bs1[0]) // 2, 304), sub1, font=font_h2, fill=(185, 195, 212, 255))
        sub2 = "FAVORİ ÜLKENİ YORUMA YAZ!"
        bs2 = draw.textbbox((0, 0), sub2, font=font_h3)
        draw.text((W // 2 - (bs2[2] - bs2[0]) // 2, 355), sub2, font=font_h3, fill=(235, 240, 250, 235))

        # Side walls & ramps (turn red at elimination!)
        wall_col = (255, 72, 72, 255) if end_frame is not None else (245, 248, 255, 255)
        draw.line([(left_x, top_y), (left_x, bot_y)], fill=wall_col, width=5)
        draw.line([(right_x, top_y), (right_x, bot_y)], fill=wall_col, width=5)
        for (ax, ay, bx2, by2) in ramps:
            draw.line([(ax, ay), (bx2, by2)], fill=wall_col, width=6)

        # Glowing Cyan (left) & Magenta (right) Teleport Portals!
        for (px, py, pc) in [
            (195, top_y, (0, 212, 255)),
            (195, bot_y - 24, (0, 212, 255)),
            (W - 195, top_y, (255, 48, 192)),
            (W - 195, bot_y - 24, (255, 48, 192)),
        ]:
            draw.ellipse([px - 125, py - 24, px + 125, py + 24], fill=(pc[0], pc[1], pc[2], 70), outline=(pc[0], pc[1], pc[2], 240), width=5)
            draw.ellipse([px - 80, py - 12, px + 80, py + 12], fill=(255, 255, 255, 130))

        # Glowing Green SAFE Zone
        draw.rectangle([safe_x1, bot_y - 10, safe_x2, H], fill=(16, 185, 110, 58))
        tbsf = draw.textbbox((0, 0), "SAFE", font=font_safe)
        draw.text((W // 2 - (tbsf[2] - tbsf[0]) // 2, bot_y + 42), "SAFE", font=font_safe, fill=(102, 245, 175, 255))

        # Glowing Pegs
        for (px, py, pr, glow) in pegs:
            pc = (255, 82, 82) if end_frame is not None else (255, 196, 48)
            if glow > 0.05:
                draw.ellipse([px - pr - 12, py - pr - 12, px + pr + 12, py + pr + 12], fill=(pc[0], pc[1], pc[2], int(glow * 145)))
            draw.ellipse([px - pr, py - pr, px + pr, py + pr], outline=(245, 248, 255, 255) if glow < 0.2 else (pc[0], pc[1], pc[2], 255), width=6)

        # Draw Countryballs
        for b in balls:
            if -60 < b["y"] < H + 60:
                img.paste(b["sprite"], (int(b["x"]) - sp_half, int(b["y"]) - sp_half), b["sprite"])
                if not b["escaped"] and n_in <= 4:
                    tb = draw.textbbox((0, 0), b["name"], font=font_tag)
                    draw.text((b["x"] - (tb[2] - tb[0]) / 2, b["y"] - ball_r - 28), b["name"], font=font_tag, fill=(255, 255, 255, 255))

        # Big Eliminated Overlay when 1 left!
        if end_frame is not None and loser is not None:
            draw.rounded_rectangle([140, 820, W - 140, 1280], radius=28, fill=(8, 10, 18, 235), outline=(255, 52, 72, 255), width=5)
            try:
                bf = Image.open(loser["path"]).convert("RGBA")
                bf.thumbnail((300, 190), Image.Resampling.LANCZOS)
                img.paste(bf, (W // 2 - bf.width // 2, 860), bf)
            except Exception:
                pass
            tbn = draw.textbbox((0, 0), loser["name"], font=font_elim)
            draw.text((W // 2 - (tbn[2] - tbn[0]) // 2, 1075), loser["name"], font=font_elim, fill=(255, 255, 255, 255))
            tbe = draw.textbbox((0, 0), "ELIMINATED", font=font_h1)
            draw.text((W // 2 - (tbe[2] - tbe[0]) // 2, 1165), "ELIMINATED", font=font_h1, fill=(255, 48, 66, 255))

        ff_proc.stdin.write(img.tobytes())
        if frame % 180 == 0:
            print(f"PROGRESS {int(100 * frame / max_frames)}", flush=True)

    ff_proc.stdin.close()
    ff_proc.wait()

    print("PROGRESS 92 audio", flush=True)
    sr = 48000
    mix = np.zeros((int((rendered / FPS + 0.3) * sr), 2), dtype=np.float32)
    for (f_i, pan, idx_esc) in pop_events:
        add_stereo(mix, synth_bubble_pop(380.0 + (idx_esc % 10) * 44.0, sr), int((f_i / FPS) * sr), gain=0.28, pan=pan)
    for (f_i, pan) in warp_events[::2]:
        add_stereo(mix, synth_bubble_pop(260.0, sr), int((f_i / FPS) * sr), gain=0.14, pan=pan)
    if end_frame is not None:
        add_stereo(mix, synth_sub(140.0, 38.0, 0.9, sr), int((end_frame / FPS) * sr), gain=0.72, pan=0.0)

    print("PROGRESS 96 mastering", flush=True)
    mux_final(video_only, mix, out_mp4, work_dir, sr)
    print(f"DONE {out_mp4} eliminated={loser['name'] if loser else 'NONE'}", flush=True)


# ==============================================================================
# FORMAT 4: WEAPON-PICKUP COUNTRYBALL DUEL (Matches 1000149924!)
# ==============================================================================
def draw_heart(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, fill_rgba, outline_rgba):
    pts = []
    for k in range(24):
        t = 2 * math.pi * k / 24
        hx = 16 * (math.sin(t) ** 3)
        hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + hx * size / 18.0, cy + hy * size / 18.0))
    draw.polygon(pts, fill=fill_rgba, outline=outline_rgba)


def draw_cartoon_eyes(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, mood: str = "happy"):
    ex_off = int(r * 0.30)
    ey = cy - int(r * 0.08)
    ew, eh = int(r * 0.22), int(r * 0.26)
    for side in (-1, 1):
        ex = cx + side * ex_off
        draw.ellipse([ex - ew, ey - eh, ex + ew, ey + eh], fill=(255, 255, 255, 255), outline=(10, 12, 18, 255), width=3)
        if mood == "hurt":
            # Dizzy X_X eyes!
            d = int(ew * 0.55)
            draw.line([(ex - d, ey - d), (ex + d, ey + d)], fill=(15, 18, 25, 255), width=4)
            draw.line([(ex + d, ey - d), (ex - d, ey + d)], fill=(15, 18, 25, 255), width=4)
        else:
            pr = max(4, int(ew * 0.45))
            draw.ellipse([ex - pr, ey - pr, ex + pr, ey + pr], fill=(12, 15, 22, 255))
            if mood == "angry":
                # Slanted angry brow
                if side == -1:
                    draw.line([(ex - ew, ey - eh - 2), (ex + ew, ey - eh + 10)], fill=(15, 18, 25, 255), width=6)
                else:
                    draw.line([(ex - ew, ey - eh + 10), (ex + ew, ey - eh - 2)], fill=(15, 18, 25, 255), width=6)


def render_weapon_duel(spec: dict):
    seed = int(spec.get("seed", 424))
    random.seed(seed)
    np.random.seed(seed)

    work_dir = Path(spec["work_dir"])
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = Path(spec["output_mp4"])
    sfx_dir = Path(spec.get("sfx_dir", str(ROOT_DIR / "data" / "sfx_cache")))
    ensure_sfx(sfx_dir)

    fa, fb = spec["fighterA"], spec["fighterB"]
    col_a = tuple(int(x) for x in fa.get("primaryRgb", [32, 220, 100]))
    col_b = tuple(int(x) for x in fb.get("primaryRgb", [80, 185, 255]))
    if sum(abs(col_a[i] - col_b[i]) for i in range(3)) < 110:
        col_b = (80, 185, 255) if col_a[0] > 170 else (255, 72, 102)

    cx, cy = W // 2, 1120
    arena_r = 455.0
    fr = 54.0
    max_hp = 16

    fighters = [
        {
            "name": clean_name(fa["name"]),
            "x": cx - 220.0, "y": cy, "vx": 280.0, "vy": -240.0,
            "hp": max_hp, "col": col_a, "weapon": None, "ammo": 0, "cd": 10, "hurt": 0, "alive": True,
            "sprite": make_flag_circle(fa.get("imagePath", ""), int(fr), with_eyes=False, ring_rgb=col_a, is_country=(fa.get("kind", "country") == "country")),
        },
        {
            "name": clean_name(fb["name"]),
            "x": cx + 220.0, "y": cy, "vx": -280.0, "vy": 240.0,
            "hp": max_hp, "col": col_b, "weapon": None, "ammo": 0, "cd": 10, "hurt": 0, "alive": True,
            "sprite": make_flag_circle(fb.get("imagePath", ""), int(fr), with_eyes=False, ring_rgb=col_b, is_country=(fb.get("kind", "country") == "country")),
        },
    ]
    sp_half = fighters[0]["sprite"].size[0] // 2

    # Permanent paint-splatter layer on arena floor!
    splatter_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    splat_draw = ImageDraw.Draw(splatter_layer)

    pickups = []      # [x, y, kind, radius]  kind: rifle, shotgun, grenade, blade, heal
    bullets = []      # [x, y, vx, vy, owner, col, dmg]
    grenades = []     # [x, y, vx, vy, owner, fuse, max_fuse]
    particles = []
    shockwaves = []

    shot_ev, hit_ev, boom_ev, pickup_ev = [], [], [], []
    ko_frame = None
    winner_idx = None

    font_vs = load_font(54)
    font_sm = load_font(24)
    font_win = load_condensed_font(74)

    max_frames = int(46.0 * FPS)
    dt = 1.0 / FPS
    rendered = 0
    shake = 0.0

    # Spawn initial weapon right in center (just like 1000149924!)
    pickups.append([float(cx), float(cy), "rifle", 48.0])

    video_only = work_dir / "wd_video.mp4"
    ff_proc = subprocess.Popen(
        [FFMPEG_BIN, "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(video_only)],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )

    def add_splatter(x, y, col, count=10):
        for _ in range(count):
            ang = random.uniform(0, 2 * math.pi)
            dist = random.uniform(8, 78)
            sr_d = random.randint(6, 22)
            sx, sy = x + math.cos(ang) * dist, y + math.sin(ang) * dist
            if math.hypot(sx - cx, sy - cy) < arena_r - 12:
                splat_draw.ellipse([sx - sr_d, sy - sr_d, sx + sr_d, sy + sr_d], fill=(col[0], col[1], col[2], 145))

    def damage_fighter(tgt_idx, dmg, ix, iy, attacker_idx):
        nonlocal ko_frame, winner_idx, shake
        tgt = fighters[tgt_idx]
        if not tgt["alive"]:
            return
        if tgt["hp"] - dmg <= 0 and (frame / FPS) < 30.0:
            dmg = max(0, tgt["hp"] - 1)
        if dmg <= 0:
            return
        tgt["hp"] = max(0, tgt["hp"] - dmg)
        tgt["hurt"] = 24
        shake = max(shake, 10.0 + dmg * 4.0)
        add_splatter(tgt["x"], tgt["y"], tgt["col"], count=6 + dmg * 4)
        shockwaves.append([tgt["x"], tgt["y"], 20.0, 175.0, tgt["col"], 240.0])
        for _ in range(18):
            pa = random.uniform(0, 2 * math.pi)
            ps = random.uniform(160, 580)
            particles.append([ix, iy, math.cos(pa) * ps, math.sin(pa) * ps, tgt["col"], 24, 24, random.randint(4, 8)])
        hit_ev.append((frame, (tgt["x"] - cx) / arena_r))
        if tgt["hp"] <= 0:
            tgt["alive"] = False
            ko_frame = frame
            winner_idx = attacker_idx
            shake = 26.0
            boom_ev.append((frame, 0.0))
            for _ in range(85):
                pa = random.uniform(0, 2 * math.pi)
                ps = random.uniform(220, 1050)
                particles.append([tgt["x"], tgt["y"], math.cos(pa) * ps, math.sin(pa) * ps, tgt["col"], 55, 55, random.randint(4, 10)])

    for frame in range(max_frames):
        if ko_frame is not None and frame - ko_frame >= int(3.0 * FPS):
            break
        rendered = frame + 1
        t_sec = frame / FPS

        # Spawn weapon/heal pickups continuously!
        if ko_frame is None and frame % int(2.6 * FPS) == 0 and len(pickups) < 3:
            pa = random.uniform(0, 2 * math.pi)
            pr = random.uniform(40, arena_r - 120)
            kind = random.choice(["rifle", "shotgun", "grenade", "blade", "heal"])
            pickups.append([cx + math.cos(pa) * pr, cy + math.sin(pa) * pr, kind, 46.0])

        if ko_frame is None:
            for idx, fg in enumerate(fighters):
                opp = fighters[1 - idx]
                if fg["hurt"] > 0:
                    fg["hurt"] -= 1
                if fg["cd"] > 0:
                    fg["cd"] -= 1

                # Race toward nearest pickup if unarmed!
                if fg["weapon"] is None and pickups:
                    nearest = min(pickups, key=lambda p: math.hypot(p[0] - fg["x"], p[1] - fg["y"]))
                    ang_p = math.atan2(nearest[1] - fg["y"], nearest[0] - fg["x"])
                    fg["vx"] += math.cos(ang_p) * 340.0 * dt
                    fg["vy"] += math.sin(ang_p) * 340.0 * dt
                elif fg["weapon"] == "blade":
                    ang_o = math.atan2(opp["y"] - fg["y"], opp["x"] - fg["x"])
                    fg["vx"] += math.cos(ang_o) * 480.0 * dt
                    fg["vy"] += math.sin(ang_o) * 480.0 * dt

                sp = math.hypot(fg["vx"], fg["vy"])
                target_sp = 420.0 if fg["weapon"] != "blade" else 540.0
                if sp > 1.0:
                    sc = (sp * 0.93 + target_sp * 0.07) / sp
                    fg["vx"] *= sc; fg["vy"] *= sc
                fg["x"] += fg["vx"] * dt
                fg["y"] += fg["vy"] * dt

                # Arena bounce
                dx, dy = fg["x"] - cx, fg["y"] - cy
                d = math.hypot(dx, dy)
                if d > arena_r - fr and d > 1e-4:
                    nx, ny = -dx / d, -dy / d
                    fg["x"] = cx - nx * (arena_r - fr)
                    fg["y"] = cy - ny * (arena_r - fr)
                    vn = fg["vx"] * nx + fg["vy"] * ny
                    if vn < 0:
                        fg["vx"] -= 1.92 * vn * nx
                        fg["vy"] -= 1.92 * vn * ny

                # Collect weapon pickups
                for pu in pickups[:]:
                    if math.hypot(fg["x"] - pu[0], fg["y"] - pu[1]) < fr + pu[3]:
                        pk = pu[2]
                        if pk == "heal":
                            fg["hp"] = min(max_hp, fg["hp"] + 2)
                            shockwaves.append([fg["x"], fg["y"], 20.0, 140.0, (52, 245, 145), 220.0])
                        else:
                            fg["weapon"] = pk
                            fg["ammo"] = 6 if pk == "rifle" else (2 if pk == "shotgun" else (1 if pk == "grenade" else 140))
                            fg["cd"] = 6
                        pickup_ev.append((frame, (fg["x"] - cx) / arena_r))
                        pickups.remove(pu)
                        break

                # Fire equipped weapon!
                if fg["weapon"] == "rifle" and fg["cd"] <= 0 and fg["ammo"] > 0:
                    ang = math.atan2(opp["y"] - fg["y"], opp["x"] - fg["x"]) + random.uniform(-0.12, 0.12)
                    bullets.append([fg["x"] + math.cos(ang) * fr, fg["y"] + math.sin(ang) * fr, math.cos(ang) * 920, math.sin(ang) * 920, idx, (255, 210, 72), 1])
                    fg["ammo"] -= 1; fg["cd"] = 8
                    shot_ev.append((frame, (fg["x"] - cx) / arena_r, 1.15))
                    if fg["ammo"] <= 0:
                        fg["weapon"] = None
                elif fg["weapon"] == "shotgun" and fg["cd"] <= 0 and fg["ammo"] > 0:
                    ang = math.atan2(opp["y"] - fg["y"], opp["x"] - fg["x"])
                    for off in (-0.28, -0.14, 0.0, 0.14, 0.28):
                        bullets.append([fg["x"] + math.cos(ang + off) * fr, fg["y"] + math.sin(ang + off) * fr, math.cos(ang + off) * 860, math.sin(ang + off) * 860, idx, (255, 165, 42), 1])
                    fg["ammo"] -= 1; fg["cd"] = 24
                    shot_ev.append((frame, (fg["x"] - cx) / arena_r, 0.78))
                    if fg["ammo"] <= 0:
                        fg["weapon"] = None
                elif fg["weapon"] == "grenade" and fg["cd"] <= 0 and fg["ammo"] > 0:
                    ang = math.atan2(opp["y"] - fg["y"], opp["x"] - fg["x"])
                    grenades.append([fg["x"] + math.cos(ang) * fr, fg["y"] + math.sin(ang) * fr, math.cos(ang) * 460, math.sin(ang) * 460, idx, 52, 52])
                    fg["ammo"] = 0; fg["weapon"] = None
                elif fg["weapon"] == "blade":
                    fg["ammo"] -= 1
                    if math.hypot(fg["x"] - opp["x"], fg["y"] - opp["y"]) < fr * 2.15 and fg["cd"] <= 0:
                        damage_fighter(1 - idx, 2, opp["x"], opp["y"], idx)
                        fg["cd"] = 24
                    if fg["ammo"] <= 0:
                        fg["weapon"] = None

            # Body bounce
            dx_f, dy_f = fighters[1]["x"] - fighters[0]["x"], fighters[1]["y"] - fighters[0]["y"]
            df = math.hypot(dx_f, dy_f)
            if 1e-4 < df < fr * 2:
                nx, ny = dx_f / df, dy_f / df
                ov = (fr * 2 - df) * 0.5
                fighters[0]["x"] -= nx * ov; fighters[0]["y"] -= ny * ov
                fighters[1]["x"] += nx * ov; fighters[1]["y"] += ny * ov
                vn = (fighters[1]["vx"] - fighters[0]["vx"]) * nx + (fighters[1]["vy"] - fighters[0]["vy"]) * ny
                if vn < 0:
                    fighters[0]["vx"] += vn * nx; fighters[0]["vy"] += vn * ny
                    fighters[1]["vx"] -= vn * nx; fighters[1]["vy"] -= vn * ny

        # Bullets
        nb = []
        for b in bullets:
            b[0] += b[2] * dt; b[1] += b[3] * dt
            if math.hypot(b[0] - cx, b[1] - cy) > arena_r:
                continue
            tgt_i = 1 - b[4]
            if ko_frame is None and math.hypot(b[0] - fighters[tgt_i]["x"], b[1] - fighters[tgt_i]["y"]) < fr + 10:
                damage_fighter(tgt_i, b[6], b[0], b[1], b[4])
                continue
            nb.append(b)
        bullets = nb

        # Grenades with red blast ring!
        ng = []
        for g in grenades:
            g[0] += g[2] * dt; g[1] += g[3] * dt
            g[2] *= 0.96; g[3] *= 0.96
            g[5] -= 1
            if g[5] <= 0:
                boom_ev.append((frame, (g[0] - cx) / arena_r))
                shockwaves.append([g[0], g[1], 30.0, 260.0, (255, 110, 32), 255.0])
                for _ in range(36):
                    pa = random.uniform(0, 2 * math.pi)
                    ps = random.uniform(180, 680)
                    particles.append([g[0], g[1], math.cos(pa) * ps, math.sin(pa) * ps, (255, 120, 30), 28, 28, random.randint(4, 9)])
                if ko_frame is None:
                    tgt_i = 1 - g[4]
                    if math.hypot(g[0] - fighters[tgt_i]["x"], g[1] - fighters[tgt_i]["y"]) < 245.0:
                        damage_fighter(tgt_i, 3, fighters[tgt_i]["x"], fighters[tgt_i]["y"], g[4])
            else:
                ng.append(g)
        grenades = ng

        # Sudden death if still alive at 40s
        if ko_frame is None and t_sec > 40.0:
            li = 0 if fighters[0]["hp"] <= fighters[1]["hp"] else 1
            damage_fighter(li, fighters[li]["hp"], fighters[li]["x"], fighters[li]["y"], 1 - li)

        shake *= 0.85
        shockwaves = [[x, y, r + (mr - r) * 0.16 + 12, mr, c, a * 0.87] for (x, y, r, mr, c, a) in shockwaves if a > 12]
        particles = [[x + pvx * dt, y + pvy * dt, pvx, pvy + 350 * dt, c, l - 1, ml, sz] for (x, y, pvx, pvy, c, l, ml, sz) in particles if l > 1]

        # Render frame (deep navy tactical grid arena like 1000149924!)
        sx_o = int(random.uniform(-shake, shake)) if shake > 0.6 else 0
        sy_o = int(random.uniform(-shake, shake)) if shake > 0.6 else 0
        img = Image.new("RGB", (W, H), (5, 8, 22))
        draw = ImageDraw.Draw(img, "RGBA")

        # Subtle tactical grid inside arena
        rr = int(arena_r)
        draw.ellipse([cx + sx_o - rr, cy + sy_o - rr, cx + sx_o + rr, cy + sy_o + rr], fill=(7, 11, 28, 255))
        for gx in range(cx - rr, cx + rr, 56):
            draw.line([(gx + sx_o, cy + sy_o - rr), (gx + sx_o, cy + sy_o + rr)], fill=(255, 255, 255, 14), width=1)
        for gy in range(cy - rr, cy + rr, 56):
            draw.line([(cx + sx_o - rr, gy + sy_o), (cx + sx_o + rr, gy + sy_o)], fill=(255, 255, 255, 14), width=1)

        # Paste permanent paint splatter stains!
        img.paste(splatter_layer, (sx_o, sy_o), splatter_layer)
        # Mask clean dark border outside circle
        draw.ellipse([cx + sx_o - rr, cy + sy_o - rr, cx + sx_o + rr, cy + sy_o + rr], outline=(235, 242, 255, 250), width=6)

        # Top Colored Heart Rows (2 rows of 8 hearts per country!)
        for f_i, fg in enumerate(fighters):
            base_y = 195 + f_i * 120
            for h_i in range(max_hp):
                row_h, col_h = divmod(h_i, 8)
                hx = W // 2 - 280 + col_h * 80
                hy = base_y + row_h * 52
                filled = h_i < fg["hp"]
                fill_c = (fg["col"][0], fg["col"][1], fg["col"][2], 255) if filled else (20, 24, 38, 120)
                out_c = (255, 255, 255, 210) if filled else (70, 78, 98, 150)
                draw_heart(draw, hx, hy, 20, fill_c, out_c)

        # Country A VS Country B header
        ta, tb_str = fighters[0]["name"], fighters[1]["name"]
        ba = draw.textbbox((0, 0), ta, font=font_vs)
        bv = draw.textbbox((0, 0), "  VS  ", font=font_vs)
        bb = draw.textbbox((0, 0), tb_str, font=font_vs)
        tot_w = (ba[2] - ba[0]) + (bv[2] - bv[0]) + (bb[2] - bb[0])
        tx0 = W // 2 - tot_w // 2
        draw.text((tx0, 465), ta, font=font_vs, fill=(col_a[0], col_a[1], col_a[2], 255))
        draw.text((tx0 + (ba[2] - ba[0]), 465), "  VS  ", font=font_vs, fill=(255, 255, 255, 255))
        draw.text((tx0 + (ba[2] - ba[0]) + (bv[2] - bv[0]), 465), tb_str, font=font_vs, fill=(col_b[0], col_b[1], col_b[2], 255))

        # Draw Weapon Pickups
        for (px, py, pk, pr) in pickups:
            pcol = {"rifle": (255, 165, 32), "shotgun": (255, 96, 48), "grenade": (235, 215, 45), "blade": (210, 228, 245), "heal": (255, 72, 132)}[pk]
            lbl = {"rifle": "AK", "shotgun": "SG", "grenade": "GR", "blade": "⚔", "heal": "+♥"}[pk]
            draw.ellipse([px + sx_o - pr, py + sy_o - pr, px + sx_o + pr, py + sy_o + pr], fill=(14, 18, 32, 220), outline=(pcol[0], pcol[1], pcol[2], 255), width=5)
            tl = draw.textbbox((0, 0), lbl, font=font_sm)
            draw.text((px + sx_o - (tl[2] - tl[0]) / 2, py + sy_o - 14), lbl, font=font_sm, fill=(pcol[0], pcol[1], pcol[2], 255))

        # Active Grenades + Expanding Red Blast Radius Circle!
        for (gx, gy, _, _, _, fuse, mf) in grenades:
            draw.ellipse([gx + sx_o - 235, gy + sy_o - 235, gx + sx_o + 235, gy + sy_o + 235], outline=(255, 58, 72, 200), width=4)
            draw.ellipse([gx + sx_o - 20, gy + sy_o - 20, gx + sx_o + 20, gy + sy_o + 20], fill=(230, 210, 48, 255), outline=(255, 255, 255, 255), width=3)

        # Bullets
        for (bxp, byp, bvx, bvy, _, bc, _) in bullets:
            draw.line([(bxp + sx_o, byp + sy_o), (bxp + sx_o - bvx * 0.025, byp + sy_o - bvy * 0.025)], fill=(bc[0], bc[1], bc[2], 255), width=10)

        # Shockwaves & particles
        for (swx, swy, swr, _, swc, swa) in shockwaves:
            ir = int(swr)
            draw.ellipse([swx + sx_o - ir, swy + sy_o - ir, swx + sx_o + ir, swy + sy_o + ir], outline=(swc[0], swc[1], swc[2], int(swa)), width=5)
        for (px, py, _, _, pc, l, ml, sz) in particles:
            draw.ellipse([px + sx_o - sz, py + sy_o - sz, px + sx_o + sz, py + sy_o + sz], fill=(pc[0], pc[1], pc[2], int(255 * l / max(1, ml))))

        # Fighters + Expressive Eyes + Equipped Weapon Graphic!
        for idx, fg in enumerate(fighters):
            if not fg["alive"]:
                continue
            fx, fy = int(fg["x"] + sx_o), int(fg["y"] + sy_o)
            img.paste(fg["sprite"], (fx - sp_half, fy - sp_half), fg["sprite"])
            mood = "hurt" if fg["hurt"] > 0 else ("angry" if fg["weapon"] else "happy")
            draw_cartoon_eyes(draw, fx, fy, int(fr), mood=mood)
            if fg["weapon"] and ko_frame is None:
                opp = fighters[1 - idx]
                ang = math.atan2(opp["y"] - fg["y"], opp["x"] - fg["x"])
                wx1, wy1 = fx + math.cos(ang) * (fr * 0.6), fy + math.sin(ang) * (fr * 0.6)
                wx2, wy2 = fx + math.cos(ang) * (fr + 38), fy + math.sin(ang) * (fr + 38)
                draw.line([(wx1, wy1), (wx2, wy2)], fill=(235, 240, 248, 255), width=12 if fg["weapon"] == "shotgun" else 8)

        if ko_frame is not None and winner_idx is not None:
            wfg = fighters[winner_idx]
            wt = f"{wfg['name'].upper()} WINS!"
            tbw = draw.textbbox((0, 0), wt, font=font_win)
            draw.rounded_rectangle([W // 2 - (tbw[2] - tbw[0]) // 2 - 42, 560, W // 2 + (tbw[2] - tbw[0]) // 2 + 42, 668], radius=22, fill=(10, 14, 26, 235), outline=(wfg["col"][0], wfg["col"][1], wfg["col"][2], 255), width=5)
            draw.text((W // 2 - (tbw[2] - tbw[0]) // 2, 578), wt, font=font_win, fill=(255, 255, 255, 255))

        ff_proc.stdin.write(img.tobytes())
        if frame % 180 == 0:
            print(f"PROGRESS {int(100 * frame / max_frames)}", flush=True)

    ff_proc.stdin.close()
    ff_proc.wait()

    print("PROGRESS 92 audio", flush=True)
    sr = 48000
    mix = np.zeros((int((rendered / FPS + 0.3) * sr), 2), dtype=np.float32)
    sfx_impact = load_wav_48k(sfx_dir, "burst_impact")
    sfx_boom = load_wav_48k(sfx_dir, "shatter_boom")
    sfx_click = load_wav_48k(sfx_dir, "bounce_click")
    sfx_pluck = load_wav_48k(sfx_dir, "burst_pluck")

    for (f_i, pan, pr) in shot_ev:
        add_stereo(mix, resample_pitch(sfx_click, pr), int((f_i / FPS) * sr), gain=0.25, pan=pan * 0.5)
    for (f_i, pan) in pickup_ev:
        add_stereo(mix, sfx_pluck, int((f_i / FPS) * sr), gain=0.35, pan=pan * 0.5)
    for (f_i, pan) in hit_ev:
        add_stereo(mix, sfx_impact, int((f_i / FPS) * sr), gain=0.45, pan=pan * 0.5)
    for (f_i, pan) in boom_ev:
        pos = int((f_i / FPS) * sr)
        add_stereo(mix, synth_sub(140.0, 32.0, 1.1, sr), pos, gain=0.75, pan=pan * 0.4)
        add_stereo(mix, sfx_boom, pos, gain=0.68, pan=pan * 0.4)

    print("PROGRESS 96 mastering", flush=True)
    mux_final(video_only, mix, out_mp4, work_dir, sr)
    print(f"DONE {out_mp4} winner={fighters[winner_idx]['name'] if winner_idx is not None else 'NONE'}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: viral_formats.py <spec.json>", file=sys.stderr)
        sys.exit(1)
    with open(sys.argv[1], "r", encoding="utf-8-sig") as f:
        sp = json.load(f)
    fmt = sp.get("format", "string_wars")
    if fmt == "string_wars":
        render_string_wars(sp)
    elif fmt == "ring_elimination":
        render_ring_elimination(sp)
    elif fmt == "portal_elimination":
        render_portal_elimination(sp)
    elif fmt == "weapon_duel":
        render_weapon_duel(sp)
    else:
        raise ValueError(f"Unknown viral format: {fmt}")
