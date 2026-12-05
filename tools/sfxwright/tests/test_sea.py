# harvestwright: open-water https://github.com/Leonxlnx/open-water tier - 2026-12-04
"""synth sea: the swell period, the low-heavy spectrum and the foam hiss, measured on our own render."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "sfxwright" / "scripts"))
import sfx_audio as A  # noqa: E402
import sfx_synth as S  # noqa: E402

SR = 24000


def envelope_period(x, sr, lo_s=2.0, hi_s=25.0):
    """Lag in s of the highest autocorrelation peak of the 0.1 s RMS level (hop 0.05 s)."""
    win, hop = sr // 10, sr // 20
    env = [math.sqrt(sum(v * v for v in x[i:i + win]) / win) for i in range(0, len(x) - win, hop)]
    m = sum(env) / len(env)
    env = [v - m for v in env]
    best, lag = None, None
    for k in range(int(lo_s * 20), min(int(hi_s * 20), len(env) // 2)):
        c = sum(env[i] * env[i + k] for i in range(len(env) - k)) / (len(env) - k)
        if best is None or c > best:
            best, lag = c, k
    return lag / 20.0


def bands(x, sr, size=4096, frames=60):
    """Energy share in dB of 20-200, 200-1k, 1-4k and 4-11k Hz, averaged over frames."""
    edges = ((20, 200), (200, 1000), (1000, 4000), (4000, 11000))
    acc = [0.0] * 4
    total = 0.0
    hop = (len(x) - size) // frames
    for s in range(0, frames * hop, hop):
        for i, v in enumerate(A.magnitudes(x[s:s + size], size)):
            hz = i * sr / size
            p = v * v
            total += p
            for j, (lo, hi) in enumerate(edges):
                if lo <= hz < hi:
                    acc[j] += p
    return [10 * math.log10(a / total) for a in acc]


def held_out(seconds=60.0):
    x3 = S.render("sea", sr=SR, seed=1, seconds=seconds, hs=4.0, tp=12.0, wind=20.0, foam=0.3)
    x0 = S.render("sea", sr=SR, seed=1, seconds=seconds, hs=4.0, tp=12.0, wind=20.0, foam=0.0)
    b3, b0 = bands(x3, SR), bands(x0, SR)
    return {"period_s": envelope_period(x3, SR), "bands_db": b3, "foam0_bands_db": b0, "foam_delta_1k_4k_db": b3[2] - b0[2]}


class Sea(unittest.TestCase):
    def test_held_out_storm(self):
        r = held_out()
        self.assertLess(abs(r["period_s"] - 12.0), 12.0 * 0.2, r)
        self.assertGreaterEqual(r["bands_db"][0] - r["bands_db"][3], 15.0, r)
        self.assertGreaterEqual(r["foam_delta_1k_4k_db"], 6.0, r)

    def test_ask_routes_ocean(self):
        for words in ("ocean waves", "surf on the beach", "calm sea"):
            self.assertEqual(S.ask(words)["recipe"], "sea", words)


if __name__ == "__main__":
    r = held_out()
    print("held-out Tp 12, U10 20, foam 0.3, hs 4, 60 s at 24 kHz, seed 1")
    print("envelope period s: %.2f (target 12, limit +-2.4)" % r["period_s"])
    print("band dB foam 0.3 [20-200, 200-1k, 1-4k, 4-11k]: %s" % ", ".join("%.1f" % v for v in r["bands_db"]))
    print("band dB foam 0.0 [20-200, 200-1k, 1-4k, 4-11k]: %s" % ", ".join("%.1f" % v for v in r["foam0_bands_db"]))
    print("low minus 4-11k dB: %.1f (need >= 15)" % (r["bands_db"][0] - r["bands_db"][3]))
    print("foam delta 1-4k dB: %.1f (need >= 6)" % r["foam_delta_1k_4k_db"])


class SeaBadInput(unittest.TestCase):
    def test_rejects_bad_sea_state(self):
        import random
        for kw in ({"seconds": 0}, {"tp": -1}, {"foam": 2}):
            with self.assertRaises(ValueError):
                S.sea(8000, random.Random(1), **kw)
