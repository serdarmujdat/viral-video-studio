"""Audio input and output, DSP helpers and measurements for sfxwright. Standard library only.

WAV is read and written here. Any other format goes through ffmpeg when it is on PATH. Samples are floats in -1..1.
Every number printed by measure() is a heuristic reading, never a verdict. See references/thresholds.md.

compare() (reference against a re-encoded or re-synthesized copy): harvestwright: kevintngo-audio https://github.com/kevintngo/lumenwake tier - 2026-11-28
"""
import array
import cmath
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


class AudioError(Exception):
    pass


class Audio:
    def __init__(self, sr, channels):
        self.sr = int(sr)
        self.channels = [c if isinstance(c, list) else list(c) for c in channels]

    @property
    def n(self):
        return len(self.channels[0]) if self.channels else 0

    @property
    def seconds(self):
        return self.n / self.sr if self.sr else 0.0

    def mono(self):
        if len(self.channels) == 1:
            return self.channels[0]
        k = 1.0 / len(self.channels)
        return [sum(s) * k for s in zip(*self.channels)]


def ffmpeg():
    return os.environ.get("SFX_FFMPEG") or shutil.which("ffmpeg")


def run_ffmpeg(args):
    exe = ffmpeg()
    if not exe:
        raise AudioError("ffmpeg not found; this step needs it (use WAV input, or install ffmpeg)")
    r = subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-y"] + args, capture_output=True, text=True)
    if r.returncode:
        raise AudioError("ffmpeg failed: " + r.stderr.strip()[:400])


