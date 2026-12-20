"""Real end-to-end CPU checks. Run explicitly after a Linux CPU build."""
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class NativeCPU(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for binary in ("orig", "bin/klu", "bin/verify"):
            if not os.access(ROOT / "work" / binary, os.X_OK):
                raise RuntimeError("missing native programs, run python3 spicex install --cpu-only")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="spicex test ")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def run_cli(self, *args, target="result", fail=False):
        out = self.d / target
        run = subprocess.run(
            [sys.executable, ROOT / "spicex", *args, "--explain", "-o", out],
            env=dict(os.environ, CUDA_VISIBLE_DEVICES="-1", PYTHONDONTWRITEBYTECODE="1"),
            capture_output=True, cwd=self.d, text=True, timeout=60,
        )
        self.assertNotIn("Traceback", run.stderr)
        self.assertFalse(any(self.d.glob(".spicex-*")))
        if fail:
            self.assertNotEqual(run.returncode, 0)
            self.assertFalse(out.exists())
        else:
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue(out.exists())
        return out, run.stderr

    def test_real_klu_multi_rhs(self):
        a = self.d / "anonymous"
        a.write_bytes((EXAMPLES / "system.mtx").read_bytes())
        x, status = self.run_cli(a, "--rhs", EXAMPLES / "rhs.mtx")
        self.assertIn("backend=KLU columns=2", status)
        lines = x.read_text().splitlines()
        self.assertEqual(lines[1], "2 2")
        self.assertEqual(len(lines), 6)
        for actual, expected in zip(map(float, lines[2:]), [1, 2, -1, 0]):
            self.assertAlmostEqual(actual, expected, places=13)

    def test_duplicate_symmetric_coordinates_and_plain_rhs(self):
        a = self.d / "triangle.mtx"
        a.write_text("%%MatrixMarket matrix coordinate real symmetric\n"
                     "2 2 4\n1 1 4\n2 1 .4\n2 1 .6\n2 2 3\n")
        b = self.d / "vector"
        b.write_text("6\n7\n")
        x, _ = self.run_cli(a, "--mode", "solve", "--rhs", b)
        for actual, expected in zip(map(float, x.read_text().splitlines()[2:]), [1, 2]):
            self.assertAlmostEqual(actual, expected, places=13)

    def test_bad_shape_singular_or_nonfinite_no_output(self):
        for rows in ("2 2 2\n1 1 1\n2 1 1\n", "2 2 2\n1 1 inf\n2 2 1\n",
                     "3 3 3\n1 1 1\n2 2 1\n3 3 1\n", "2 2 1\n3 1 1\n"):
            with self.subTest(input=rows):
                a = self.d / "a"
                a.write_text("%%MatrixMarket matrix coordinate real general\n" + rows)
                self.run_cli(a, "--rhs", EXAMPLES / "rhs.mtx", fail=True)

    def test_independent_verifier_rejects_wrong_second_column(self):
        wrong = self.d / "wrong.mtx"
        wrong.write_text("%%MatrixMarket matrix array real general\n2 2\n1\n2\n0\n0\n")
        r = subprocess.run([ROOT / "work/bin/verify", EXAMPLES / "system.mtx",
                            EXAMPLES / "rhs.mtx", wrong], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("col=2", r.stdout)

    def check_curve(self, raw, resistance):
        # Independent RAW reader and analytic reference, no solver helper calls.
        head, payload = raw.read_bytes().split(b"Binary:\n", 1)
        self.assertIn(b"v(out)", head.lower())
        samples = list(struct.iter_unpack("<dd", payload))
        self.assertGreater(len(samples), 100)
        self.assertAlmostEqual(samples[-1][0], 8e-9, delta=1e-20)
        self.assertTrue(all(t < u for (t,_), (u,_) in zip(samples, samples[1:])))
        errors = [abs(y + math.expm1(-t / (resistance * 1e-12))) for t, y in samples]
        self.assertTrue(all(math.isfinite(e) for e in errors))
        self.assertLess(max(errors), 1e-3)

    def test_transient_and_sweep_together_in_input_order(self):
        result, status = self.run_cli(EXAMPLES / "rc.cir", EXAMPLES / "sweep.sp", "--fast")
        backend = "ngspice-system" if (ROOT / "work/orig").is_symlink() else "ngspice47"
        self.assertIn(f"backend={backend} ", status)
        self.assertIn("gpu_cases=0", status)
        self.assertEqual(len(list(result.glob("*.raw"))), 4)
        self.assertEqual(len(list(result.glob("*.out"))), 3)
        for i, resistance in enumerate((1000, 500, 1000, 2000), 1):
            self.check_curve(result / f"test_{i:03d}.raw", resistance)
            if i > 1:
                tab = (result / f"test_{i:03d}_tran.out").read_text().splitlines()
                self.assertEqual(tab[2].split(), ["Index", "time", "v(out)"])
                self.assertAlmostEqual(float(tab[-1].split()[1]), 8.e-9, delta=1.e-20)

    def test_failing_deck_never_publishes_partial_batch(self):
        bad = self.d / "broken.net"
        bad.write_text("broken circuit\nX1 out 0 no_such_model\n.tran 1n 10n\n.end\n")
        self.run_cli(EXAMPLES / "rc.cir", bad, fail=True)
