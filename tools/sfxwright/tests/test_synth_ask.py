# harvestwright: earshot https://github.com/Leonxlnx/earshot tier A 2026-12-03
"""synth --ask: plain words to a recipe and params, or ok false and exit 2."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "sfxwright" / "scripts"))
import sfx  # noqa: E402


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = sfx.main(list(argv))
    return code, json.loads(buf.getvalue())


class SynthAsk(unittest.TestCase):
    def check(self, words, recipe, **params):
        code, res = run("synth", "--ask", words)
        self.assertEqual(code, 0, res)
        self.assertEqual(res["recipe"], recipe)
        for k, v in params.items():
            self.assertEqual(res["params"].get(k), v)

    def test_tuning_prompts(self):
        self.check("footstep on gravel", "footstep", surface="gravel")
        self.check("coin pickup", "retro", kind="coin")
        self.check("wind howling", "wind")
        self.check("door creak", "creak")
        self.check("metal clang", "modal", material="metal")
        self.check("running on snow", "footstep", surface="snow", state="run")

    def test_cannot_break(self):
        code, res = run("synth", "--ask", "glass breaking")
        self.assertEqual(code, 2)
        self.assertFalse(res["ok"])
        self.assertEqual(res["nearest"]["params"]["material"], "glass")

    def test_nothing_fits(self):
        code, res = run("synth", "--ask", "a choir singing")
        self.assertEqual(code, 2)
        self.assertFalse(res["ok"])

    def test_ask_renders(self):
        with tempfile.TemporaryDirectory() as d:
            code, res = run("synth", "--ask", "a gentle breeze", "--out", str(Path(d) / "b.wav"), "--sr", "8000")
            self.assertEqual(code, 0, res)
            self.assertEqual(res["recipe"], "wind")
            self.assertTrue(Path(res["files"][0]).exists())

    def test_zz_held_out(self):
        # Held-out, run last: not used while writing the table.
        self.check("rain on a tin roof", "rain", surface="hard")


if __name__ == "__main__":
    unittest.main()
