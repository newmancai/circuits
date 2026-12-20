from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from app.matrix import prepare, solve
from app.spice import expand, parse, stop_time

ROOT = Path(__file__).resolve().parents[1]


class Inputs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.d = Path(temp.name)

    def cli_failure(self, *args, dest="out"):
        out = self.d / dest
        result = subprocess.run(
            [sys.executable, str(ROOT / "spicex"), *args, "-o", str(out)],
            cwd=self.d, capture_output=True, text=True, timeout=15,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(any(self.d.glob(".spicex-*")))
        return result.stderr

    def test_matrix_detection_is_independent_of_filename(self):
        a = self.d / "renamed.net"
        a.write_bytes((ROOT / "examples/system.mtx").read_bytes())
        self.assertIn("--rhs", self.cli_failure(a))
        self.assertFalse((self.d / "out").exists())

    def test_reject_mixed_kinds_and_spice_rhs(self):
        a = ROOT / "examples/system.mtx"
        c = ROOT / "examples/rc.cir"
        self.assertIn("separate", self.cli_failure(a, c))
        self.assertIn("--rhs", self.cli_failure(c, "--rhs", a))

    def test_preexisting_output_survives(self):
        p = self.d / "out"
        p.write_bytes(b"preserve me")
        self.assertIn("exists", self.cli_failure(ROOT / "examples/rc.cir"))
        self.assertEqual(p.read_bytes(), b"preserve me")

    def test_rhs_conversion_preserves_double_values(self):
        plain = self.d / "b"
        plain.write_text("1.2345678901234567\n\n-1e-91\n")
        out = prepare(plain, self.d / "b.mtx")
        lines = out.read_text().splitlines()
        self.assertEqual(lines[1], "2 1")
        self.assertEqual(list(map(float, lines[2:])), [1.2345678901234567, -1e-91])
        self.assertEqual(prepare(out, self.d / "unused"), out)

    def test_bad_rhs_rejected_before_publication(self):
        src = self.d / "b"
        for bad in ("", "nan", "Inf", "-1e999", "1 2", "oops"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                src.write_text(bad)
                prepare(src, self.d / "out")
        self.assertFalse((self.d / "out").exists())

    def test_include_resolution_and_save(self):
        lib = self.d / "model space.inc"
        lib.write_text("* local\n")
        f = self.d / "test.net"
        f.write_text('title\n.include "model space.inc"\n.TRAN 1p 2ns\n.print tran V(a) V(B)\n.end\n')
        case, = parse(f)
        self.assertIn(str(lib.resolve()), case.text)
        self.assertIn(".save V(a) V(B)", case.text)
        self.assertEqual(case.signals, ["v(a)", "v(b)"])
        self.assertFalse(case.eligible)
        self.assertAlmostEqual(case.stop, 2e-9, delta=1e-24)

    def test_time_suffixes(self):
        for value, wanted in (("1MEG", 1e6), ("10ms", .01), ("1e-3u", 1e-9), ("20P", 2e-11)):
            with self.subTest(value=value):
                self.assertAlmostEqual(stop_time(".TRAN 1p " + value), wanted, delta=1e-20)

    def test_reject_interactive_or_multiple_analysis(self):
        f = self.d / "test.net"
        for s in (".control\n.endc", ".exec echo", ".shell echo", ".op", ".ac dec 1 1 10"):
            f.write_text(f"title\n{s}\n.tran 1p 1n\n.end\n")
            with self.subTest(s=s), self.assertRaises(ValueError):
                list(parse(f))

    def test_sweep_preserves_order_and_replaces_parameters(self):
        cases = list(parse(ROOT / "examples/sweep.sp"))
        self.assertEqual(len(cases), 3)
        for item, r in zip(cases, (500, 1000, 2000)):
            self.assertTrue(item.sweep)
            self.assertNotIn(".data", item.text)
            self.assertIn(f".param resistance={r}\n", item.text)
            self.assertIn(".tran 10p 8n uic\n", item.text)
            self.assertIn(".options klu", item.text)

    def test_sweep_continuations_and_implicit_parameter(self):
        text = "title\n.param A=9\n.tran 1p 1n sweep data=X\n.data x a\n+ b\n2\n+ 3\n.enddata\n.end\n"
        (s, _), = expand(text)
        self.assertIn(".param A=2\n", s)
        self.assertIn(".param b=3\n", s)

    def test_reject_invalid_sweep_instead_of_truncation(self):
        text = (ROOT / "examples/sweep.sp").read_text()
        for bad in ("1 2", "1e309", "nan", "1.1.1", "junk"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                expand(text.replace("\n500\n", f"\n{bad}\n"))
        for bad in (text.replace("data=loads", "data=missing"), text.replace(".enddata", ""),
                    text.replace("\nresistance\n", "\nresistance Resistance\n"),
                    text.replace(".param", ".param resistance=0\n.param")):
            with self.assertRaises(ValueError):
                expand(bad)


class SolverChecks(unittest.TestCase):
    """Drive the dispatcher deterministically; the native suite exercises real solves."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        b = self.d / "work/bin"
        b.mkdir(parents=True)
        for name in ("klu", "x2", "verify"):
            (b / name).touch()

    def dispatch(self, sequence):
        calls = []
        def run(cmd, **kwargs):
            name, rc, log = sequence[len(calls)]
            self.assertEqual(cmd[0].name, name)
            calls.append(name)
            return subprocess.CompletedProcess(cmd, rc, stdout=log)
        with patch.dict("os.environ", {"CUDA_VISIBLE_DEVICES": "0"}), \
                patch("os.sched_getaffinity", return_value={0, 1}, create=True), \
                patch("app.matrix.subprocess.run", run):
            result = solve(self.d, ROOT / "examples/system.mtx", ROOT / "examples/rhs.mtx", self.d, lambda s: None)
        self.assertEqual(len(calls), len(sequence))
        return result

    def test_x2_rejected_by_independent_verifier_retries_cpu(self):
        result = self.dispatch([
            ("klu", 42, ""), ("x2", 0, ""), ("verify", 3, "eta too large"), ("klu", 0, ""),
            ("verify", 0, "col=1 eta=1e-13\ncol=2 eta=0\nVERIFIED n=2 cols=2\n"),
        ])
        self.assertIn("2 RHS", result)

    def test_failed_cpu_validation_never_succeeds(self):
        for rc, log in ((3, "failure"), (0, ""), (0, "col=1 eta=1e-3"), (0, "col=1 eta=nan"),
                        (0, "col=1 eta=0\nVERIFIED n=2 cols=2\n"),
                        (0, "col=1 eta=0\ncol=2 eta=nan\nVERIFIED n=2 cols=2\n"),
                        (0, "col=1 eta=0\ncol=1 eta=0\nVERIFIED n=2 cols=2\n")):
            with self.subTest(log=log), self.assertRaises(RuntimeError):
                self.dispatch([("klu", 0, ""), ("verify", rc, log)])
