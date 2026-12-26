"""同梱例に依存しない金額検算・出力検査。手元の本物の実行系を通す。"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parents[1]
HEADER = "日付,商品,数量,単価,単位原価\n"


def read_cells(archive, sheet):
    root = ET.fromstring(archive.read(f"xl/worksheets/sheet{sheet}.xml"))
    return {cell.attrib["r"]: "".join(cell.itertext()) for cell in root.findall(".//{*}c")}


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.src = self.work / "元データ.csv"
        self.out = self.work / "集計結果"

    def run_app(self, rows):
        self.src.write_text(HEADER + rows, encoding="utf-8-sig")
        return subprocess.run([sys.executable, str(BASE / "run.py"), str(self.src), "--out", str(self.out)],
                              capture_output=True, text=True, timeout=120)

    def test_replacement_data(self):
        p = self.run_app('2026-11-01,"お茶,冷",3,150,70\n2026-11-03,=1+1,1,100,140\n')
        self.assertEqual(p.returncode, 0, p.stderr)
        with zipfile.ZipFile(self.out / "report.xlsx") as book:
            summary = read_cells(book, 1)
            self.assertEqual([summary[k] for k in ("B5", "B6", "B7", "B8")],
                             ["4", "550", "350", "200"])
            self.assertEqual(read_cells(book, 4)["B3"], "=1+1")
            self.assertNotIn(b"<f>", book.read("xl/worksheets/sheet4.xml"))
        svg = ET.parse(self.out / "trends.svg").getroot()
        self.assertEqual(len(svg.findall("{*}polyline")), 3)
        self.assertIn("11/03", "".join(svg.itertext()))

    def test_zero_revenue(self):
        self.assertEqual(self.run_app("2026-01-01,試供品,1,0,80\n").returncode, 0)
        with zipfile.ZipFile(self.out / "report.xlsx") as book:
            summary = read_cells(book, 1)
            self.assertEqual(summary["B8"], "-80")
            self.assertIn("算出不可", summary["B9"])

    def test_rejects_invalid_data(self):
        for row in ["2026-02-30,A,2,200,40", "2026-01-01,A,-1,200,40",
                    "2026-01-01,A,1,9999999,1", "2026-01-01,A,1,3.5,1",
                    "2026-01-01,　,1,20,4"]:
            with self.subTest(row=row):
                self.assertNotEqual(self.run_app(row + "\n").returncode, 0)
                self.assertFalse(self.out.exists())

    def test_refuses_existing_destination(self):
        self.out.mkdir()
        existing = self.out / "trends.svg"
        existing.write_bytes(b"existing contents")
        self.assertNotEqual(self.run_app("2026-01-01,A,1,100,20\n").returncode, 0)
        self.assertEqual(existing.read_bytes(), b"existing contents")


if __name__ == "__main__":
    unittest.main()
