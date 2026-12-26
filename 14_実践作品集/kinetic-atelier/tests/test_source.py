"""配布するソースそのものの回帰テスト。ネット・GPU・はじむのインストールは不要。

python3 -B -m unittest discover -s tests -p test_source.py -v
実物の物理演算や画面表示を検証するテストとは分ける。
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
PARTS = (
    "00_boot.jp",
    "10_world.jp",
    "20_scenes.jp",
    "30_render.jp",
    "40_controls.jp",
    "90_main.jp",
)
# Markdownの外部URLは、このオフラインテストからは開かない。
MARKDOWN_LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class DistributionTests(unittest.TestCase):
    def test_source_parts_are_utf8_and_substantial(self) -> None:
        """日本語のファイルを欠損や文字化けのある状態で配布しない。"""
        for name in PARTS:
            with self.subTest(name=name):
                source = (ROOT / "src" / name).read_text(encoding="utf-8")
                self.assertNotIn("\x00", source)
                self.assertNotIn("\ufffd", source)
                self.assertTrue(source.strip())

    def test_build_reproducible_in_a_clean_copy(self) -> None:
        """同じソースからは同じ実行ファイルを作り、同梱版の更新忘れを検出する。"""
        with tempfile.TemporaryDirectory(prefix="はじむ build ") as scratch:
            clean = Path(scratch) / "配布前のコピー"
            clean.mkdir()
            shutil.copy2(ROOT / "build.py", clean)
            shutil.copytree(ROOT / "src", clean / "src")
            fingerprints = []
            for _ in range(2):
                # 別ディレクトリから呼び、偶然現在のパスに依存しないことも確認。
                subprocess.run(
                    [sys.executable, "-I", "-B", str(clean / "build.py")],
                    cwd=scratch, check=True, capture_output=True, text=True,
                    timeout=45,
                )
                fingerprints.append(digest(clean / "atelier.jp"))
            self.assertEqual(fingerprints[0], fingerprints[1])
            self.assertEqual(fingerprints[0], digest(ROOT / "atelier.jp"))

    def test_assembled_app_contains_each_part_in_order(self) -> None:
        """順序に意味がある。未接続の下書きファイルでテストが通るのを防ぐ。"""
        app = (ROOT / "atelier.jp").read_text(encoding="utf-8")
        previous_end = 0
        for name in PARTS:
            with self.subTest(name=name):
                fragment = (ROOT / "src" / name).read_text(encoding="utf-8").strip()
                index = app.find(fragment, previous_end)
                self.assertNotEqual(index, -1, f"{name} が生成物に見つかりません")
                previous_end = max(previous_end, index + len(fragment))

    def test_readme_and_workbook_links_stay_valid(self) -> None:
        """教材から開くローカルソース・画像があり、配布ディレクトリの外を指さない。"""
        for relative in ("README.md", "docs/educational.md", "native/README.md"):
            document = ROOT / relative
            for match in MARKDOWN_LINK.finditer(document.read_text(encoding="utf-8")):
                target = match.group(1).strip("<> ")
                link = urlsplit(target)
                if link.scheme in {"https", "http", "mailto"} or not link.path:
                    continue
                with self.subTest(page=relative, link=target):
                    self.assertFalse(link.scheme or link.netloc)
                    destination = (document.parent / unquote(link.path)).resolve()
                    self.assertTrue(destination.is_relative_to(ROOT))
                    self.assertTrue(destination.exists(), target)

    def test_launcher_describes_setup_without_opening_window(self) -> None:
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "run.py"), "--help"],
            cwd=ROOT.parent, check=True, capture_output=True, text=True, timeout=10,
        )
        self.assertIn("--hajimu", result.stdout)
        self.assertIn("--setup", result.stdout)

    def test_registry_and_lock_choose_same_dependencies(self) -> None:
        manifest = json.loads((ROOT / "hajimu.json").read_text(encoding="utf-8"))
        pins = json.loads((ROOT / "hajimu.lock").read_text(encoding="utf-8"))["packages"]
        self.assertEqual(manifest["entry"], "atelier.jp")
        self.assertEqual(set(manifest["dependencies"]), set(pins))
        for name, spec in manifest["dependencies"].items():
            with self.subTest(name=name):
                self.assertEqual(spec["version"], pins[name]["version"])
                self.assertRegex(pins[name]["commit"], r"^[0-9a-f]{40}$")
                for platform in ("macos-arm64", "linux-x64", "windows-x64"):
                    self.assertRegex(pins[name][platform], r"^[0-9a-f]{64}$")

    def test_local_physics_binary_matches_build_record(self) -> None:
        """署名付きの公式版と作品内修正版を混同せず、梱包時の取り違えを検出する。"""
        receipt = json.loads((ROOT / "native" / "physics_lab.json").read_text(encoding="utf-8"))
        self.assertIn(receipt["platform"], {"macos-arm64", "linux-x64", "windows-x64"})
        self.assertRegex(receipt["sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(digest(ROOT / "native" / "physics_lab.hjp"), receipt["sha256"])

    def test_obj_references_existing_vertices(self) -> None:
        """OBJを共通メッシュとして読む。存在しない頂点/UV/法線や空の面を見つける。"""
        folder = ROOT / "assets" / "render"
        # 参照先ファイルを消しても glob の検査対象から外れて通ってしまわないようにする。
        render = (ROOT / "src" / "30_render.jp").read_text(encoding="utf-8")
        required = set(re.findall(r'"assets/render/([^"/]+\.obj)"', render))
        files = {p.name: p for p in folder.glob("*.obj")}
        self.assertTrue(required)
        self.assertFalse(required - set(files), f"不足: {required - set(files)}")
        for obj in files.values():
            with self.subTest(mesh=obj.name):
                counts = {"v": 0, "vt": 0, "vn": 0}
                triangles = 0
                for line in obj.read_text(encoding="utf-8").splitlines():
                    fields = line.split("#", 1)[0].split()
                    if not fields:
                        continue
                    head, args = fields[0], fields[1:]
                    if head in counts:
                        self.assertIn(len(args), {"v": (3, 4), "vn": (3,), "vt": (1, 2, 3)}[head])
                        self.assertTrue(all(math.isfinite(float(v)) for v in args))
                        counts[head] += 1
                    elif head == "f":
                        self.assertEqual(len(args), 3, "配布用モデルは三角形に分割する")
                        for vertex in args:
                            indices = vertex.split("/")
                            self.assertTrue(indices[0])
                            self.assertLessEqual(len(indices), 3)
                            for part, typ in zip(indices, ("v", "vt", "vn")):
                                if part:
                                    self.assertIn(int(part), range(1, counts[typ] + 1))
                        triangles += 1
                self.assertGreater(triangles, 0)

    def test_hud_textures_have_png_dimensions(self) -> None:
        paths = [ROOT / "assets" / "render" / f"{name}.png"
                 for name in ["deck", "studio", "controls", "manual", "run", "pause",
                              "laps", "bodies", "speed-1", "speed-25", "speed-50",
                              "select-box", "select-ball", "select-capsule",
                              *(f"gravity-{name}" for name in ("earth", "moon", "jupiter", "zero")),
                              *(f"scene-{i}" for i in range(1, 5)),
                              *(f"num-{i}" for i in range(10))]]
        for path in paths:
            with self.subTest(texture=path.name):
                with path.open("rb") as source:
                    header = source.read(29)
                self.assertEqual(header[:8], bytes.fromhex("89504e470d0a1a0a"))
                self.assertEqual(header[12:16], b"IHDR")
                width, height = struct.unpack(">II", header[16:24])
                # 現在の登録描画プラグインは密詰めの画素をそのままGLに渡す。
                # 8bit RGBの幅38だと114バイト/行でずれるので、行末を4バイト境界に。
                self.assertEqual(header[24], 8)
                channels_by_png_type = {2: 3, 6: 4}
                self.assertIn(header[25], channels_by_png_type)
                self.assertEqual(width * channels_by_png_type[header[25]] % 4, 0)
                self.assertGreater(min(width, height), 0)
                self.assertLessEqual(max(width, height), 8192)

    def test_no_machine_specific_path_in_native_source(self) -> None:
        """開発機のホームや一時ディレクトリを、他の人のPCで参照しない。"""
        pattern = re.compile(r"(?:/Users/[^/\s]+/|/private/tmp/|[A-Za-z]:\\Users\\[^\\]+\\)")
        for path in [(ROOT / "src" / part) for part in PARTS]:
            with self.subTest(name=path.name):
                self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
