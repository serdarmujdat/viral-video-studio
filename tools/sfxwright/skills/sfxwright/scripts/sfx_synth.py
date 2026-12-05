"""Procedural sound recipes for sfxwright. Standard library only, deterministic for a seed, no model and no licence question.

The physical models follow published descriptions (Cook, Real Sound Synthesis; Farnell, Designing Sound), written fresh
from notes; no patches are ported. Retro recipes are a small original take on the sfxr idea. How good each one sounds
is for a blind listen to decide: see references/routes.md.
"""
# harvestwright: open-water https://github.com/Leonxlnx/open-water tier - 2026-12-04
# harvestwright: procedural-fire https://github.com/Leonxlnx/procedural-fire tier - 2026-12-04
# harvestwright: claude-of-duty https://github.com/Leonxlnx/claude-of-duty tier A 2026-12-04
# harvestwright: merge-conflict https://github.com/Leonxlnx/merge-conflict tier - 2026-12-04
import math
import inspect
import random
import re


def _lp(x, hz, sr):
    a = 1 - math.exp(-2 * math.pi * hz / sr)
    y, out = 0.0, []
    for v in x:
        y += a * (v - y)
        out.append(y)
    return out


def _hp(x, hz, sr):
    return [a - b for a, b in zip(x, _lp(x, hz, sr))]


def _bp(x, hz, q, sr):
    """Two-pole band-pass (RBJ constant peak gain)."""
    w = 2 * math.pi * min(hz, sr * 0.45) / sr
    al = math.sin(w) / (2 * q)
    a0 = 1 + al
    b0, b2, a1, a2 = al / a0, -al / a0, -2 * math.cos(w) / a0, (1 - al) / a0
    x1 = x2 = y1 = y2 = 0.0
    out = []
    for v in x:
        y = b0 * v + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, v, y1, y
        out.append(y)
    return out


def _noise(n, rng):
    return [rng.uniform(-1, 1) for _ in range(n)]


def _coloured(n, rng, colour="white"):
    """White is flat; pink falls 3 dB an octave (even beds, surf, rain wash); brown falls 6 dB (rumble, distant wind) (Boulanger ed., Csound Book ch. 16)."""
    w = _noise(n, rng)
    if colour == "white":
        return w
    if colour == "pink":  # Kellet's economy filter, within about 0.5 dB of -3 dB/octave above 40 Hz at 44.1 kHz
        b0 = b1 = b2 = 0.0
        out = []
        for v in w:
            b0 = 0.99765 * b0 + v * 0.0990460
            b1 = 0.96300 * b1 + v * 0.2965164
            b2 = 0.57000 * b2 + v * 1.0526913
            out.append(b0 + b1 + b2 + v * 0.1848)
    elif colour == "brown":
        y, out = 0.0, []
        for v in w:
            y = 0.998 * y + v * 0.02
            out.append(y)
    else:
        raise ValueError("colour must be white, pink or brown")
    top = max(abs(v) for v in out) or 1.0
    return [v / top for v in out]


def _mix(n, *parts):
    out = [0.0] * n
    for gain, start, p in parts:
        for i, v in enumerate(p):
            j = i + start
            if j >= n:
                break
            out[j] += gain * v
    return out


def _resonator(x, hz, t60, sr):
    r = 10 ** (-3 / (t60 * sr))
    c1, c2 = 2 * r * math.cos(2 * math.pi * min(hz, sr * 0.45) / sr), r * r
    y1 = y2 = 0.0
    out = []
    for v in x:
        y = c1 * y1 - c2 * y2 + v
        y2, y1 = y1, y
        out.append(y)
    return out


def _finish(x, sr, peak=0.7, fade_ms=8.0, attack_ms=0.5):
    """Remove DC, fade to exact zero at both ends, set the peak."""
    if not x:
        return x
    mean = sum(x) / len(x)
    x = [v - mean for v in x]
    x = _trim_silence(x, sr)
    a, f = max(1, int(attack_ms * sr / 1000)), max(1, int(fade_ms * sr / 1000))
    n = len(x)
    for i in range(min(a, n)):
        x[i] *= i / a
    for i in range(min(f, n)):
        x[n - 1 - i] *= i / f
    top = max(abs(v) for v in x) or 1.0
    return [v * peak / top for v in x]


def _trim_silence(x, sr):
    top = max((abs(v) for v in x), default=0.0)
    end = len(x)
    while end > 1 and abs(x[end - 1]) < top * 0.001:
        end -= 1
    return x[:min(len(x), end + int(0.002 * sr))]


