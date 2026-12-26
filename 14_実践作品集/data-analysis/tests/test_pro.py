"""店舗比較/予算/HTMLの回帰テスト。公開入口を実行する。"""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parents[1]
SALES = ["日付", "商品", "数量", "単価", "単位原価", "店舗"]
BUDGET = ["店舗", "固定費", "目標売上", "目標利益"]


def write(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(rows)


def cells(book, sheet):
    element = ET.fromstring(book.read(f"xl/worksheets/sheet{sheet}.xml"))
    return {c.attrib["r"]: "".join(c.itertext()) for c in element.findall(".//{*}c")}


class ProReport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.src = self.work / "売上.csv"
        self.budget = self.work / "予算.csv"
        self.out = self.work / "出力"

    def app(self, sale, budget=None):
        write(self.src, [SALES] + sale)
        args = [sys.executable, str(BASE / "run.py"), str(self.src), "--out", str(self.out)]
        if budget is not None:
            write(self.budget, [BUDGET] + budget)
            args += ["--budget", str(self.budget)]
        return subprocess.run(args, capture_output=True, text=True, timeout=120)

    def test_grouped_budget(self):
        records = [
            ["2026-09-01", "C", 2, 200, 30, "A|B"],
            ["2026-09-01", "B|C", 3, 180, 120, "A"],
            ["2026-09-02", "C", 1, 150, 100, "A|B"]
        ]
        budget = [["A|B", 150, 500, 200], ["A", 200, 700, 100]]
        r = self.app(records, budget)
        self.assertEqual(r.returncode, 0, r.stderr)
        with zipfile.ZipFile(self.out / "report.xlsx") as book:
            summary = cells(book, 1)
            self.assertEqual([summary[x] for x in ("B6","B7","B8","B14","B15","B18","B20","B21")],
                             ["1090","520","570","350","220","-110","-80","670"])
            shop = cells(book, 5)
            self.assertEqual([shop[x] for x in ("A2","H2","M2","A3","H3","M3")],
                             ["A|B","240","212","A","-20","600"])
            items = cells(book, 6)
            self.assertEqual({(items[f"A{i}"],items[f"B{i}"]) for i in (2,3)},
                             {("A|B","C"),("A","B|C")})
            view = ET.fromstring(book.read("xl/worksheets/sheet5.xml"))
            self.assertEqual(view.find(".//{*}pane").get("state"),"frozen")
        html = (self.out / "report.html").read_text(encoding="utf-8")
        self.assertIn('id="store-filter"',html)
        self.assertIn('data-store="A|B"',html)
        self.assertIn("1,090 円",html)

    def test_sanitization_no_budget(self):
        unsafe = "</script><img src=x onerror=alert(1)>"
        p = self.app([["2026-01-01",unsafe,1,100,40,"=1+2"]])
        self.assertEqual(p.returncode, 0, p.stderr)
        report = (self.out / "report.html").read_text(encoding="utf-8")
        self.assertIn("&lt;/script&gt;&lt;img", report)
        self.assertNotIn(unsafe, report)
        with zipfile.ZipFile(self.out / "report.xlsx") as book:
            self.assertEqual(cells(book, 1)["B15"],"未設定")
            self.assertEqual(cells(book, 4)["I2"],"=1+2")
            self.assertNotIn(b"<f>", book.read("xl/worksheets/sheet4.xml"))

    def test_budget_validation(self):
        sale = [["2026-01-01","A",1,100,50,"A"]]
        for budget in ([], [["B",1,1,1]], [["A",1,1,1],["A",1,1,1]], [["A",-1,1,1]],
                       [["A",1,1,1000000000]]):
            with self.subTest(budget=budget):
                r = self.app(sale, budget)
                self.assertNotEqual(r.returncode,0)
                self.assertFalse(self.out.exists())

    def test_embedded_carriage_return(self):
        # XMLでCR/CRLFがLFへ正規化されるため、名称内だけは明示的に拒否する。
        # CSVのレコード区切りとしての通常のCRLFはwrite()が生成している。
        for name in ("A\rB", "A\r\nB"):
            with self.subTest(name=name):
                result = self.app([["2026-01-01", name, 1, 100, 20, "A"]])
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.out.exists())
                self.assertIn("LF", result.stderr)

        # LFのみの埋め込み改行はCSV引用符の中で扱える。
        result = self.app([["2026-01-01", "A\nB", 1, 100, 20, "A"]])
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(self.out / "report.xlsx") as book:
            self.assertEqual(cells(book, 4)["B2"], "A\nB")

    def test_undefined_and_huge_break_even(self):
        # 10^15超の見通しは誤った桁に丸めず明示して出す。
        sale = [["2026-01-01","A",9999,999999,999999,"A"],
                ["2026-01-01","A",1,1,0,"A"],
                ["2026-01-01","B",1,0,10,"B"]]
        r = self.app(sale,[["A",999999999,0,0],["B",1,0,0]])
        self.assertEqual(r.returncode,0,r.stderr)
        with zipfile.ZipFile(self.out / "report.xlsx") as book:
            s = cells(book,5)
            self.assertEqual((s["M2"],s["N2"],s["M3"],s["F3"]),
                             ("15桁超","算出不可","算出不可","算出不可"))


if __name__ == "__main__":
    unittest.main()
