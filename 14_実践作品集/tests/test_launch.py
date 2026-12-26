"""共通起動の回帰テスト。外部アプリをモック化し、引数と終了コードだけを検査する。"""
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import launch

class LauncherTests(unittest.TestCase):
    # 一時ディレクトリを使い、普段の台帳や成果物に触れない。
    # subprocess.runの差し替えでは、本当に呼ばれる引数だけを検証する。

    def test_unique_path_preserves_earlier_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = pathlib.Path(tmp) / "成果物"
            first = launch.output_path(parent, "sales")
            first.mkdir()
            (first / "keep.txt").write_text("keep")
            second = launch.output_path(parent, "sales")
            self.assertNotEqual(first, second)
            self.assertEqual((first / "keep.txt").read_text(), "keep")
            self.assertFalse(second.exists())

    def test_real_path_forwarding_without_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = pathlib.Path(tmp)
            data = parent / '売上 & "$.csv'
            data.touch()
            def fake_run(args, **kwargs):
                self.assertIn(str(data.resolve()), args)
                self.assertNotIn("shell", kwargs)
                result = pathlib.Path(args[-1])
                result.mkdir()
                return SimpleNamespace(returncode=0)
            with patch("launch.subprocess.run", side_effect=fake_run):
                self.assertEqual(launch.run_report("sales", data, parent, False), 0)

    def test_failed_process_does_not_open_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("launch.subprocess.run", return_value=SimpleNamespace(returncode=4)), \
                 patch("launch.reveal") as opened:
                self.assertEqual(launch.run_report("science", None, pathlib.Path(tmp), True), 4)
                opened.assert_not_called()

    def test_missing_result_is_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("launch.subprocess.run", return_value=SimpleNamespace(returncode=0)):
                with self.assertRaises(RuntimeError):
                    launch.run_report("sales", None, pathlib.Path(tmp), False)

    def test_open_actual_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            def fake_run(args, **kwargs):
                out = pathlib.Path(args[-1])
                out.mkdir()
                (out / "report.html").write_text("<html></html>")
                return SimpleNamespace(returncode=0)
            with patch("launch.subprocess.run", side_effect=fake_run), patch("launch.reveal") as opened:
                self.assertEqual(launch.run_report("science", None, pathlib.Path(tmp), True), 0)
                self.assertEqual(opened.call_args.args[0].name, "report.html")
                self.assertTrue(opened.call_args.args[0].is_file())


    def test_atelier_uses_scene_without_shell(self):
        parser = launch.build_parser()
        args = parser.parse_args(["atelier", "--scene", "2", "--frames", "8"])
        with patch("launch.subprocess.run", return_value=SimpleNamespace(returncode=7)) as child:
            self.assertEqual(launch.run_atelier(args.scene, args.setup, args.frames), 7)
            command = child.call_args.args[0]
            self.assertEqual(command[-4:], ["--scene", "2", "--frames", "8"])
            self.assertEqual(child.call_args.kwargs["cwd"].name, "kinetic-atelier")

    def test_atelier_setup_only_installs_dependencies(self):
        with patch("launch.subprocess.run", return_value=SimpleNamespace(returncode=0)) as child:
            self.assertEqual(launch.run_atelier(1, True, 0), 0)
            self.assertEqual(child.call_args.args[0][2:], ["--setup"])

    def test_parser_keeps_project_options_separate(self):
        # 責務の違う作品のCLI引数が混ざらないことを確認する。
        parser = launch.build_parser()
        sales = parser.parse_args(["sales", "--budget", "予算.csv"])
        self.assertEqual(sales.budget, pathlib.Path("予算.csv"))
        self.assertFalse(hasattr(sales, "time_resolution_s"))
        science = parser.parse_args(["science", "--time-resolution-s", "0.02"])
        self.assertEqual(science.time_resolution_s, "0.02")
        self.assertFalse(hasattr(science, "budget"))

    def test_inventory_preserves_db_and_demo_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "自分の 備品.sqlite3"
            with patch("launch.subprocess.run", return_value=SimpleNamespace(returncode=6)) as child:
                self.assertEqual(launch.run_inventory(db, True), 6)
                self.assertEqual(child.call_args.args[0][-3:], ["--db", str(db.resolve()), "--demo"])
                self.assertFalse(db.exists())

    def test_science_resolution_is_forwarded(self):
        with tempfile.TemporaryDirectory() as tmp:
            def fake_run(args, **kwargs):
                self.assertIn("--length-resolution-mm", args)
                self.assertEqual(args[args.index("--length-resolution-mm") + 1], "1")
                self.assertEqual(args[args.index("--time-resolution-s") + 1], "0.01")
                pathlib.Path(args[-1]).mkdir()
                return SimpleNamespace(returncode=0)
            with patch("launch.subprocess.run", side_effect=fake_run):
                self.assertEqual(launch.run_report("science", None, pathlib.Path(tmp), False,
                                                   length_resolution="1", time_resolution="0.01"), 0)

if __name__ == "__main__":
    unittest.main()
