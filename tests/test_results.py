"""Published numbers should fail closed on incomplete or inconsistent evidence."""
import unittest

from tools import results


class Results(unittest.TestCase):
    def test_readme_refresh_only_touches_generated_block(self):
        old = "a\n<!-- results:start -->\nold\n<!-- results:end -->\nb"
        new = results.update_block(old, "new")
        self.assertEqual(new, old.replace("\nold\n", "\n\nnew\n\n"))
        self.assertEqual(new, results.update_block(new, "new"))
        for malformed in ("", old + old, results.END + results.START):
            with self.assertRaises(ValueError):
                results.update_block(malformed, "new")

    def test_no_missing_or_duplicate_repetition(self):
        rows = [dict(node=host, rep=str(i), wall=i+1) for host in results.NODES for i in range(3)]
        self.assertEqual(results.paired(rows, 3, "wall"), 2)
        for malformed in (rows[:-1], rows[:-1] + [rows[0]]):
            with self.assertRaises(ValueError):
                results.paired(malformed, 3, "wall")

    def test_timings_must_be_positive_and_finite(self):
        for wall in ("nan", "inf", "0", "-1"):
            with self.assertRaises(ValueError):
                results.number({"wall": wall}, "wall", positive=True)

    def test_cpu_and_gpu_budget_is_enforced(self):
        batches = results.read("v11/results/batches.csv")
        r = next(b for b in batches if b["label"] == "f2-gpu")
        r["jobs"] = "10"
        with self.assertRaisesRegex(ValueError, "budget"):
            list(results.mixed_rows(batches))

    def test_published_section_can_be_reproduced_without_external_data(self):
        batches = results.read("v11/results/batches.csv")
        cases = results.read("v11/results/cases.csv")
        summary = results.v11_batches(batches, cases)
        self.assertEqual(summary, (results.ROOT / "v11/results/summary.csv").read_text(encoding="utf-8"))
        self.assertIn(results.recheck(), (results.ROOT / "docs/RESULTS.md").read_text(encoding="utf-8"))

    def test_batch_must_account_for_gpu_work(self):
        batches = results.read("v11/results/batches.csv")
        cases = results.read("v11/results/cases.csv")
        b = next(r for r in batches if r["mode"] == "gpu")
        b["rows"] = str(int(b["rows"]) - 1)
        with self.assertRaisesRegex(ValueError, "GPU counters"):
            results.v11_batches(batches, cases)

    def test_spike_cannot_hide_in_batch_mean(self):
        batches = results.read("v11/results/batches.csv")
        cases = results.read("v11/results/cases.csv")
        cases[-1]["max_V"] = ".0011"
        with self.assertRaisesRegex(ValueError, "waveform validation"):
            results.v11_batches(batches, cases)

    def test_failed_solver_cannot_be_used_in_timing(self):
        trials = results.read("task1/tables/op_trials.csv")
        trials[-1]["ok"] = "0"
        with self.assertRaisesRegex(ValueError, "solver validation"):
            results.lu_trials(trials, results.read("task1/tables/op_summary.csv"),
                              results.read("task1/tables/op_replay.csv"))
