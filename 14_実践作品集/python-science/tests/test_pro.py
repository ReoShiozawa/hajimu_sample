"""研究レポートの追加機能を実際の入口から検証する。"""
import csv
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ProTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def run_cli(self, *args, good=True):
        result = subprocess.run([sys.executable, str(ROOT/"run.py"), *map(str,args)],
                                cwd=self.dir, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if good else 2, result.stderr)
        return result

    def read(self, target="result"):
        return json.loads((self.dir/target/"metrics.json").read_text())

    def test_report_and_resolution(self):
        self.run_cli("--out","result","--length-resolution-mm",1,"--time-resolution-s",.01)
        m=self.read()
        self.assertEqual(m["data_kind"],"synthetic_example")
        self.assertEqual(len(m["models"]),4)
        self.assertEqual(len(m["observations"]),36)
        r=m["instrument_resolution"]["records"][0]
        actual=m["observations"][0]
        self.assertAlmostEqual(r["u_length_m"],.001/math.sqrt(12))
        self.assertAlmostEqual(r["u_period_s"],.01/(math.sqrt(12)*10))
        g=4*math.pi**2*actual["length_m"]/actual["period_s"]**2
        self.assertAlmostEqual(r["u_single_trial_g_m_s2"],
                               g*math.hypot(r["u_length_m"]/actual["length_m"],2*r["u_period_s"]/actual["period_s"]))
        h=(self.dir/"result/report.html").read_text()
        self.assertIn("合成例・実測ではない",h)
        self.assertIn("タイプB",h)
        self.assertNotRegex(h,r'<(?:script|iframe|link)\b')
        self.assertIn("svg",h)
        self.assertTrue((self.dir/"result/resolution.csv").exists())
        self.run_cli("--out","missing","--length-resolution-mm",1,good=False)
        self.assertFalse((self.dir/"missing").exists())

    def test_units_and_repeatability(self):
        source=ROOT/"examples/pendulum.csv"
        with source.open(newline="") as f:
            old=list(csv.DictReader(f))
        with (self.dir/"same-mm.csv").open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["length_mm","trial","cycles","elapsed_s","split"])
            w.writerows([[int(r["length_cm"])*10,r["trial"],r["cycles"],r["elapsed_s"],r["split"]] for r in reversed(old)])
        self.run_cli("--out","result")
        self.run_cli("same-mm.csv","--out","mm")
        first,second=self.read(),self.read("mm")
        self.assertEqual(first["bootstrap"],second["bootstrap"])
        self.assertEqual(first["models"],second["models"])
        self.assertEqual(first["review_rule"],second["review_rule"])

    def test_holdout_anomaly_never_recalibrates(self):
        source=ROOT/"examples/pendulum.csv"
        with source.open(newline="") as f:
            rows=list(csv.DictReader(f))
        index=next(i for i,r in enumerate(rows) if r["split"]=="test")
        rows[index]["elapsed_s"]=str(float(rows[index]["elapsed_s"])+5)
        with (self.dir/"altered.csv").open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        self.run_cli("--out","result")
        self.run_cli("altered.csv","--out","altered")
        x,y=self.read(),self.read("altered")
        self.assertEqual(x["review_rule"],y["review_rule"])
        self.assertEqual(x["bootstrap"],y["bootstrap"])
        self.assertEqual(x["n_test"],y["n_test"])
        self.assertEqual(y["review_count"]["test"],1)
        self.assertGreater(y["mae_s"],x["mae_s"])
        for model in x["models"]:
            self.assertEqual(x["models"][model]["train"],y["models"][model]["train"])

    def test_template(self):
        self.run_cli("--template","template.csv")
        raw=(self.dir/"template.csv").read_bytes()
        self.run_cli("--template","template.csv",good=False)
        self.assertEqual(raw,(self.dir/"template.csv").read_bytes())
        self.run_cli("template.csv","--out","invalid",good=False)
        self.assertFalse((self.dir/"invalid").exists())