def _read_wav(path):
    data = Path(path).read_bytes()
    if data[:4] not in (b"RIFF", b"RF64") or data[8:12] != b"WAVE":
        raise AudioError("%s: not a WAV file" % path)
    pos, fmt, raw = 12, None, None
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        size = struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + size]
        if cid == b"fmt ":
            fmt = body
        elif cid == b"data":
            raw = body
        pos += 8 + size + (size & 1)
    if fmt is None or raw is None:
        raise AudioError("%s: WAV is missing fmt or data" % path)
    tag, nch, sr = struct.unpack("<HHI", fmt[:8])
    bits = struct.unpack("<H", fmt[14:16])[0]
    if tag == 0xFFFE and len(fmt) >= 26:
        tag = struct.unpack("<H", fmt[24:26])[0]
    if tag == 1 and bits == 16:
        a = array.array("h")
        a.frombytes(raw[: len(raw) // 2 * 2])
        vals, scale = a, 1 / 32768.0
    elif tag == 1 and bits == 24:
        count = len(raw) // 3
        vals = [int.from_bytes(raw[i * 3:i * 3 + 3], "little", signed=True) for i in range(count)]
        scale = 1 / 8388608.0
    elif tag == 1 and bits == 32:
        a = array.array("i")
        a.frombytes(raw[: len(raw) // 4 * 4])
        vals, scale = a, 1 / 2147483648.0
    elif tag == 1 and bits == 8:
        vals, scale = [b - 128 for b in raw], 1 / 128.0
    elif tag == 3 and bits == 32:
        a = array.array("f")
        a.frombytes(raw[: len(raw) // 4 * 4])
        vals, scale = a, 1.0
    elif tag == 3 and bits == 64:
        a = array.array("d")
        a.frombytes(raw[: len(raw) // 8 * 8])
        vals, scale = a, 1.0
    else:
        raise AudioError("%s: unsupported WAV format tag %d, %d bits" % (path, tag, bits))
    if sys.byteorder == "big" and isinstance(vals, array.array):
        vals.byteswap()
    return Audio(sr, [[v * scale for v in vals[c::nch]] for c in range(nch)])


def read_audio(path):
    p = Path(path)
    if not p.is_file():
        raise AudioError("file not found: %s" % path)
    if p.suffix.lower() == ".wav":
        return _read_wav(p)
    with tempfile.TemporaryDirectory(prefix="sfx_") as d:
        tmp = Path(d) / "in.wav"
        run_ffmpeg(["-i", str(p), "-c:a", "pcm_f32le", str(tmp)])
        return _read_wav(tmp)


def write_wav(path, audio, bits=24):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    nch = len(audio.channels)
    n = audio.n
    if bits == 16:
        a = array.array("h", [0]) * (n * nch)
        for c, ch in enumerate(audio.channels):
            for i in range(n):
                a[i * nch + c] = max(-32768, min(32767, int(round(ch[i] * 32767))))
        if sys.byteorder == "big":
            a.byteswap()
        raw = a.tobytes()
    elif bits == 24:
        raw = bytearray(n * nch * 3)
        for c, ch in enumerate(audio.channels):
            for i in range(n):
                v = max(-8388608, min(8388607, int(round(ch[i] * 8388607))))
                j = (i * nch + c) * 3
                raw[j:j + 3] = (v & 0xFFFFFF).to_bytes(3, "little")
        raw = bytes(raw)
    else:
        raise AudioError("bits must be 16 or 24")
    block = nch * bits // 8
    head = b"RIFF" + struct.pack("<I", 36 + len(raw)) + b"WAVEfmt " + struct.pack(
        "<IHHIIHH", 16, 1, nch, audio.sr, audio.sr * block, block, bits) + b"data" + struct.pack("<I", len(raw))
    p.write_bytes(head + raw)
    return p


def db(x):
    return 20 * math.log10(x) if x > 1e-12 else -240.0


def undb(x):
    return 10 ** (x / 20.0)


def percentile(values, q):
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, int(q * (len(s) - 1) + 0.5))]


def median(values):
    return percentile(values, 0.5)


def fft(x):
    """Radix-2 FFT of a list whose length is a power of two."""
    n = len(x)
    if n == 1:
        return [complex(x[0])]
    even, odd = fft(x[0::2]), fft(x[1::2])
    out = [0j] * n
    for k in range(n // 2):
        t = cmath.exp(-2j * math.pi * k / n) * odd[k]
        out[k], out[k + n // 2] = even[k] + t, even[k] - t
    return out


def magnitudes(frame, size=1024):
    frame = list(frame[:size]) + [0.0] * max(0, size - len(frame))
    w = [frame[i] * (0.5 - 0.5 * math.cos(2 * math.pi * i / (size - 1))) for i in range(size)]
    return [abs(c) for c in fft(w)[: size // 2 + 1]]


def spectrum_stats(mono, sr, size=1024, max_frames=40):
    """Centroid (magnitude-weighted mean Hz), 95% rolloff and flatness over frames above -40 dB of the peak."""
    peak = max((abs(v) for v in mono), default=0.0)
    if peak <= 0 or len(mono) < 32:
        return {"centroid_hz": None, "rolloff_hz": None, "flatness": None}
    gate = peak * 0.01
    hop = max(size // 2, (len(mono) - size) // max_frames if len(mono) > size else size)
    cents, rolls, flats = [], [], []
    for start in range(0, max(1, len(mono) - size // 2), hop):
        fr = mono[start:start + size]
        if max((abs(v) for v in fr), default=0.0) < gate:
            continue
        m = magnitudes(fr, size)
        total = sum(m)
        if total <= 0:
            continue
        cents.append(sum(i * v for i, v in enumerate(m)) / total * sr / size)
        acc, target = 0.0, total * 0.95
        for i, v in enumerate(m):
            acc += v
            if acc >= target:
                rolls.append(i * sr / size)
                break
        logs = sum(math.log(v + 1e-12) for v in m) / len(m)
        flats.append(math.exp(logs) / (total / len(m)))
    if not cents:
        return {"centroid_hz": None, "rolloff_hz": None, "flatness": None}
    return {"centroid_hz": round(median(cents), 1), "rolloff_hz": round(median(rolls), 1), "flatness": round(median(flats), 4)}


def envelope(mono, sr, hop_ms=2.0):
    hop = max(1, int(sr * hop_ms / 1000))
    return [max((abs(v) for v in mono[i:i + hop]), default=0.0) for i in range(0, len(mono), hop)], hop


def rms_frames(mono, size):
    out = []
    for i in range(0, max(1, len(mono) - size + 1), size):
        fr = mono[i:i + size]
        out.append(math.sqrt(sum(v * v for v in fr) / max(1, len(fr))))
    return out


def onsets(mono, sr, merge_ms=100.0):
    """Measured onset times in seconds: rise-only envelope change, moving-median threshold, merged by a minimum gap."""
    env, hop = envelope(mono, sr, 3.0)
    if len(env) < 4:
        return []
    env = [db(max(v, 1e-5)) for v in env]
    peak_db = max(env)
    win = 3
    nov = [max(0.0, env[i] - env[max(0, i - win)]) for i in range(len(env))]
    span = max(5, int(0.25 * sr / hop))
    times, last = [], -1e9
    for i in range(1, len(nov) - 1):
        lo = max(0, i - span)
        base = median(nov[lo:i + span])
        if nov[i] >= nov[i - 1] and nov[i] >= nov[i + 1] and nov[i] > base + 12 and env[i] > peak_db - 40:
            t = i * hop / sr
            if t - last >= merge_ms / 1000:
                times.append(round(max(0.0, t - win * hop / sr), 4))
                last = t
    return times


def video_motion(path, fps, w=64, h=36):
    """Per-frame motion: mean absolute change of small gray frames, 0 for the first frame. Needs ffmpeg."""
    exe = ffmpeg()
    if not exe:
        raise AudioError("ffmpeg not found; avsync needs it to read video frames")
    r = subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-i", str(path), "-an", "-vf",
                        "fps=%s,scale=%d:%d,format=gray" % (fps, w, h), "-f", "rawvideo", "-"], capture_output=True)
    if r.returncode:
        raise AudioError("ffmpeg failed: " + r.stderr.decode("utf-8", "replace").strip()[:400])
    n = w * h
    raw = r.stdout
    frames = [raw[i:i + n] for i in range(0, len(raw) - n + 1, n)]
    return [0.0] + [sum(abs(a - b) for a, b in zip(p, q)) / n for p, q in zip(frames, frames[1:])]


def motion_events(motion, fps, k=3.0, floor=0.1, refractory=4):
    """Frame indexes where motion starts: half-wave rise of the motion curve, local peaks above median + k MAD
    and above `floor` of the largest rise, at least `refractory` frames apart (a flash's off-change is not an event)."""
    rise = [0.0] + [max(0.0, b - a) for a, b in zip(motion, motion[1:])]
    if len(rise) < 3 or max(rise) <= 0:
        return []
    m = median(rise)
    mad = median([abs(v - m) for v in rise])
    t = max(m + k * 1.4826 * mad, floor * max(rise), 1e-9)
    out = []
    for i in range(1, len(rise)):
        right = rise[i + 1] if i + 1 < len(rise) else 0.0
        if rise[i] > t and rise[i] >= rise[i - 1] and rise[i] >= right and (not out or i - out[-1] > refractory):
            out.append(i)
    return out


def event_lag(video_s, audio_s, max_lag_s=0.5):
    """Median of each video event's nearest audio onset offset (audio minus video) within max_lag_s, or None."""
    offs = []
    for v in video_s:
        if not audio_s:
            break
        o = min((a - v for a in audio_s), key=abs)
        if abs(o) <= max_lag_s:
            offs.append(o)
    return (median(offs) if offs else None), len(offs)


def matched(video_s, audio_s, shift_s, tol_s):
    return sum(1 for v in video_s if any(abs(a - v - shift_s) <= tol_s + 1e-9 for a in audio_s))


def _clip_runs(ch):
    """Longest run of identical samples at this channel's own extreme, and at digital full scale."""
    peak = max((abs(v) for v in ch), default=0.0)
    if peak <= 0:
        return 0, 0.0
    longest, run, prev = 0, 0, None
    level = peak * 0.9995
    for v in ch:
        if abs(v) >= level and prev is not None and abs(v - prev) < 1e-5:
            run += 1
            longest = max(longest, run)
        else:
            run = 1 if abs(v) >= level else 0
        prev = v
    return longest, peak


def median3(x):
    """Three-point median: removes one-sample spikes and leaves the shape of a sound."""
    out = list(x)
    for i in range(1, len(x) - 1):
        p, q, r = x[i - 1], x[i], x[i + 1]
        out[i] = max(min(p, q), min(max(p, q), r))
    return out


def click_scan(mono, sr, skip=()):
    """Isolated spikes: distance from the three-point median, against the same distance nearby, outside the given spans."""
    if len(mono) < 64:
        return {"ratio": 0.0, "at_s": None, "count": 0}
    med = median3(mono)
    res = [abs(p - q) for p, q in zip(mono, med)]
    ref = percentile(res, 0.999)
    floor = max(max(abs(v) for v in mono) * 0.002, 1e-5)
    guard = int(0.001 * sr)
    best, at, count, last = 0.0, None, 0, -sr
    for i, v in enumerate(res):
        if v < max(ref, floor) or any(a <= i <= b for a, b in skip):
            continue
        near = res[max(0, i - 3 * guard):max(0, i - guard)] + res[i + guard:i + 3 * guard]
        r = v / max(percentile(near, 0.9) if near else 0.0, floor)
        if r > best:
            best, at = r, i / sr
        if r > 20 and i - last > guard:
            count += 1
            last = i
    return {"ratio": round(best, 2), "at_s": None if at is None else round(at, 4), "count": count}


def band_levels(mono, sr, size=4096, frames=20):
    """Mean power in dB for low (under 300 Hz), mid and high (over 3 kHz); levels are absolute, so gain shows."""
    hop = max(size, (len(mono) - size) // max(1, frames - 1))
    bins = [0.0, 0.0, 0.0]
    count = 0
    for start in range(0, max(1, len(mono) - size + 1), hop):
        for i, v in enumerate(magnitudes(mono[start:start + size], size)):
            hz = i * sr / size
            bins[0 if hz < 300 else 1 if hz < 3000 else 2] += v * v
        count += 1
    return [round(db(math.sqrt(b / max(1, count)) / size), 1) for b in bins]


def quietest_stretch(mono, sr, within_db=3.0, frame_s=0.1):
    """Longest run of frames within within_db of the 10th-percentile frame: (start_s, seconds, rms_db)."""
    size = max(1, int(frame_s * sr))
    levels = [math.sqrt(sum(v * v for v in mono[i:i + size]) / size) for i in range(0, len(mono) - size + 1, size)]
    live = [v for v in levels if v > undb(-80)]  # generated takes pad with near-digital silence, which is not tone
    if not live:
        return 0.0, 0.0, db(0.0)
    limit = percentile(live, 0.10) * undb(within_db)
    levels = [v if v > undb(-80) else float("inf") for v in levels]
    best, run_start = (0, 0), None
    for i, v in enumerate(levels + [float("inf")]):
        if v <= limit:
            run_start = i if run_start is None else run_start
        elif run_start is not None:
            if i - run_start > best[1]:
                best = (run_start, i - run_start)
            run_start = None
    run = levels[best[0]:best[0] + best[1]]
    return best[0] * frame_s, best[1] * frame_s, db(math.sqrt(sum(v * v for v in run) / max(1, len(run))))


def seam_ratio(audio):
    """Loop seam: the jump from the last sample to the first, over the 99th percentile step. About 1 is smooth."""
    worst = 0.0
    for ch in audio.channels:
        if len(ch) < 16:
            continue
        steps = [abs(ch[i + 1] - ch[i]) for i in range(0, len(ch) - 1)]
        ref = percentile(steps, 0.99) or 1e-9
        worst = max(worst, abs(ch[0] - ch[-1]) / ref)
    return round(worst, 2)


def seam_spectral(audio, size=1024):
    """Change in log spectrum across the loop point, over the 99th percentile change between frames inside the file. Finds a join a sample step cannot."""
    x = audio.mono()
    if len(x) < size * 8:
        return 0.0
    hop = max(size, (len(x) - size) // 200)
    log = lambda f: [math.log1p(100 * v) for v in magnitudes(f, size)]
    dist = lambda p, q: math.sqrt(sum((u - v) ** 2 for u, v in zip(p, q)))
    frames = [log(x[i:i + size]) for i in range(0, len(x) - size, hop)]
    inner = [dist(p, q) for p, q in zip(frames, frames[1:])] if hop == size else [dist(log(x[i:i + size]), log(x[i + size:i + 2 * size])) for i in range(0, len(x) - 2 * size, hop)]
    return round(dist(log(x[:size]), log(x[-size:])) / max(percentile(inner, 0.99), 1e-9), 2)


def measure(audio):
    """One dictionary of readings for a file. Pure measurement; flags are added by flag()."""
    mono = audio.mono()
    sr = audio.sr
    r = {"seconds": round(audio.seconds, 4), "sr": sr, "channels": len(audio.channels)}
    peaks = [max((abs(v) for v in c), default=0.0) for c in audio.channels]
    peak = max(peaks, default=0.0)
    r["peak_db"] = round(db(peak), 2)
    if peak <= 1e-6:
        r["silent"] = True
        return r
    r["rms_db"] = round(db(math.sqrt(sum(v * v for v in mono) / len(mono))), 2)
    r["dc_db"] = round(max(db(abs(sum(c) / len(c))) for c in audio.channels), 1)
    # An end reads its last sample, or a quarter of its last step so a cut on a zero crossing still shows. A fade reaches zero smoothly.
    r["first_db"] = round(max(db(max(abs(c[0]), abs(c[1] - c[0]) * 0.25)) for c in audio.channels), 1)
    r["last_db"] = round(max(db(max(abs(c[-1]), abs(c[-1] - c[-2]) * 0.25)) for c in audio.channels), 1)
    env, hop = envelope(median3(mono), sr, 2.0)  # so a click cannot pose as the peak and hide inside the attack window
    epeak = max(env)
    ipeak = env.index(epeak)
    r["peak_s"] = round(ipeak * hop / sr, 4)
    first = next(i for i, v in enumerate(env) if v >= epeak * 0.01)
    r["lead_silence_s"] = round(first * hop / sr, 4)
    j = ipeak
    while j > 0 and env[j - 1] >= epeak * 0.1:
        j -= 1
    r["attack_ms"] = round((ipeak - j) * hop / sr * 1000, 1)
    frames = rms_frames(mono[ipeak * hop:], max(1, int(0.05 * sr)))
    floor = percentile(frames, 0.05) if len(frames) >= 4 else 0.0
    r["floor_db"] = round(db(floor), 1)
    # A floor is steady: at least 200 ms of frames within 3 dB of it, well under the peak.
    near = sum(1 for v in frames if floor > 0 and abs(db(max(v, 1e-9)) - db(floor)) <= 3)
    r["floor_steady"] = bool(floor > 0 and near * 0.05 >= 0.2 and db(epeak) - db(floor) >= 20)
    limit = max(epeak * 0.001, floor * 2)
    last = len(env) - 1
    while last > ipeak and env[last] < limit:
        last -= 1
    r["tail_s"] = round((last - ipeak) * hop / sr, 4)
    end = len(env) - 1
    while end > first and env[end] < epeak * 0.003:
        end -= 1
    r["sound_s"] = round((end - first + 1) * hop / sr, 4)
    r["end_silence_s"] = round(max(0.0, audio.seconds - (end + 1) * hop / sr), 4)
    runs = [_clip_runs(c) for c in audio.channels]
    r["flat_run"] = max(x[0] for x in runs)
    skip_end = (ipeak + 3) * hop
    r["click"] = click_scan(mono, sr, skip=[(max(0, j * hop - hop), skip_end)])
    r["onsets"] = len(onsets(mono, sr))
    r.update(spectrum_stats(mono, sr))
    return r


def mono_loss(audio):
    """dB lost when the channels are summed to mono, against their mean power. 0 for mono or identical channels, about 3 for unrelated ones."""
    if len(audio.channels) < 2:
        return 0.0
    chans = audio.channels
    n = min(len(c) for c in chans)
    k = len(chans)
    pw = sum(sum(v * v for v in c[:n]) for c in chans) / (k * n)
    if pw <= 0:
        return 0.0
    summed = sum((sum(c[i] for c in chans) / k) ** 2 for i in range(n)) / n
    return round(min(60.0, -10 * math.log10(max(summed, 1e-12) / pw)), 2)


def _decimate(x, k):
    return [sum(x[i:i + k]) / k for i in range(0, len(x) - k + 1, k)] if k > 1 else list(x)


def _xcorr(a, b):
    """Circular cross-correlation by FFT, zero-padded so lags up to len/2 do not wrap. c[l] = sum a[i] * b[i + l]."""
    n = 1
    while n < 2 * max(len(a), len(b)):
        n *= 2
    fa = fft(list(a) + [0.0] * (n - len(a)))
    fb = fft(list(b) + [0.0] * (n - len(b)))
    prod = [x.conjugate() * y for x, y in zip(fa, fb)]
    inv = fft([p.conjugate() for p in prod])
    return [v.real / n for v in inv]


def channel_lag(audio, max_ms=60.0):
    """Delay of the right channel against the left in ms (positive: right later) and the correlation there.
    Inter-channel delay of about 1.5-10 ms widens one source; past about 10-40 ms it splits into an echo (Boulanger ed., Csound Book ch. 25)."""
    if len(audio.channels) < 2:
        return None
    k = max(1, audio.sr // 12000)
    L, R = audio.channels[0], audio.channels[1]
    ip = max(range(len(L)), key=lambda i: abs(L[i]) + abs(R[i]))
    lo = max(0, ip - int(0.2 * audio.sr))
    seg = int(1.2 * audio.sr)
    a, b = _decimate(L[lo:lo + seg], k), _decimate(R[lo:lo + seg], k)
    ea, eb = math.sqrt(sum(v * v for v in a)), math.sqrt(sum(v * v for v in b))
    if ea * eb <= 1e-12:
        return None
    c = _xcorr(a, b)
    sr = audio.sr / k
    m = int(max_ms / 1000 * sr)
    lags = list(range(-m, m + 1))
    best = max(lags, key=lambda l: c[l % len(c)])
    return {"lag_ms": round(best / sr * 1000, 2), "corr": round(c[best % len(c)] / (ea * eb), 3)}


def noise_period(mono, sr, min_s=0.02, max_s=1.0):
    """Highest normalised autocorrelation at a lag between min_s and max_s, and that lag. Fresh noise reads near 0;
    a short noise buffer played on repeat reads high at its period (Wilson, Make: Analog Synthesizers ch. 3)."""
    k = max(1, sr // 4000)
    x = _decimate(mono[: int(2.5 * sr)], k)
    mean = sum(x) / len(x) if x else 0.0
    x = [v - mean for v in x]
    e = sum(v * v for v in x)
    if e <= 1e-12:
        return {"corr": 0.0, "lag_s": None}
    c = _xcorr(x, x)
    r = sr / k
    lo, hi = int(min_s * r), min(int(max_s * r), len(x) // 2)
    if hi <= lo:
        return {"corr": 0.0, "lag_s": None}
    best = max(range(lo, hi), key=lambda l: c[l])
    # Overlap shrinks with the lag; scale back up so a repeat late in the window still reads near 1.
    return {"corr": round(c[best] / e * len(x) / (len(x) - best), 3), "lag_s": round(best / r, 3)}


# Starting thresholds, calibrated as references/thresholds.md says.
LIMITS = {"tone_gap_db": 6.0, "dc_db": -60.0, "head_db": -50.0, "tail_db": -60.0, "click": 20.0, "floor_db": -60.0, "flat_run": 4,
          "lead_s": 0.05, "end_s": 0.25, "seam": 5.0, "seam_spectral": 1.0, "mono_loss_db": 3.0,
          "haas_echo_ms": 30.0, "haas_corr": 0.5, "noise_period": 0.3,
          "compare_band_db": 4.0, "compare_env_r": 0.95}


def flag(m, want_seconds=None, waive=(), loop=False, seam=None, spectral=None):
    """Turn readings into named flags. A flag means listen; it is not a verdict."""
    if m.get("silent"):
        return ["SILENT"]
    f = []
    if m["flat_run"] >= LIMITS["flat_run"]:
        f.append("CLIP")
    if m["dc_db"] > LIMITS["dc_db"]:
        f.append("DC")
    if not loop:
        if m["first_db"] > LIMITS["head_db"]:
            f.append("CUT_HEAD")
        if m["last_db"] > LIMITS["tail_db"]:
            f.append("CUT_TAIL")
        if m["lead_silence_s"] > LIMITS["lead_s"]:
            f.append("LEAD_SILENCE")
        if m["end_silence_s"] > LIMITS["end_s"]:
            f.append("END_SILENCE")
    if m["click"]["ratio"] > LIMITS["click"] and m["click"]["count"]:
        f.append("CLICK")
    if m["floor_db"] > LIMITS["floor_db"] and m["floor_steady"] and not loop:
        f.append("NOISE_FLOOR")
    if m["peak_db"] > -0.1:
        f.append("NO_HEADROOM")
    if want_seconds and abs(m["sound_s"] - want_seconds) > max(0.25 * want_seconds, 0.05):
        f.append("LENGTH")
    if loop and seam is not None and seam > LIMITS["seam"]:
        f.append("SEAM")
    if loop and spectral is not None and spectral > LIMITS["seam_spectral"]:
        f.append("SEAM_SPECTRAL")
    return [x for x in f if x not in waive]


# harvestwright: kevintngo-audio https://github.com/kevintngo/lumenwake tier - 2026-11-28
# The measure follows the report idea of lumenwake's sketch tool (MIT, credited in the CHANGELOG); written fresh from notes.
_FFT_TABLES = {}


def _power_spectrum(frame, n):
    """Power of the first n/2+1 bins of an n-point FFT (n a power of two); iterative, with cached tables."""
    tab = _FFT_TABLES.get(n)
    if tab is None:
        bits = n.bit_length() - 1
        tab = _FFT_TABLES[n] = ([int(bin(i)[2:].zfill(bits)[::-1], 2) for i in range(n)],
                                [cmath.exp(-2j * math.pi * k / n) for k in range(n // 2)])
    rev, tw = tab
    m = len(frame)
    x = [complex(frame[r]) if r < m else 0j for r in rev]
    size = 2
    while size <= n:
        half, step = size // 2, n // size
        for k in range(half):
            w = tw[k * step]
            for i in range(k, n, size):
                j = i + half
                t = w * x[j]
                x[j] = x[i] - t
                x[i] += t
        size *= 2
    return [c.real * c.real + c.imag * c.imag for c in x[: n // 2 + 1]]


def to_rate(mono, sr, target):
    """Rough downsample for measuring: a moving average as wide as the ratio, then linear interpolation."""
    if sr == target:
        return mono
    ratio = sr / float(target)
    k = max(1, int(round(ratio)))
    if k > 1:
        acc, sm = 0.0, []
        for i, v in enumerate(mono):
            acc += v
            if i >= k:
                acc -= mono[i - k]
            sm.append(acc / k)
        mono = sm
    out, last = [], len(mono) - 1
    for i in range(int(len(mono) / ratio)):
        p = i * ratio
        j = int(p)
        f = p - j
        out.append(mono[j] * (1 - f) + (mono[j + 1] if j < last else 0.0) * f)
    return out


def _band_index(n, sr, per_octave, lo=20.0):
    """Band number for each FFT bin (None outside), bands per_octave to the octave from lo up to Nyquist or 12.9 kHz."""
    top = min(12900.0, sr * 0.5)
    nb = int(math.floor(per_octave * math.log(top / lo, 2) + 1e-9))
    idx = []
    for b in range(n // 2 + 1):
        f = b * sr / float(n)
        k = int(math.floor(per_octave * math.log(f / lo, 2))) if f >= lo else -1
        idx.append(k if 0 <= k < nb else None)
    return idx, nb


def _pearson(a, b):
    n = len(a)
    if n < 2:
        return 1.0
    ma, mb = sum(a) / n, sum(b) / n
    va, vb = sum((v - ma) ** 2 for v in a), sum((v - mb) ** 2 for v in b)
    if va < 1e-12 or vb < 1e-12:
        return 1.0 if va < 1e-12 and vb < 1e-12 else 0.0
    return sum((p - ma) * (q - mb) for p, q in zip(a, b)) / math.sqrt(va * vb)


def compare(ref, test, floor_db=50.0, max_s=30.0):
    """How far a re-encoded or re-synthesized sound is from its reference, blind to phase.

    Both are folded to mono, brought to the lower of the two rates and cut to the shorter length. Returns
    band_db (mean absolute third-octave level difference over 10 ms frames, cells where both sit more than floor_db
    under the reference's loudest cell left out), env_r (correlation of the 5 ms RMS level in dB, floored the same
    way), lts_db (long-term spectrum difference at a twelfth of an octave, 40 dB floor) and level_db (test minus
    reference RMS). Level is not matched first, so a gain shows in band_db and lts_db too. Heuristic readings only.
    """
    sr = min(ref.sr, test.sr)
    a, b = to_rate(ref.mono(), ref.sr, sr), to_rate(test.mono(), test.sr, sr)
    n = min(len(a), len(b), int(max_s * sr))
    if n < max(2, sr // 100):
        raise AudioError("compare needs at least 10 ms of sound in both files")
    a, b = a[:n], b[:n]
    win = 1 << int(round(math.log(sr * 0.0427, 2)))
    nfft, hop = 2 * win, max(1, int(round(sr * 0.01)))
    hann = [0.5 - 0.5 * math.cos(2 * math.pi * i / (win - 1)) for i in range(win)]
    third, n3 = _band_index(nfft, sr, 3)
    twelfth, n12 = _band_index(nfft, sr, 12)
    used12 = sorted(set(k for k in twelfth if k is not None))

    def analyse(x):
        pad = [0.0] * (win // 2) + list(x) + [0.0] * win
        cells, lts = [], [0.0] * n12
        for i in range(0, n, hop):
            ps = _power_spectrum([pad[i + j] * hann[j] for j in range(win)], nfft)
            row = [0.0] * n3
            for k3, k12, p in zip(third, twelfth, ps):
                if k3 is not None:
                    row[k3] += p
                if k12 is not None:
                    lts[k12] += p
            cells.append([10 * math.log10(v + 1e-20) for v in row])
        return cells, [10 * math.log10(lts[k] / len(cells) + 1e-20) for k in used12]

    (ca, la), (cb, lb) = analyse(a), analyse(b)
    floor = max(max(r) for r in ca) - floor_db
    total, count = 0.0, 0
    for ra, rb in zip(ca, cb):
        for p, q in zip(ra, rb):
            if p > floor or q > floor:
                total += abs(max(p, floor) - max(q, floor))
                count += 1
    lfloor = max(la) - 40.0
    lts = [abs(max(p, lfloor) - max(q, lfloor)) for p, q in zip(la, lb) if p > lfloor or q > lfloor]
    step = max(1, int(round(sr * 0.005)))

    def env(x):
        return [10 * math.log10(sum(v * v for v in x[i:i + step]) / step + 1e-20) for i in range(0, n - step + 1, step)]

    ea, eb = env(a), env(b)
    efloor = (max(ea) if ea else 0.0) - floor_db
    ra, rb = math.sqrt(sum(v * v for v in a) / n), math.sqrt(sum(v * v for v in b) / n)
    return {"sr": sr, "seconds": round(n / float(sr), 3), "band_db": round(total / count, 2) if count else 0.0,
            "env_r": round(_pearson([max(v, efloor) for v in ea], [max(v, efloor) for v in eb]), 3),
            "lts_db": round(sum(lts) / len(lts), 2) if lts else 0.0, "level_db": round(db(rb) - db(ra), 2)}
