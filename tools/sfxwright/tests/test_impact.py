# harvestwright: merge-conflict https://github.com/Leonxlnx/merge-conflict tier - 2026-12-04
"""synth impact: a bigger hit is longer and deeper at once, and --ask routes body-hit words to it while plain "hit" stays modal."""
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


def low_share(x):
    """Energy fraction through a 200 Hz one-pole low-pass."""
    lp = S._lp(x, 200, SR)
    return sum(v * v for v in lp) / sum(v * v for v in x)


class Impact(unittest.TestCase):
    def test_bigger_is_longer_and_deeper(self):
        for seed in (1, 2, 3):  # tuning seeds; seed 7 is held out
            xs = [S.impact(SR, random.Random(seed), size=s) for s in (0.55, 1.1, 2.0)]
            ts, lows = [t40(x) for x in xs], [low_share(x) for x in xs]
            self.assertLess(ts[0], ts[1])
            self.assertLess(ts[1], ts[2])
            self.assertLess(lows[0], lows[1])
            self.assertLess(lows[1], lows[2])
            self.assertLess(max(map(abs, xs[0])), max(map(abs, xs[2])))

    def test_held_out(self):
        x = S.impact(SR, random.Random(7), size=2.0)
        self.assertAlmostEqual(t40(x), 0.335, delta=0.04)
        self.assertAlmostEqual(low_share(x), 0.898, delta=0.03)

    def test_bad_params_refused(self):
        for kw in ({"size": 0.2}, {"size": 2.6}, {"crack": 1.5}):
            with self.assertRaises(ValueError):
                S.impact(SR, random.Random(1), **kw)

    def test_ask_routes_body_hits(self):
        p = S.ask("heavy punch impact")
        self.assertEqual((p["recipe"], p["params"]), ("impact", {"size": 2.0}))
        for w in ("kick", "smack", "melee hit", "impact"):
            self.assertEqual(S.ask(w)["recipe"], "impact", w)
        self.assertEqual(S.ask("hit")["recipe"], "modal")
        self.assertEqual(S.ask("hit a metal pipe")["recipe"], "modal")


if __name__ == "__main__":
    unittest.main()
