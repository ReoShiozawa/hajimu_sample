"""利用者と同じCLI経路で、理論値の再現と失敗時の挙動を調べる。"""
import csv
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]


class PendulumAppTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def run_cli(self, source=None, target="result"):
        command = [sys.executable, str(ROOT / "run.py")]
        if source is not None:
            command.append(str(source))
        return subprocess.run(command + ["--out", str(self.dir / target)],
                              cwd=self.dir, capture_output=True, text=True)

    def test_default_input_outputs(self):
        p = self.run_cli()
        self.assertEqual(p.returncode, 0, p.stderr)
        result = self.dir / "result"
        metrics = json.loads((result / "metrics.json").read_text())
        self.assertEqual((metrics["n_train"], metrics["n_test"]), (24, 12))
        self.assertAlmostEqual(metrics["gravity_m_s2"], 9.837631369263963, places=7)
        self.assertAlmostEqual(metrics["mae_s"], 0.004061753106625192, places=8)
        self.assertLess(metrics["mae_s"], metrics["baseline_mae_s"])
        self.assertTrue(ElementTree.parse(result / "chart.svg").getroot().tag.endswith("}svg"))
        with (result / "predictions.csv").open(newline="") as f:
            self.assertEqual(len(list(csv.DictReader(f))), 12)
        existing = self.run_cli()
        self.assertEqual(existing.returncode, 2)
        self.assertIn("既にあります", existing.stderr)

    def test_exact_model_and_unseen_labels(self):
        # T² = 4L。学習時に除いた2種類の長さで周期が理論値に戻る。
        def write(seconds_offset):
            path = self.dir / "measure.csv"
            with path.open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["length_cm", "trial", "cycles", "elapsed_s", "split"])
                for cm in (25, 36, 49, 64, 81):
                    test = cm in (36, 64)
                    period = 2 * math.sqrt(cm / 100)
                    writer.writerow([cm, 1, 4, period * 4 + (seconds_offset if test else 0), "test" if test else "train"])
            return path
        p = self.run_cli(write(0))
        self.assertEqual(p.returncode, 0, p.stderr)
        result = json.loads((self.dir / "result/metrics.json").read_text())
        self.assertAlmostEqual(result["slope_s2_per_m"], 4.0, places=10)
        self.assertAlmostEqual(result["gravity_m_s2"], math.pi ** 2, places=10)
        self.assertAlmostEqual(result["mae_s"], 0.0, places=10)
        p = self.run_cli(write(2), target="changed")
        self.assertEqual(p.returncode, 0, p.stderr)
        changed = json.loads((self.dir / "changed/metrics.json").read_text())
        self.assertEqual(result["slope_s2_per_m"], changed["slope_s2_per_m"])
        self.assertEqual(result["intercept_s2"], changed["intercept_s2"])
        self.assertAlmostEqual(changed["mae_s"], .5, places=10)

    def test_length_leakage_rejected(self):
        path = self.dir / "invalid.csv"
        text = (ROOT / "examples/pendulum.csv").read_text()
        path.write_text(text + "30,4,10,12,train\n")
        p = self.run_cli(path)
        self.assertEqual(p.returncode, 2)
        self.assertIn("両方", p.stderr)
        self.assertFalse((self.dir / "result").exists())


if __name__ == "__main__":
    unittest.main()
