# harvestwright: claude-of-duty https://github.com/Leonxlnx/claude-of-duty tier A 2026-12-04
"""synth gunshot: the reflected tail grows with enclosure, distance takes the crack first, and --ask routes gun words to it."""
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "sfxwright" / "scripts"))
import sfx_synth as S  # noqa: E402

SR = 32000


def t40(x, hop=0.005):
    """Seconds from the loudest 5 ms window until the window RMS is 40 dB under it."""
    h = int(SR * hop)
    e = [math.sqrt(sum(v * v for v in x[i:i + h]) / h) + 1e-12 for i in range(0, len(x) - h + 1, h)]
    p = max(e)
    k = e.index(p)
    end = next((i for i in range(k, len(e)) if 20 * math.log10(e[i] / p) < -40), len(e))
    return (end - k) * hop


def peak_ms(x):
    top = max(abs(v) for v in x)
    return 1000 * next(i for i, v in enumerate(x) if abs(v) > 0.9 * top) / SR


class Gunshot(unittest.TestCase):
    def test_tail_grows_with_enclosure(self):
        for seed in (1, 2, 3):  # tuning seeds; seed 7 is held out
            ts = [t40(S.gunshot(SR, random.Random(seed), enclosure=e)) for e in (0.0, 0.5, 1.0)]
            self.assertLess(ts[0], 0.4)
            self.assertGreater(ts[2], 1.5)
            self.assertLess(ts[0], ts[1])
            self.assertLess(ts[1], ts[2])

    def test_near_shot_peaks_fast_distant_does_not(self):
        x = S.gunshot(SR, random.Random(1))
        self.assertLess(peak_ms(x), 5.0)
        self.assertGreater(peak_ms(S.gunshot(SR, random.Random(1), distance=0.7)), 10.0)

    def test_bad_params_refused(self):
        for kw in ({"enclosure": 1.5}, {"distance": -0.1}, {"pitch": 0}):
            with self.assertRaises(ValueError):
                S.gunshot(SR, random.Random(1), **kw)

    def test_ask_routes_gun_words(self):
        p = S.ask("rifle shot in an alley")
        self.assertEqual((p["recipe"], p["params"]), ("gunshot", {"enclosure": 0.6}))
        p = S.ask("distant gunfire outdoors")
        self.assertEqual(p["params"], {"enclosure": 0.0, "distance": 0.7})
        self.assertEqual(S.ask("gun blast")["recipe"], "gunshot")
        self.assertEqual(S.ask("a big explosion")["recipe"], "explosion")


if __name__ == "__main__":
    unittest.main()
