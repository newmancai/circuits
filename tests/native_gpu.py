"""H200 acceptance. Missing hardware or CPU fallback must fail this suite."""
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "v11"))
from audit import signals, compare


class H200(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if len(os.sched_getaffinity(0)) < 3:
            raise RuntimeError("at least three available CPU cores required")
        for item in ("bin/x2", "bin/verify", "client-compact", "service-compact", "orig"):
            if not os.access(ROOT / "work" / item, os.X_OK):
                raise RuntimeError(f"missing work/{item}, run the complete GPU build")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def command(self, *args):
        p = subprocess.run(args, cwd=self.d, capture_output=True, text=True, timeout=180)
        self.assertEqual(p.returncode, 0, (p.stdout+p.stderr)[-1200:])
        return p.stdout+p.stderr

    def test_direct_x2_known_solution(self):
        # Strictly diagonally dominant band matrix. b = A @ ones.
        n = 2048
        a, b, x = (self.d / p for p in ("a.mtx", "b.mtx", "x.mtx"))
        with a.open("w") as f:
            f.write(f"%%MatrixMarket matrix coordinate real general\n{n} {n} {3*n-2}\n")
            for i in range(1, n+1):
                if i>1:
                    f.write(f"{i} {i-1} -1\n")
                f.write(f"{i} {i} 4\n")
                if i<n:
                    f.write(f"{i} {i+1} -1\n")
        b.write_text(f"%%MatrixMarket matrix array real general\n{n} 1\n3\n" + "2\n"*(n-2) + "3\n")
        self.command(ROOT/"work/bin/x2", a, b, x)
        self.assertIn("VERIFIED", self.command(ROOT/"work/bin/verify", a, b, x))
        y = list(map(float, x.read_text().splitlines()[2:]))
        self.assertEqual(len(y), n)
        self.assertLess(max(abs(v-1) for v in y), 1.e-11)

    def test_mixed_bsim4_vs_original(self):
        base = ROOT / "work/ngspice-47/examples/klu/Circuits/85"
        nets = [base / name / (name + ".net") for name in ("c432", "c880")]
        for tag, options in (("stock", []), ("gpu", ["--fast"])):
            log = self.command(sys.executable, ROOT/"spicex", *nets, *options,
                               "--explain", "-o", self.d/tag)
            if tag == "gpu":
                self.assertIn("gpu_cases=2 cpu_retries=0", log)
                m = re.search(r"^launches,requests,rows,mixed_requests,.*\n(\d+),(\d+),(\d+),(\d+),", log, re.M)
                self.assertIsNotNone(m)
                launches, requests, rows, mixed = map(int, m.groups())
                self.assertGreater(rows, 0)
                self.assertGreaterEqual(requests, launches)
                self.assertLessEqual(mixed, requests)
        for file in ("test_001.raw", "test_002.raw"):
            ref, gpu = [signals(self.d / tag / file) for tag in ("stock", "gpu")]
            self.assertAlmostEqual(ref[1][-1][0], 1.e-9, delta=1.e-20)
            self.assertLess(compare(ref, gpu)["max_V"], 1.e-3)
