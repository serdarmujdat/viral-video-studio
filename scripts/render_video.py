import asyncio
import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import edge_tts

FFMPEG_BIN = r"C:\ffmpeg\bin\ffmpeg.exe" if os.path.exists(r"C:\ffmpeg\bin\ffmpeg.exe") else "ffmpeg"
ROOT_DIR = Path(__file__).resolve().parent.parent
SFXWRIGHT_SCRIPT = ROOT_DIR / "tools" / "sfxwright" / "skills" / "sfxwright" / "scripts" / "sfx.py"


def generate_scene_sfx(prompt: str, out_wav: str, is_hook: bool = False) -> bool:
    desc = (prompt or "").strip() or ("cinematic impact hit" if is_hook else "fast subtle whoosh transition")
    # 1. Try earshot (CPU procedural + public-domain resynthesis)
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "earshot", "make", desc, "-o", out_wav],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=20,
        )
        if proc.returncode == 0 and os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000:
            return True
    except Exception:
        pass

    # 2. Fallback to sfxwright procedural synth (100% stdlib Python, zero native DLL deps)
    if SFXWRIGHT_SCRIPT.exists():
        low = desc.lower()
        if any(k in low for k in ("whoosh", "swipe", "transition", "air", "wind", "riser", "swell")):
            recipe = "whoosh"
        elif any(k in low for k in ("pop", "click", "ui", "chime", "ding", "notif")):
            recipe = "click"
        elif any(k in low for k in ("pluck", "bell", "note", "reveal")):
            recipe = "pluck"
        elif any(k in low for k in ("boom", "explos", "blast")):
            recipe = "explosion"
        elif is_hook or any(k in low for k in ("impact", "hit", "punch", "slam", "bass", "drop")):
            recipe = "impact"
        else:
            recipe = "whoosh"
        out_dir = Path(out_wav).parent
        stem = Path(out_wav).stem
        try:
            proc = subprocess.run(
                [sys.executable, str(SFXWRIGHT_SCRIPT), "synth", recipe, "--out", str(out_dir), "--name", stem],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0:
                if os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000:
                    return True
                for cand in out_dir.glob(f"{stem}*.wav"):
                    cand.replace(out_wav)
                    return True
        except Exception:
            pass

    return False

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\calibrib.ttf",
    r"C:\Windows\Fonts\verdanab.ttf",
    r"C:\Windows\Fonts\seguisb.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def load_font(size: int):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def probe_duration_ffmpeg(media_path: str) -> float:
    proc = subprocess.run(
        [FFMPEG_BIN, "-nostdin", "-hide_banner", "-i", str(media_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if not m:
        return 3.2
    sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return max(1.6, sec)


async def generate_tts(text: str, out_mp3: str, voice: str, rate: str = "+6%"):
    clean = (text or "").strip()
    if not clean:
        clean = "..."
    comm = edge_tts.Communicate(clean, voice=voice, rate=rate)
    await comm.save(out_mp3)


def make_fallback_visual(out_path: str, width: int, height: int, scene_index: int, headline: str):
    palettes = [
        ((16, 18, 36), (102, 51, 204)),
        ((10, 26, 40), (14, 165, 233)),
        ((28, 12, 34), (225, 29, 72)),
        ((12, 32, 26), (16, 185, 129)),
        ((32, 20, 10), (245, 158, 11)),
        ((18, 16, 40), (139, 92, 246)),
    ]
    c1, c2 = palettes[scene_index % len(palettes)]
    img = Image.new("RGB", (width, height), c1)
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Subtle glowing orb in center
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    rad = int(min(width, height) * 0.38)
    cx, cy = width // 2, int(height * 0.42)
    gdraw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(255, 255, 255, 42))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(20, rad // 3)))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
    img.save(out_path, "JPEG", quality=92)


def make_caption_overlay(out_png: str, caption: str, width: int, height: int, is_hook: bool = False):
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Bottom gradient vignette for crisp readability
    grad_h = int(height * 0.44)
    start_y = height - grad_h
    for i in range(grad_h):
        alpha = int(205 * ((i / max(1, grad_h - 1)) ** 1.6))
        draw.line([(0, start_y + i), (width, start_y + i)], fill=(6, 8, 14, alpha))

    text = (caption or "").strip()
    if text:
        base_font_size = int(min(width, height) * (0.064 if is_hook else 0.056))
        font = load_font(max(30, base_font_size))
        max_chars = 20 if width < height else 38
        lines = textwrap.wrap(text.upper() if is_hook else text, width=max_chars)[:4]

        line_heights = []
        line_widths = []
        for ln in lines:
            bbox = draw.textbbox((0, 0), ln, font=font)
            line_widths.append(bbox[2] - bbox[0])
            line_heights.append(bbox[3] - bbox[1])

        spacing = int(base_font_size * 0.34)
        total_h = sum(line_heights) + spacing * max(0, len(lines) - 1)
        pad_x = int(width * 0.045)
        pad_y = int(base_font_size * 0.45)

        block_w = min(width - int(width * 0.1), max(line_widths, default=100) + pad_x * 2)
        block_h = total_h + pad_y * 2
        bx = (width - block_w) // 2
        by = int(height * 0.78) - block_h // 2
        by = max(int(height * 0.15), min(height - block_h - int(height * 0.06), by))

        # High-contrast pill card behind caption
        pill_fill = (124, 92, 255, 215) if is_hook else (10, 13, 22, 200)
        pill_border = (255, 255, 255, 95) if is_hook else (255, 255, 255, 45)
        draw.rounded_rectangle(
            [bx, by, bx + block_w, by + block_h],
            radius=22,
            fill=pill_fill,
            outline=pill_border,
            width=2,
        )

        curr_y = by + pad_y
        for idx, ln in enumerate(lines):
            lw = line_widths[idx]
            lh = line_heights[idx]
            tx = (width - lw) // 2
            # Drop shadow
            draw.text((tx + 2, curr_y + 3), ln, font=font, fill=(0, 0, 0, 210))
            txt_color = (255, 255, 255, 255) if not is_hook else (255, 250, 220, 255)
            draw.text((tx, curr_y), ln, font=font, fill=txt_color)
            curr_y += lh + spacing

    overlay.save(out_png, "PNG")


def run_ffmpeg(args):
    proc = subprocess.run(
        [FFMPEG_BIN, "-nostdin", "-y", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg error ({proc.returncode}): {(proc.stderr or '')[-700:]}")


async def build_video(spec_path: str):
    with open(spec_path, "r", encoding="utf-8-sig") as f:
        spec = json.load(f)

    work_dir = Path(spec["workDir"])
    work_dir.mkdir(parents=True, exist_ok=True)
    out_video = Path(spec["outputPath"])
    width = int(spec.get("width", 1080))
    height = int(spec.get("height", 1920))
    fps = int(spec.get("fps", 30))
    voice = spec.get("voice", "tr-TR-AhmetNeural")
    scenes = spec.get("scenes", [])
    if not scenes:
        raise ValueError("No scenes provided")

    clip_paths = []

    for idx, scene in enumerate(scenes):
        narration = (scene.get("narration") or "").strip()
        caption = (scene.get("caption") or narration[:65]).strip()
        motion = (scene.get("motion") or "zoom_in").strip()
        img_path = scene.get("imagePath")

        if not img_path or not os.path.exists(img_path):
            img_path = str(work_dir / f"fallback_{idx}.jpg")
            make_fallback_visual(img_path, width, height, idx, caption)

        audio_path = str(work_dir / f"voice_{idx}.mp3")
        has_voice = False
        try:
            await generate_tts(narration, audio_path, voice=voice, rate="+6%")
            if os.path.exists(audio_path) and os.path.getsize(audio_path) > 500:
                has_voice = True
        except Exception as e:
            print(f"[warn] TTS failed for scene {idx}: {e}", file=sys.stderr)

        if has_voice:
            audio_dur = probe_duration_ffmpeg(audio_path)
            scene_dur = max(2.2, audio_dur + 0.35)
        else:
            scene_dur = max(2.8, float(scene.get("durationSec", 3.2)))

        frames = max(int(fps * 2), int(round(scene_dur * fps)))

        # Prepare caption PNG overlay
        cap_png = str(work_dir / f"caption_{idx}.png")
        make_caption_overlay(cap_png, caption, width, height, is_hook=(idx == 0))

        # Upscale image cleanly to cover canvas before zoompan so aspect ratio is never distorted
        prep_img = str(work_dir / f"prep_{idx}.jpg")
        scale_w = int(width * 1.18)
        scale_h = int(height * 1.18)
        with Image.open(img_path) as im:
            im = im.convert("RGB")
            iw, ih = im.size
            target_ratio = scale_w / scale_h
            cur_ratio = iw / max(1, ih)
            if cur_ratio > target_ratio:
                new_w = int(ih * target_ratio)
                left = (iw - new_w) // 2
                im = im.crop((left, 0, left + new_w, ih))
            else:
                new_h = int(iw / target_ratio)
                top = (ih - new_h) // 2
                im = im.crop((0, top, iw, top + new_h))
            im = im.resize((scale_w, scale_h), Image.Resampling.LANCZOS)
            im.save(prep_img, "JPEG", quality=93)

        # Ken Burns smooth camera motion expression
        if motion == "zoom_out":
            zp = f"zoompan=z='max(1.0,1.14-0.14*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
        elif motion == "pan_left":
            zp = f"zoompan=z='1.10':x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
        elif motion == "pan_right":
            zp = f"zoompan=z='1.10':x='(iw-iw/zoom)*(on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
        else:
            zp = f"zoompan=z='min(1.15,1.0+0.15*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"

        clip_out = str(work_dir / f"scene_{idx:02d}.mp4")
        fade_out_start = max(0.2, scene_dur - 0.18)

        # Generate per-scene transition/hook SFX via earshot / sfxwright
        sfx_wav = str(work_dir / f"sfx_{idx}.wav")
        has_sfx = generate_scene_sfx(scene.get("sfxPrompt", ""), sfx_wav, is_hook=(idx == 0))

        filter_complex = (
            f"[0:v]{zp},format=yuv420p[bg];"
            f"[bg][1:v]overlay=0:0:shortest=1,fade=t=in:st=0:d=0.18,fade=t=out:st={fade_out_start:.2f}:d=0.18[vout]"
        )

        if has_voice and has_sfx:
            audio_filter = (
                f"[2:a]adelay=140|140,apad=whole_dur={scene_dur:.2f}[vo];"
                f"[3:a]atrim=0:{min(1.6, scene_dur):.2f},afade=t=out:st={max(0.1, min(1.3, scene_dur - 0.25)):.2f}:d=0.25,volume=0.35,apad=whole_dur={scene_dur:.2f}[sfx];"
                f"[vo][sfx]amix=inputs=2:duration=first:normalize=0[aout]"
            )
            run_ffmpeg([
                "-loop", "1", "-i", prep_img,
                "-loop", "1", "-i", cap_png,
                "-i", audio_path,
                "-i", sfx_wav,
                "-filter_complex", f"{filter_complex};{audio_filter}",
                "-map", "[vout]",
                "-map", "[aout]",
                "-t", f"{scene_dur:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
                clip_out,
            ])
        elif has_voice:
            audio_filter = f"[2:a]adelay=120|120,apad=whole_dur={scene_dur:.2f}[aout]"
            run_ffmpeg([
                "-loop", "1", "-i", prep_img,
                "-loop", "1", "-i", cap_png,
                "-i", audio_path,
                "-filter_complex", f"{filter_complex};{audio_filter}",
                "-map", "[vout]",
                "-map", "[aout]",
                "-t", f"{scene_dur:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
                clip_out,
            ])
        else:
            run_ffmpeg([
                "-loop", "1", "-i", prep_img,
                "-loop", "1", "-i", cap_png,
                "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-filter_complex", filter_complex,
                "-map", "[vout]",
                "-map", "2:a",
                "-t", f"{scene_dur:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
                clip_out,
            ])

        clip_paths.append(clip_out)
        print(f"RENDERED_SCENE {idx + 1}/{len(scenes)}", flush=True)

    # Concatenate all scene clips
    concat_list = work_dir / "concat.txt"
    with open(concat_list, "w", encoding="utf-8") as cf:
        for cp in clip_paths:
            escaped = cp.replace("\\", "/").replace("'", "'\\''")
            cf.write(f"file '{escaped}'\n")

    raw_concat = str(work_dir / "raw_concat.mp4")
    run_ffmpeg([
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c", "copy",
        raw_concat,
    ])

    # Optional subtle Openverse CC background music bed + -14 LUFS loudness mastering + faststart
    bgm_path = spec.get("bgmPath")
    mixed_ok = False
    if bgm_path and os.path.exists(bgm_path) and os.path.getsize(bgm_path) > 2000:
        try:
            total_dur = probe_duration_ffmpeg(raw_concat)
            fade_st = max(0.5, total_dur - 1.2)
            run_ffmpeg([
                "-i", raw_concat,
                "-stream_loop", "-1", "-i", str(bgm_path),
                "-filter_complex",
                f"[1:a]atrim=0:{total_dur:.2f},volume=0.13,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_st:.2f}:d=1.1[bgm];"
                f"[0:a][bgm]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]",
                "-map", "0:v",
                "-map", "[aout]",
                "-c:v", "copy",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
                "-movflags", "+faststart",
                str(out_video),
            ])
            mixed_ok = True
        except Exception as e:
            print(f"[warn] BGM mix skipped: {e}", file=sys.stderr)

    if not mixed_ok:
        run_ffmpeg([
            "-i", raw_concat,
            "-c:v", "copy",
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            "-movflags", "+faststart",
            str(out_video),
        ])

    print(f"DONE {out_video}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: render_video.py <spec.json>", file=sys.stderr)
        sys.exit(1)
    asyncio.run(build_video(sys.argv[1]))