def shaker(sr, rng, seconds=0.6, beans=64, res=3200.0, pole=0.96, shakes=1, sound_decay=0.95, system_decay=0.999):
    """Particle collisions through one resonance: gravel, scrapes, ice, maracas (after Cook's PhISEM model)."""
    n = int(seconds * sr)
    k = sr / 22050.0
    sd, syd = sound_decay ** (1 / k), system_decay ** (1 / k)
    gain = math.log(max(beans, 2)) / math.log(4) * 40 / max(beans, 1) / 32768
    c0, c1 = -pole * 2 * math.cos(2 * math.pi * res / sr), pole * pole
    period = max(1, n // max(shakes, 1))
    prob = beans / 1024.0 / k
    tt, e, l, y1, y2 = 7.0, 0.0, 0.0, 0.0, 0.0
    out = []
    for i in range(n):
        if i % period == 0:
            tt = 0.0
        if tt < 2 * math.pi:
            tt += 2 * math.pi / sr / 0.05
            e += (1 - math.cos(tt)) * 200 / k
        e *= syd
        if rng.random() < prob:
            l += gain * e
        x = l * rng.uniform(-1, 1)
        l *= sd
        x -= y1 * c0 + y2 * c1
        y2, y1 = y1, x
        out.append(y1 - y2)
    return _finish(out, sr)


MATERIALS = {
    "wood": ((180, 0.05), (440, 0.04), (930, 0.025), (1720, 0.015)),
    "metal": ((610, 0.9), (1480, 0.7), (2730, 0.5), (4310, 0.35), (6230, 0.2), (8150, 0.12)),
    "glass": ((1240, 0.35), (2960, 0.25), (5170, 0.15), (7900, 0.08)),
    "stone": ((300, 0.03), (830, 0.02), (2100, 0.012), (4200, 0.008)),
    "plastic": ((520, 0.03), (1340, 0.025), (2850, 0.012)),
}


def modal(sr, rng, material="wood", hardness=0.6, size=1.0, seconds=None, strike=None, velocity=None):
    """A struck object: a sum of decaying resonances excited by a short noisy pulse.

    strike (0-1, optional): where it is hit along the object; mode i is weighted by |sin(i*pi*strike)|,
    so a hit at the middle (0.5) drops every second mode and a hit near the end keeps the high ones
    (Bilbao, Numerical Sound Synthesis sec. 1.2.2: modal weights come from the excitation point).
    velocity (0-1, optional): a harder hit is a shorter contact and so a brighter sound (sec. 7.5.1).
    Both left out: the sound is the same as before 0.1.23.
    """
    modes = MATERIALS.get(material)
    if not modes:
        raise ValueError("material must be one of " + ", ".join(sorted(MATERIALS)))
    longest = max(t for _, t in modes)
    seconds = seconds or min(3.0, longest * 7 * size + 0.05)
    n = int(seconds * sr)
    contact = 0.0005 + 0.004 * (1 - hardness)
    bright = 800 + 14000 * hardness
    if velocity is not None:
        v = min(1.0, max(0.0, float(velocity)))
        contact *= 1.6 - 1.2 * v
        bright *= 0.5 + v
    pulse_len = max(4, int(sr * contact))
    pulse = [math.sin(math.pi * i / pulse_len) ** 2 for i in range(pulse_len)]
    exc = [p * (0.6 + 0.4 * rng.uniform(-1, 1)) for p in pulse] + [0.0] * (n - pulse_len)
    exc = _lp(exc, min(bright, sr * 0.45), sr)
    parts = []
    for i, (f, t) in enumerate(modes):
        hz = f / size * rng.uniform(0.985, 1.015)
        res = _resonator(exc, hz, t * size * rng.uniform(0.9, 1.1), sr)
        top = max(abs(v) for v in res) or 1.0
        gain = rng.uniform(0.6, 1.0) / (i + 1) ** (1.3 - hardness * 0.8) / top
        if strike is not None:
            gain *= 0.05 + abs(math.sin((i + 1) * math.pi * min(1.0, max(0.0, float(strike)))))
        parts.append((gain, 0, res))
    return _finish(_mix(n, *parts), sr, attack_ms=0.05)


SURFACES = {
    "gravel": dict(beans=420, res=5200, pole=0.9, body="stone", grit=1.0),
    "wood": dict(beans=24, res=1500, pole=0.92, body="wood", grit=0.25),
    "stone": dict(beans=30, res=3100, pole=0.88, body="stone", grit=0.3),
    "metal": dict(beans=20, res=3800, pole=0.97, body="metal", grit=0.2),
    "grass": dict(beans=300, res=4300, pole=0.75, body=None, grit=1.0),
    "snow": dict(beans=500, res=2100, pole=0.8, body=None, grit=1.0),
}


def footstep(sr, rng, surface="gravel", weight=0.6, state="walk"):
    """One step: heel, then ball, as three force pulses (heel, outstep, ball) driving a surface texture and a body thud."""
    s = SURFACES.get(surface)
    if not s:
        raise ValueError("surface must be one of " + ", ".join(sorted(SURFACES)))
    seconds = {"walk": 0.42, "run": 0.24, "sneak": 0.6}.get(state, 0.42)
    n = int(seconds * sr)
    w = {"walk": (1.0, 0.55, 0.75), "run": (0.5, 0.5, 1.0), "sneak": (0.4, 0.5, 0.35)}.get(state, (1.0, 0.55, 0.75))

    def pulse(x):
        return abs(1.5 * (1 - x) * 3.3333 * (x ** 3 - x)) if 0 <= x <= 1 else 0.0
    force = [0.0] * n
    for wt, start, width in ((w[0], 0.0, 0.32), (w[1], 0.16, 0.42), (w[2], 0.36, 0.4)):
        for i in range(n):
            x = (i / n - start) / width
            force[i] += wt * pulse(x)
    k = sr / 22050.0
    c0 = -s["pole"] * 2 * math.cos(2 * math.pi * s["res"] * rng.uniform(0.9, 1.1) / sr)
    c1 = s["pole"] ** 2
    prob = s["beans"] / 1024.0 / k
    l, y1, y2 = 0.0, 0.0, 0.0
    sd = 0.93 ** (1 / k)
    tex = []
    for i in range(n):
        if rng.random() < prob * force[i]:
            l += force[i] * rng.uniform(0.4, 1.0)
        x = l * rng.uniform(-1, 1)
        l *= sd
        x -= y1 * c0 + y2 * c1
        y2, y1 = y1, x
        tex.append(y1 - y2)
    top = max(abs(v) for v in tex) or 1.0
    tex = [v / top for v in tex]
    thump = _lp([force[i] * rng.uniform(-1, 1) for i in range(n)], 120 + 120 * (1 - weight), sr)
    top = max(abs(v) for v in thump) or 1.0
    parts = [(s["grit"], 0, tex), (0.3 + 0.8 * weight, 0, [v / top for v in thump])]
    if s["body"]:
        parts.append((0.7, 0, modal(sr, rng, s["body"], hardness=0.35, size=1.2 + weight, seconds=seconds)))
    return _finish(_mix(n, *parts), sr)


def click(sr, rng, hz=5000.0, q=12.0, decay_ms=20.0):
    n = int((decay_ms * 3 + 2) / 1000 * sr)
    d = decay_ms / 1000 * sr
    x = [rng.uniform(-1, 1) * min(1.0, i / max(1, 0.001 * sr)) * math.exp(-i / (d / 2.2)) for i in range(n)]
    return _finish(_bp(x, hz, q, sr), sr, attack_ms=0.2)


def switch(sr, rng, kind="plastic"):
    """A panel switch: low clicks read as plastic and come first, high clicks read as metal and follow about 10 ms later."""
    n = int(0.09 * sr)
    gap = int(0.01 * sr)
    parts = [(1.0, 0, click(sr, rng, 3000 * rng.uniform(0.95, 1.05))), (0.8, int(0.002 * sr), click(sr, rng, 4000 * rng.uniform(0.95, 1.05))),
             (0.6, gap, click(sr, rng, 5000 * rng.uniform(0.95, 1.05))), (0.45 if kind == "plastic" else 0.9, gap + int(0.002 * sr), click(sr, rng, 7000 * rng.uniform(0.95, 1.05)))]
    x = _mix(n, *parts)
    # Short low-passed feedback delay as the body of the case.
    d = int(0.0035 * sr)
    y = 0.0
    for i in range(d, n):
        y += 0.3 * (x[i - d] - y)
        x[i] += 0.45 * y
    return _finish(x, sr, attack_ms=0.1)


def beep(sr, rng, hz=800.0, seconds=0.12, second_hz=None):
    n = int(seconds * sr)
    tones = [hz] if not second_hz else [hz, second_hz]
    each = n // len(tones)
    x = []
    phase = 0.0
    for f in tones:
        for i in range(each):
            phase += 2 * math.pi * f / sr
            ramp = min(1.0, i / (0.003 * sr), (each - i) / (0.003 * sr))
            x.append(math.sin(phase) * ramp)
    return _finish(x, sr, fade_ms=3)


def wind(sr, rng, seconds=8.0, strength=0.5, gentle=False, colour="white"):
    """Wind from a slow speed curve, with a background band and two whistles reading that curve at different delays."""
    n = int(seconds * sr)
    g = _lp(_noise(n, rng), 0.5, sr)
    s = _lp(_noise(n, rng), 3.0, sr)
    speed = []
    for i in range(n):
        base = (math.sin(2 * math.pi * i / sr / max(seconds, 10.0)) + 1) * 0.25 * strength + strength * 0.25
        gust = g[i] * 50 * ((base + 0.5) ** 2 - 0.125) * 0.12
        squall = 0.0 if gentle else s[i] * 50 * (8 * (max(base, 0.4) - 0.4)) ** 2 * 0.04
        speed.append(max(0.0, min(1.0, base + gust + squall)))
    bed = _bp(_coloured(n, rng, colour), 800, 0.6, sr) if colour != "brown" else _lp(_coloured(n, rng, colour), 600, sr)
    bed = [v * (speed[i] + 0.2) for i, v in enumerate(bed)]
    out = [1.0 * v for v in bed]
    for (lo, hi, delay, lev) in ((600, 1000, 0.1, 0.5), (1000, 2000, 1.0, 0.3)):
        if gentle:
            lev *= 0.25
        src = _noise(n, rng)
        y1 = y2 = 0.0
        d = int(delay * sr)
        for i in range(n):
            sp = speed[max(0, i - d)]
            f = lo + (hi - lo) * sp
            r = 0.998
            c1 = 2 * r * math.cos(2 * math.pi * f / sr)
            y = c1 * y1 - r * r * y2 + src[i] * 0.004
            y2, y1 = y1, y
            out[i] += lev * y * (sp + 0.12) ** 2
    if gentle:
        out = _lp(out, 2600, sr)
    return _finish(out, sr, fade_ms=200, attack_ms=200)


def fire(sr, rng, seconds=6.0, crackle=9.0, broadband=0.3, sizes="powerlaw", cluster=0.0):
    """Hiss, lapping and crackle events (after Farnell's fire breakdown).

    broadband: share of each crackle that is raw noise, so crackles hit every band at once (0 is the 0.3.0 sound).
    sizes: powerlaw draws crackle energy from a truncated Pareto (b 1.6 over 20 dB, amplitude E^0.4); uniform is the old draw.
    cluster: Hawkes branching ratio (mean children per crackle, 70 ms kernel); 0 is a plain Poisson stream.
    """
    if not 0 <= broadband <= 1:
        raise ValueError("broadband must be 0..1")
    if sizes not in ("powerlaw", "uniform"):
        raise ValueError("sizes must be powerlaw or uniform")
    if not 0 <= cluster < 1:
        raise ValueError("cluster must be 0..1 (below 1)")
    n = int(seconds * sr)
    w = _noise(n, rng)
    mod = _lp(_noise(n, rng), 40, sr)
    top = max(abs(v) for v in mod) or 1.0
    hiss = _hp([w[i] * (2 * mod[i] / top) ** 4 for i in range(n)], 1000, sr)
    lap = _bp(_lp(_noise(n, rng), 160, sr), 60, 1.2, sr)
    top = max(abs(v) for v in lap) or 1.0
    lap = [max(-0.8, min(0.8, 1.6 * v / top)) for v in lap]
    events = []
    emax = 100.0  # 20 dB energy range

    def crack_at(t):
        size = int(sr * rng.uniform(0.004, 0.03))
        hz = math.exp(rng.uniform(math.log(600), math.log(9000)))
        burst = [rng.uniform(-1, 1) * (1 - i / size) ** 2 for i in range(size)]
        if sizes == "powerlaw":
            e = (1 - rng.random() * (1 - emax ** -0.6)) ** (-1 / 0.6)
            gain = (e / emax) ** 0.4
        else:
            gain = rng.uniform(0.2, 1.0) ** 2
        band = _bp(burst, hz, 2.5, sr)
        if broadband:
            bt = max(abs(v) for v in band) or 1.0
            band = [(1 - broadband) * band[j] / bt + broadband * burst[j] for j in range(size)]
        events.append((gain, int(t * sr), band))

    t = 0.0
    if not cluster:  # same draw order as 0.3.0, so broadband=0 sizes=uniform renders the old sound exactly
        while t < seconds:
            t += rng.expovariate(crackle)
            crack_at(t)
    else:  # Hawkes: immigrants at crackle*(1-cluster), each sets off Poisson(cluster) children ~70 ms later
        times = []
        while True:
            t += rng.expovariate(crackle * (1 - cluster))
            if t >= seconds:
                break
            times.append(t)
        i = 0
        while i < len(times):
            k, p = 0, math.exp(-cluster)
            u, c = rng.random(), p
            while u > c and k < 8:
                k += 1
                p *= cluster / k
                c += p
            for _ in range(k):
                tc = times[i] + rng.expovariate(1 / 0.07)
                if tc < seconds:
                    times.append(tc)
            i += 1
        for t in sorted(times):
            crack_at(t)
    top = 1.0
    crack = _mix(n, *events)
    tc = max(abs(v) for v in crack) or top
    th = max(abs(v) for v in hiss) or top
    return _finish([0.25 * hiss[i] / th + 0.55 * lap[i] + 0.5 * crack[i] / tc for i in range(n)], sr, fade_ms=120, attack_ms=60)


def explosion(sr, rng, seconds=3.5, distance=0.0):
    """Shock, three falling blasts and a low fireball (after Farnell's breakdown). Add debris as separate layers."""
    n = int(seconds * sr)
    shock_n = int(0.012 * sr)
    phase = 0.0
    shock = []
    for i in range(shock_n):
        r = 1 - i / shock_n
        phase += 2 * math.pi * 1000 * r * r / sr
        shock.append(math.sin(phase) * r)
    parts = [(1.0 * (1 - distance), 0, shock)]
    at = int(0.002 * sr)
    for j, (hz, q) in enumerate(((7000, 1.5), (3500, 2.5), (1500, 5.0))):
        size = int(0.03 * sr)
        b = [rng.uniform(-1, 1) * (1 - i / size) for i in range(size)]
        b = _bp(b, hz * (1 - 0.7 * distance), q, sr)
        top = max(abs(v) for v in b) or 1.0
        parts.append((0.9 * (1 - 0.5 * distance) / (j + 1), at, [max(-1, min(1, 2.2 * v / top)) for v in b]))
        at += int(rng.uniform(0.005, 0.03) * sr)
    raw = _noise(n, rng)
    ball = []
    y = 0.0
    rise = 0.1 * sr
    for i in range(n):
        x = i / n
        hz = 40 + 100 * (1 - abs(2 * x - 1)) if x < 0.5 else 140 - 100 * (x - 0.5) * 2
        y += (1 - math.exp(-2 * math.pi * hz / sr)) * (raw[i] - y)
        lev = min(1.0, i / rise) * (1 - x) ** 4
        ball.append(max(-1.0, min(1.0, y * lev * 22)))
    parts.append((0.95, int(0.004 * sr), _hp(ball, 18, sr)))
    return _finish(_mix(n, *parts), sr, fade_ms=60, attack_ms=0.02)


def _doppler(t, speed, near=0.25):
    """Pitch ratio and gain of a source passing a listener at time t (0-1), closest at t=0.5.

    speed is the source speed over the speed of sound. The pitch falls fastest and the level peaks at the
    closest point (Loy, Musimathics vol. 1 sec. 7.12; book rule, checked only by the unit test).
    """
    x = (t - 0.5) * 2
    dist = math.hypot(x, near)
    return 1 / (1 + speed * x / dist), near / dist


def whoosh(sr, rng, seconds=0.8, lo=300.0, hi=4200.0, q=1.2, passby=0.0):
    """Filtered noise with a band sweeping up and back, loudest at the pass; passby=0.05-0.5 bends it like a passing source instead."""
    n = int(seconds * sr)
    x = _noise(n, rng)
    y1 = y2 = 0.0
    out = []
    mid = math.sqrt(lo * hi)
    for i in range(n):
        t = i / n
        shape = math.sin(math.pi * t) ** 2
        f = lo + (hi - lo) * shape
        if passby:
            ratio, gain = _doppler(t, float(passby))
            f, shape = min(hi, mid * ratio), gain * math.sin(math.pi * t) ** 0.5
        w = 2 * math.pi * f / sr
        al = math.sin(w) / (2 * q)
        y = (al * x[i] + 2 * math.cos(w) * y1 - (1 - al) * y2) / (1 + al)
        y2, y1 = y1, y
        out.append(y * shape)
    return _finish(out, sr, fade_ms=20, attack_ms=10)


def creak(sr, rng, seconds=1.2, hz=420.0):
    """Stick-slip: impulses with a shrinking gap, then a pitched pulse train, through a few wood modes."""
    n = int(seconds * sr)
    x = [0.0] * n
    t = 0.0
    gap = 0.05
    while t < seconds:
        i = int(t * sr)
        if i < n:
            x[i] = rng.uniform(0.5, 1.0) * rng.choice((-1, 1))
        prog = t / seconds
        gap = max(1.0 / hz, 0.05 * (1 - prog) ** 2 + 1.0 / hz) * rng.uniform(0.85, 1.15)
        t += gap
    parts = [(1.0, 0, _resonator(x, f, tt, sr)) for f, tt in ((hz, 0.03), (hz * 2.7, 0.02), (hz * 5.1, 0.012))]
    return _finish(_mix(n, *parts), sr, fade_ms=30, attack_ms=1)


def _retro(sr, rng, seconds, f0, f1, duty=0.5, vib=0.0, noise=False, punch=0.0, steps=None):
    n = int(seconds * sr)
    phase = 0.0
    hold = 0
    val = 0.0
    x = []
    for i in range(n):
        t = i / n
        f = f0 * (f1 / f0) ** t if steps is None else steps[min(len(steps) - 1, int(t * len(steps)))]
        if vib:
            f *= 1 + vib * math.sin(2 * math.pi * 14 * i / sr)
        phase += f / sr
        if noise:
            hold += 1
            if hold >= max(1, int(sr / max(f, 1) / 2)):
                val, hold = rng.choice((-1.0, 1.0)), 0
            s = val
        else:
            s = 1.0 if (phase % 1.0) < duty else -1.0
        env = min(1.0, (1 + punch * math.exp(-t * 20)) * (1 - t) ** 1.5)
        x.append(s * env)
    return _finish(_lp(x, 9000, sr), sr, fade_ms=3, attack_ms=0.3)


def retro(sr, rng, kind="coin"):
    """Chip-style sounds. Pick a seed for a new variation."""
    u = rng.uniform
    if kind == "coin":
        a = u(900, 1300)
        return _retro(sr, rng, u(0.22, 0.32), a, a, duty=0.5, steps=[a, a * u(1.3, 1.5)])
    if kind == "laser":
        return _retro(sr, rng, u(0.12, 0.28), u(1000, 2200), u(120, 300), duty=u(0.15, 0.5))
    if kind == "jump":
        return _retro(sr, rng, u(0.15, 0.28), u(180, 320), u(500, 900), duty=u(0.25, 0.5))
    if kind == "hit":
        return _retro(sr, rng, u(0.08, 0.18), u(1800, 3500), u(150, 400), noise=True, punch=0.5)
    if kind == "explode":
        return _retro(sr, rng, u(0.35, 0.7), u(1200, 2400), u(60, 140), noise=True, punch=0.8)
    if kind == "powerup":
        a = u(300, 500)
        return _retro(sr, rng, u(0.35, 0.55), a, a, duty=0.5, steps=[a * 2 ** (k / 12) for k in (0, 4, 7, 12, 16, 19)])
    if kind == "blip":
        a = u(500, 1200)
        return _retro(sr, rng, u(0.05, 0.09), a, a, duty=u(0.25, 0.5))
    raise ValueError("retro kind must be coin, laser, jump, hit, explode, powerup or blip")


def _chirp(sr, rng, size, out, start):
    """One surfacing bubble: a sine whose pitch rises on 1-(1-t)^4, level on a 6th-power decay (Farnell ch. 35)."""
    dur = max(0.008, 0.09 * size)
    f0 = 2000.0 * (1.15 - size) + 300.0 * rng.random()
    n = int(dur * sr)
    ph = 0.0
    amp = 0.1 + size
    for i in range(n):
        t = i / n
        ph += f0 * (1 + 1.5 * (1 - (1 - t) ** 4)) / sr
        j = start + i
        if j >= len(out):
            break
        out[j] += amp * math.sin(2 * math.pi * ph) * (1 - t) ** 6 * min(1.0, i / (0.002 * sr))


def bubbles(sr, rng, seconds=3.0, size=0.5, jitter=0.4, rate=12.0, keep=0.7):
    """Bubbles surfacing in water: pitch from size, Poisson gaps, some events dropped (after Farnell, Designing Sound ch. 35)."""
    n = int(seconds * sr)
    out = [0.0] * n
    t = rng.expovariate(rate)
    while t < seconds:
        if rng.random() < keep:
            s = min(1.0, max(0.05, size + rng.uniform(-jitter, jitter) * size))
            _chirp(sr, rng, s, out, int(t * sr))
        t += rng.expovariate(rate)
    return _finish(_hp(out, 300, sr), sr, fade_ms=20, attack_ms=1)


def rain(sr, rng, seconds=6.0, rate=900.0, surface="hard", bed=0.15, colour="white"):
    """Rain: Poisson-timed parabolic drop clicks (short ones higher), high-passed, over a quiet noise bed; surface=hard|water|mixed (after Farnell ch. 38)."""
    if surface not in ("hard", "water", "mixed"):
        raise ValueError("rain surface must be hard, water or mixed")
    n = int(seconds * sr)
    out = [0.0] * n
    t = rng.expovariate(rate)
    while t < seconds:
        start = int(t * sr)
        if surface == "hard" or (surface == "mixed" and rng.random() < 0.8):
            per = 0.0001 + 0.012 * rng.random() ** 2
            m = max(2, int(per * sr))
            amp = math.sqrt(per / 0.012) * rng.uniform(0.3, 1.0)
            for i in range(m):
                if start + i >= n:
                    break
                u = 2 * i / m - 1
                out[start + i] += amp * (1 - u * u)
        elif rng.random() < 0.05:
            _chirp(sr, rng, rng.uniform(0.05, 0.3), out, start)
        t += rng.expovariate(rate)
    drops = _hp(out, 900, sr)
    noise = _lp(_coloured(n, rng, colour), 2500, sr)
    return _finish(_mix(n, (1.0, 0, drops), (bed, 0, noise)), sr, fade_ms=200, attack_ms=200)


def motor(sr, rng, seconds=2.5, rpm=6000.0, poles=4, spinup=0.3, spindown=0.6, brush=0.05):
    """Small electric motor: torque pulses at rpm/60 x poles, brush noise, fast spin-up and linear spin-down (after Farnell ch. 44); brush above 0.08 trips the CLICK check on purpose."""
    n = int(seconds * sr)
    up, down = int(spinup * sr), int(spindown * sr)
    base = rpm / 60.0
    hiss = _bp(_noise(n, rng), 4000, 0.7, sr)
    ph, x = 0.0, []
    for i in range(n):
        if i < up:
            s = 1 - (1 - i / up) ** 6
        elif i > n - down:
            s = max(0.0, (n - i) / down)
        else:
            s = 1.0
        s *= 1 + 0.004 * math.sin(2 * math.pi * 3.1 * i / sr)
        ph += base * s / sr
        c = math.cos(2 * math.pi * ph * poles)
        pulse = 1 / (1 + 4 * (1 - c))
        click = math.sin(math.pi * (ph % 1.0)) ** 16
        x.append(s * (pulse + brush * click * hiss[i]))
    return _finish(_hp(x, 40, sr), sr, fade_ms=20, attack_ms=5)


def cricket(sr, rng, seconds=4.0, carrier=4500.0, pulses=7, period=0.7, pulse_rate=58.0):
    """Field cricket: bursts of pulses near 4.5 kHz, pitch drooping 10%, two wings slightly apart (after Farnell ch. 50)."""
    n = int(seconds * sr)
    out = [0.0] * n
    burst = pulses / pulse_rate
    t = 0.0
    while t < seconds:
        start = int(t * sr)
        m = int(burst * sr)
        ph1 = ph2 = 0.0
        for i in range(m):
            j = start + i
            if j >= n:
                break
            u = i / m
            k = int(u * pulses)
            v = (u * pulses) - k
            env = (0.25 + 0.25 * k / max(1, pulses - 1)) * max(0.0, 1 - 4 * (v - 0.5) ** 2) if v < 1 else 0.0
            f = carrier * (1 - 0.1 * u)
            ph1 += (f - 100) / sr
            ph2 += (f + 100) / sr
            s = math.sin(2 * math.pi * ph1) + math.sin(2 * math.pi * ph2) + 0.3 * math.sin(4 * math.pi * ph1)
            out[j] += env * s
        t += period * rng.uniform(0.95, 1.05)
    return _finish(out, sr, fade_ms=20, attack_ms=1)


def pluck(sr, rng, hz=220.0, t60=0.8):
    """Plucked string (Karplus-Strong): a noise-filled delay line fed back through a two-point average; highs die first."""
    n = int(t60 * 1.6 * sr)
    damp = 10 ** (-3.0 / (t60 * float(hz)))
    size = max(2, int(round(sr / float(hz) - 0.5)))
    line = _noise(size, rng)
    mean = sum(line) / size
    line = [v - mean for v in line]  # a DC offset would never decay and would sit under the tail as a floor
    out = []
    for i in range(n):
        j = i % size
        v = line[j]
        out.append(v)
        line[j] = damp * 0.5 * (v + line[(i + 1) % size])
    return _finish(out, sr, attack_ms=2.0)


def granular(sr, rng, seconds=4.0, grain_ms=25.0, density=80.0, hz=1800.0, spread=0.6, q=4.0, colour="white"):
    """Texture bed from short noise grains with Gaussian envelopes at random times and pitches: grains of 5-60 ms stay anonymous, longer ones turn into gestures (Boulanger ed., Csound Book ch. 11)."""
    if not 5.0 <= grain_ms <= 60.0:
        raise ValueError("grain_ms must be 5 to 60; longer grains stop reading as texture")
    n = int(seconds * sr)
    g = max(8, int(grain_ms * sr / 1000))
    src = _coloured(n + g, rng, colour)
    out = [0.0] * (n + g)
    sigma = g / 6.0
    env = [math.exp(-0.5 * ((i - g / 2) / sigma) ** 2) for i in range(g)]
    t = rng.expovariate(density)
    while t < seconds:
        start = int(t * sr)
        f = hz * 2 ** rng.uniform(-spread, spread)
        grain = _bp(src[start:start + g], f, q, sr)
        a = rng.uniform(0.4, 1.0)
        for i in range(len(grain)):
            out[start + i] += a * env[i] * grain[i]
        t += rng.expovariate(density)
    return _finish(out[:n], sr, fade_ms=150, attack_ms=150)


def ir(sr, rng, seconds=1.2, decay=2.2, bright=9000.0, dark=600.0):
    """Reverb impulse response for `edit --op convolve --ir`: seeded noise under a power-law decay, through a one-pole low-pass whose cutoff falls from bright to dark over the tail."""
    n = max(2, int(seconds * sr))
    y, out = 0.0, []
    for i in range(n):
        f = i / n
        hz = bright * (dark / bright) ** f  # exponential fall: the air eats highs first
        a = 1 - math.exp(-2 * math.pi * min(hz, sr * 0.45) / sr)
        y += a * (rng.uniform(-1, 1) - y)
        out.append(y * (1 - f) ** decay)
    return _finish(out, sr, peak=0.7, fade_ms=4.0, attack_ms=0.2)


# harvestwright: open-water https://github.com/Leonxlnx/open-water tier - 2026-12-04
def _vnoise(x, salt):
    """Smooth value noise in 0..1, one random value per integer, smoothstep between."""
    i = math.floor(x)
    f = x - i
    u = f * f * (3 - 2 * f)
    h = lambda k: random.Random("%s:%d" % (salt, k)).random()
    return h(i) * (1 - u) + h(i + 1) * u


def sea(sr, rng, seconds=30.0, hs=2.0, tp=7.3, wind=10.0, foam=0.1):
    """Sea from a sea state: a brown wash gated by a swell at the peak period tp (s), whitecap hiss by foam (0..1), wind U10 (m/s)."""
    if not seconds > 0 or not tp > 0 or hs < 0 or wind < 0 or not 0 <= foam <= 1:
        raise ValueError("sea needs seconds > 0, tp > 0, hs >= 0, wind >= 0 and foam in 0..1")
    n = max(1, int(seconds * sr))
    wn = max(0.0, min(1.0, (wind - 2.0) / 23.0))
    salt = rng.random()
    step = max(1, sr // 200)  # control curves at 200 Hz, held between
    swell, hissgate = [], []
    for k in range(n // step + 2):
        t = k * step / sr
        warp = 3.0 * _vnoise(t / (tp * 3), salt)
        sw = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(2 * math.pi * t / tp + warp)) ** 2
        sw *= 0.6 + 0.6 * _vnoise(t / (tp * 4) + 11, salt)
        swell.append(sw)
        hissgate.append(0.4 + 0.9 * sw * _vnoise(t * 0.9 + 5, salt))
    brown = _hp(_coloured(n, rng, "brown"), 20, sr)
    cut = 260 + 900 * wn
    wash = _lp(_lp(brown, cut, sr), cut, sr)
    top = max(abs(v) for v in wash) or 1.0
    size = 0.7 + 0.15 * min(hs, 6.0)
    hiss = _hp(_hp(_noise(n, rng), 900, sr), 900, sr)
    hi = 1800 + 2600 * wn
    for _ in range(4):
        hiss = _lp(hiss, hi, sr)
    hl = (0.004 + 0.9 * math.sqrt(foam)) * 0.5
    air = _bp(_coloured(n, rng, "pink"), 320 + 700 * wn, 0.8, sr)
    al = (0.008 + 0.32 * wn ** 1.7) * 0.05
    out = []
    for i in range(n):
        k = i // step
        out.append(wash[i] / top * 0.4 * size * swell[k] + hiss[i] * hl * hissgate[k] + air[i] * al)
    return _finish(out, sr, fade_ms=500, attack_ms=500)


# harvestwright: claude-of-duty https://github.com/Leonxlnx/claude-of-duty tier A 2026-12-04
def gunshot(sr, rng, enclosure=0.3, distance=0.0, pitch=1.0):
    """Gunshot: a band-passed noise crack falling 2.4 to 0.7 kHz, a falling sine body, the action click 8 ms later, and a reflected tail whose length and density follow enclosure (0 open street, 1 small room); distance (0..1) takes the crack away first."""
    if not 0 <= enclosure <= 1 or not 0 <= distance <= 1 or not pitch > 0:
        raise ValueError("gunshot needs enclosure and distance in 0..1 and pitch > 0")
    tail_s = 0.45 + 1.55 * enclosure
    n = int((0.25 + tail_s) * sr)
    cn = int(0.09 * sr)  # crack: noise through a band-pass swept down, 0.6 ms rise, about 75 ms fall
    raw, crack = _noise(cn, rng), []
    for i in range(0, cn, 64):
        f = min(1.0, i / (0.06 * sr))
        hz = 2400 * pitch * (700 / 2400) ** f
        seg = _bp(raw[i:i + 64], hz, 0.9, sr)
        crack.extend(seg)
    crack = [v * min(1.0, i / (0.0006 * sr)) * math.exp(-i / (0.018 * sr)) for i, v in enumerate(crack)]
    bn, ph, body = int(0.2 * sr), 0.0, []
    for i in range(bn):  # body: the pressure wave as a sine falling 320 to 58 Hz
        t = i / sr
        ph += 2 * math.pi * max(58.0, 320 * pitch * (58 / (320 * pitch)) ** min(1.0, t / 0.11)) / sr
        body.append(math.sin(ph) * min(1.0, i / (0.001 * sr)) * math.exp(-t / 0.035))
    mech = _hp(_hp([v * math.exp(-i / (0.012 * sr)) for i, v in enumerate(_noise(int(0.07 * sr), rng))], 2600, sr), 2600, sr)
    tn = int(tail_s * sr)  # tail: denser and darker with enclosure; open air gets a late far-wall slap instead
    bright = 4200 - 2600 * enclosure
    tail, y = [], 0.0
    a = 1 - math.exp(-2 * math.pi * bright / sr)
    for i in range(tn):
        f = i / tn
        y += a * (rng.uniform(-1, 1) - y)
        tail.append(y * (1 - f) ** (2.6 - 1.2 * enclosure))
    top = max(abs(v) for v in tail) or 1.0
    tail = [v / top for v in tail]
    near = 1 - distance
    parts = [(0.9 * near ** 2, 0, crack), (0.7 * (0.4 + 0.6 * near), 0, _lp(body, 900 - 600 * distance, sr)),
             (0.18 * near, int(0.008 * sr), mech),
             (0.12 + 0.35 * enclosure + 0.2 * distance, int((0.004 + 0.012 * (1 - enclosure)) * sr), tail)]
    if enclosure < 0.5:
        parts.append((0.25 * (1 - 2 * enclosure), int(0.09 * sr), _lp(crack, 1200, sr)))
    return _finish(_mix(n, *parts), sr, fade_ms=40, attack_ms=0.05)


def impact(sr, rng, size=1.0, crack=0.5):
    """Body impact or melee hit: a sine thump gliding down toward 42 Hz, a triangle knock 380 to 120 Hz, a high-passed noise crack, and a low boom above size 0.8; bigger is deeper, longer and louder."""
    if not 0.3 <= size <= 2.5 or not 0 <= crack <= 1:
        raise ValueError("impact needs size in 0.3..2.5 and crack in 0..1")
    tail = 0.03 * size  # thump decay constant, s
    n = int((0.12 + 12 * tail) * sr)
    f0 = 150 / (0.6 + 0.4 * size)  # bigger starts lower
    ph, thump = 0.0, []
    for i in range(n):
        t = i / sr
        ph += 2 * math.pi * (42 + (f0 - 42) * math.exp(-t / 0.04)) / sr
        thump.append(math.sin(ph) * math.exp(-t / tail))
    kn, ph, knock = int(0.09 * sr), 0.0, []
    for i in range(kn):
        t = i / sr
        ph += (380 * (120 / 380) ** min(1.0, t / 0.06)) / sr
        knock.append((4 * abs(ph % 1 - 0.5) - 1) * math.exp(-t / 0.018))
    cn = int(0.05 * sr)
    burst = _hp(_hp([v * math.exp(-i / (0.009 * sr)) for i, v in enumerate(_noise(cn, rng))], 1700, sr), 1700, sr)
    parts = [(1.0, 0, thump), (0.45 / size ** 0.5, 0, knock), (0.5 * crack / size ** 0.5, 0, burst)]
    if size > 0.8:
        bn, ph, boom = int(12 * tail * sr), 0.0, []
        for i in range(bn):
            t = i / sr
            ph += 2 * math.pi * (30 + 32 * math.exp(-t / 0.08)) / sr
            boom.append(math.sin(ph) * min(1.0, i / (0.004 * sr)) * math.exp(-t / (1.6 * tail)))
        parts.append((0.6 * (size - 0.8), int(0.003 * sr), boom))
    return _finish(_mix(n, *parts), sr, peak=0.4 + 0.2 * size / 2.5, fade_ms=20, attack_ms=0.3)


RECIPES = {"shaker": shaker, "modal": modal, "footstep": footstep, "click": click, "switch": switch, "beep": beep, "wind": wind,
           "fire": fire, "explosion": explosion, "whoosh": whoosh, "creak": creak, "retro": retro,
           "bubbles": bubbles, "rain": rain, "motor": motor, "cricket": cricket, "pluck": pluck, "ir": ir, "granular": granular,
           "sea": sea, "gunshot": gunshot, "impact": impact}


# harvestwright: earshot https://github.com/Leonxlnx/earshot tier A 2026-12-03
# Plain words to a recipe: a small table written fresh from our own recipes (idea only, no vocabulary copied).
# Each rule: recipe, trigger words, fixed params, and {param: {word: value}} picked from the words.
ASK_RULES = [
    ("rain", {"rain", "raining", "rainy", "drizzle", "downpour", "raindrops", "shower"}, {},
     {"surface": {"roof": "hard", "tin": "hard", "window": "hard", "pavement": "hard", "car": "hard", "street": "hard",
                  "puddle": "water", "pond": "water", "lake": "water", "river": "water", "sea": "water"}}),
    ("footstep", {"step", "steps", "footstep", "footsteps", "footfall", "walk", "walking", "run", "running", "sneak", "sneaking"}, {},
     {"surface": {w: w for w in SURFACES}, "state": {"run": "run", "running": "run", "sneak": "sneak", "sneaking": "sneak"}}),
    ("retro", {"coin", "pickup", "laser", "jump", "powerup", "blip", "8bit", "chiptune", "arcade"}, {"kind": "coin"},
     {"kind": {"coin": "coin", "laser": "laser", "jump": "jump", "powerup": "powerup", "blip": "blip"}}),
    ("creak", {"creak", "creaky", "creaking", "hinge", "squeak"}, {}, {}),
    ("whoosh", {"whoosh", "swoosh", "swish", "swing", "swipe", "passby"}, {}, {}),
    ("wind", {"wind", "windy", "gust", "gusts", "howling", "breeze", "gale"}, {}, {"gentle": {"breeze": True}}),
    ("sea", {"sea", "ocean", "surf", "waves", "wave", "shore", "beach", "seaside"}, {}, {}),
    ("fire", {"fire", "campfire", "bonfire", "fireplace", "crackle", "crackling"}, {}, {}),
    ("gunshot", {"gunshot", "gunshots", "gunfire", "gun", "rifle", "pistol", "shot", "shots", "shoot", "shooting", "carbine"}, {},
     {"enclosure": {"room": 0.9, "indoors": 0.9, "inside": 0.9, "corridor": 0.8, "hallway": 0.8, "alley": 0.6,
                    "street": 0.25, "outdoors": 0.0, "outside": 0.0, "field": 0.0, "open": 0.0},
      "distance": {"distant": 0.7, "far": 0.7, "faraway": 0.8}}),
    ("explosion", {"explosion", "explode", "blast", "boom", "detonation"}, {}, {}),
    ("bubbles", {"bubble", "bubbles", "bubbling", "boiling", "gurgle"}, {}, {}),
    ("motor", {"motor", "engine", "drill", "fan", "servo"}, {}, {}),
    ("cricket", {"cricket", "crickets", "chirping"}, {}, {}),
    ("switch", {"switch", "toggle", "lightswitch"}, {}, {}),
    ("beep", {"beep", "beeping", "alarm", "ping", "notification"}, {}, {}),
    ("click", {"click", "clicking", "tick"}, {}, {}),
    ("impact", {"punch", "punches", "kick", "kicks", "smack", "melee", "impact", "impacts", "thud", "slug"}, {},
     {"size": {"heavy": 2.0, "big": 1.8, "huge": 2.4, "hard": 1.6, "light": 0.5, "small": 0.5, "soft": 0.6, "quick": 0.6}}),
    ("modal", {"hit", "knock", "clink", "clang", "strike", "tap", "bell", "chime", "ding", "bonk"}, {},
     {"material": {w: w for w in MATERIALS}}),
]
# Verbs no recipe can do: say so instead of handing back a struck tone for a shatter.
ASK_CANNOT = {"break", "breaking", "broke", "broken", "shatter", "shattering", "shatters", "smash", "smashing", "splinter", "tear", "rip"}


def ask(words):
    """Map plain words to (recipe, params). Returns a dict with ok false when nothing fits or a verb is out of reach."""
    toks = re.findall(r"[a-z0-9]+", words.lower())
    toks = [t[:-1] if t.endswith("s") and t[:-1] in MATERIALS else t for t in toks]
    tset = set(toks)
    best = None
    for recipe, trig, fixed, picks in ASK_RULES:
        hit = sorted(tset & trig)
        chosen = dict(fixed)
        used = list(hit)
        for param, table in picks.items():
            for t in toks:
                if t in table:
                    chosen[param] = table[t]
                    used.append(t)
                    break
        if recipe == "modal" and not hit and "material" in chosen:
            hit = []  # a bare material word is not a strike
        score = len(hit) * 2 + (len(used) - len(hit))
        if hit and (best is None or score > best[0]):
            best = (score, recipe, chosen, sorted(set(used)))
    blocked = sorted(tset & ASK_CANNOT)
    if blocked:
        nearest = None
        if best:
            nearest = {"recipe": best[1], "params": best[2]}
        else:
            mat = next((t for t in toks if t in MATERIALS), None)
            if mat:
                nearest = {"recipe": "modal", "params": {"material": mat}}
        return {"ok": False, "error": "no recipe does %r; use gen or a library" % blocked[0], "cannot": blocked, "nearest": nearest}
    if not best:
        return {"ok": False, "error": "no recipe fits these words; use gen or a library", "nearest": None}
    return {"ok": True, "recipe": best[1], "params": best[2], "matched": best[3]}


def describe():
    """Every recipe with its parameters and first doc line, so nobody has to read this file."""
    out = {}
    for name, fn in RECIPES.items():
        sig = inspect.signature(fn)
        doc = (fn.__doc__ or "").strip().splitlines()
        out[name] = {"params": {k: v.default for k, v in sig.parameters.items() if k not in ("sr", "rng")}, "does": doc[0] if doc else ""}
    out["modal"]["materials"] = sorted(MATERIALS)
    return out


def render(name, sr=44100, seed=1, **params):
    if name not in RECIPES:
        raise ValueError("unknown recipe %s; have %s" % (name, ", ".join(sorted(RECIPES))))
    rng = random.Random("%s:%s" % (name, seed))
    return RECIPES[name](sr, rng, **params)
