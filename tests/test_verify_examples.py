"""一覧の漏れや間違った正解がCIをすり抜けないための小さな回帰テスト。"""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "verify_examples", Path(__file__).resolve().parents[1] / "tools" / "verify_examples.py"
)
verify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify)


class VerificationTests(unittest.TestCase):
    def test_exact_line_and_order(self):
        verify.check_output({"lines": ["1", "2"]}, "1\n2\n3\n")
        for output in ["12\n", "2\n1\n"]:
            with self.assertRaises(ValueError):
                verify.check_output({"lines": ["1", "2"]}, output)

    def test_variable_output_matches_whole_line(self):
        verify.check_output({"pattern": r"番号: [0-9]{3}"}, "番号: 007\n")
        with self.assertRaises(ValueError):
            verify.check_output({"pattern": r"番号: [0-9]{3}"}, "番号: 1000\n")

    def test_duplicate_case_and_missing_expectation(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "cases.json"
            case = {"file": "a.jp", "mode": "cli", "lines": ["ok"]}
            for items in [[case, case], [{"file": "a.jp", "mode": "cli"}],
                          [{"file": "a.jp", "mode": "gui"}]]:
                file.write_text(json.dumps(items), encoding="utf-8")
                with self.assertRaises(ValueError):
                    verify.load_cases(file)

    def test_sources_exclude_installed_packages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ["02_資料/教材.jp", "02_資料/hajimu_packages/依存.jp", "_hajimu/examples/test.jp"]:
                file = root / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
            self.assertEqual(set(verify.source_files(root)), {"02_資料/教材.jp"})

    def test_guide_links(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            chapter = root / "00_入門"
            chapter.mkdir()
            doc = root / "README.md"
            (chapter / "README.md").touch()
            doc.write_text("[入門](00_入門/)\n```\n[例](missing)\n```\n", encoding="utf-8")
            self.assertEqual(verify.check_guides(root), [])
            doc.write_text("[入門](00_入門/)\n![見本](missing.png)\n", encoding="utf-8")
            self.assertEqual(len(verify.check_guides(root)), 1)


if __name__ == "__main__":
    unittest.main()
