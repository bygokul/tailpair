import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HEADER = b"request_id,cohort,status,latency_ms\n"
GOOD = HEADER + b"a,short,ok,100\n"


def run_cli(baseline, candidate, *options):
    return subprocess.run(
        [sys.executable, "-B", str(ROOT / "tailpair.py"), baseline, candidate, *options],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


class TailpairTests(unittest.TestCase):
    def compare(self, candidate, baseline=GOOD):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            left = Path(directory) / "left.csv"
            right = Path(directory) / "right.csv"
            left.write_bytes(baseline)
            right.write_bytes(candidate)
            return run_cli(left, right, "--deadline-ms", "100")

    def test_same_totals_hide_changes_and_rows_can_move(self):
        result = run_cli("demo/baseline.csv", "demo/candidate.csv", "--deadline-ms", "100")
        self.assertEqual(result.returncode, 1, result.stderr)
        data = [line.split() for line in result.stdout.splitlines()[2:5]]
        self.assertEqual(
            data,
            [
                ["6", "1", "2", "2", "1", "ALL"],
                ["3", "0", "1", "1", "1", "'long'"],
                ["3", "1", "1", "1", "0", "'short'"],
            ],
        )
        self.assertIn("new miss  id='q1' cohort='short'  ok 100ms -> ok 101ms", result.stdout)
        self.assertIn("recovery  id='q5'", result.stdout)
        self.assertIn("FAIL  new misses=2  budget=0", result.stdout)

    def test_budget_inclusive(self):
        for budget, expected in (("1", 1), ("2", 0), ("3", 0)):
            with self.subTest(budget=budget):
                result = run_cli(
                    "demo/baseline.csv",
                    "demo/candidate.csv",
                    "--deadline-ms",
                    "100",
                    "--budget",
                    budget,
                )
                self.assertEqual(result.returncode, expected, result.stderr)

    def test_fast_failures_still_miss(self):
        for status in (b"error", b"timeout"):
            failed = HEADER + b"a,short," + status + b",0\n"
            self.assertEqual(self.compare(failed).returncode, 1)
            self.assertEqual(self.compare(GOOD, failed).returncode, 0)

    def test_invalid_inputs_never_issue_verdicts(self):
        invalid_rows = (
            b"a,long,ok,90\n",
            b"b,short,ok,90\n",
            b",short,ok,0\n",
            b"a,,ok,1\n",
            b"a,short,unknown,9\n",
            b"a,short,ok,-1\n",
            b"a,short,ok,1.0\n",
            b"a,short,timeout,\n",
            b"a,short,ok\n",
            b"a,short,ok,1,x\n",
            b'a,short,ok,"1\n',
            b"a,\xff,ok,1\n",
            b"a,\x1b[31m,ok,1\n",
        )
        invalid_files = [b"", HEADER, GOOD + b"a,short,ok,100\n", GOOD.replace(b"request_id", b"key")]
        invalid_files.extend(HEADER + row for row in invalid_rows)
        for bad in invalid_files:
            with self.subTest(bad=bad):
                result = self.compare(bad)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("\x1b", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_missing_id_in_either_run(self):
        more = GOOD + b"b,long,error,3\n"
        for left, right in ((GOOD, more), (more, GOOD)):
            result = self.compare(right, left)
            self.assertEqual(result.returncode, 2)
            self.assertIn("missing request_id 'b'", result.stderr)

    def test_required_deadline_and_nonnegative_flags(self):
        for options in ([], ["--deadline-ms", "-1"], ["--deadline-ms", "1", "--budget", "-1"]):
            result = run_cli("demo/baseline.csv", "demo/repeat.csv", *options)
            self.assertEqual(result.returncode, 2)
