import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from app.spice import Case, validate

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "v11"))
from audit import compare, signals


class Waveforms(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.d = Path(temp.name)
        self.case = Case("", ["v(b)", "v(a)"], 1.0, False, 0, True)

    def raw(self, rows, filename="test.raw", variables=("time", "v(a)", "v(b)")):
        path = self.d / filename
        names = "".join(f"\t{i}\t{v}\tvoltage\n" for i, v in enumerate(variables))
        head = f"Flags: real\nNo. Variables: {len(variables)}\nNo. Points: {len(rows)}\nVariables:\n{names}Binary:\n"
        path.write_bytes(head.encode() + b"".join(struct.pack("<3d", *r) for r in rows))
        return path

    def test_export_requested_order(self):
        p = self.raw([(0, 1, 2), (1, 3, 4)])
        tsv = self.d / "wave.tsv"
        self.assertEqual(validate(p, self.case, tsv), 2)
        lines = tsv.read_text().splitlines()
        self.assertEqual(lines[2].split(), ["Index", "time", "v(b)", "v(a)"])
        self.assertEqual(list(map(float, lines[-1].split())), [1, 1, 4, 3])

    def test_incomplete_invalid_and_nonmonotonic(self):
        for bad in ((.9, 1, 1), (0, 1, 1), (-1, 1, 1), (1, math.inf, 0), (1, math.nan, 0)):
            with self.subTest(last=bad), self.assertRaises(ValueError):
                validate(self.raw([(0, 1, 1), bad]), self.case)
        with self.assertRaises(ValueError):
            validate(self.raw([(0, 1, 1), (1, 1, 1)], variables=("time", "v(b)", "v(c)")), self.case)

    def test_truncated_or_concatenated_payload(self):
        p = self.raw([(0, 1, 2), (1, 3, 4)])
        b = p.read_bytes()
        for data in (b"", b[:-1], b+b, b.replace(b"Binary:", b"Values:")):
            p.write_bytes(data)
            with self.assertRaises(ValueError):
                validate(p, self.case)

    def test_malformed_variable_table(self):
        p = self.raw([(0, 1, 2), (1, 3, 4)])
        original = p.read_bytes()
        for row in (b"2", b"1 v(b) voltage", b"3 v(b) voltage"):
            p.write_bytes(original.replace(b"\t2\tv(b)\tvoltage", row))
            with self.assertRaisesRegex(ValueError, "variable table"):
                validate(p, self.case)

    def test_two_grids_capture_an_excursion_between_reference_samples(self):
        ref = signals(self.raw([(0, 0, 0), (1, 1, 0)]))
        linear = signals(self.raw([(0, 0, 0), (.5, .5, 0), (1, 1, 0)]))
        spike = signals(self.raw([(0, 0, 0), (.5, .5, .003), (1, 1, 0)]))
        self.assertEqual(compare(ref, ref)["exact"], 1)
        self.assertEqual(compare(ref, linear)["max_V"], 0)
        self.assertEqual(compare(ref, linear)["grid"], 0)
        for pair in ((ref, spike), (spike, ref)):
            err = compare(*pair)
            self.assertEqual(err["worst"], "v(b)")
            self.assertEqual(err["worst_time_s"], .5)
            self.assertEqual(err["max_V"], .003)
            self.assertEqual(err["over_1mV"], 1)

    def test_signal_or_interval_mismatch_fails(self):
        ref = signals(self.raw([(0, 0, 0), (1, 1, 0)]))
        with self.assertRaises(ValueError):
            compare(ref, signals(self.raw([(0, 0, 0), (.9, 1, 0)])))
        with self.assertRaises(ValueError):
            compare(ref, signals(self.raw([(0, 0, 0), (1, 1, 0)], variables=("time", "v(b)", "v(a)"))))
