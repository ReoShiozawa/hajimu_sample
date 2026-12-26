#!/usr/bin/env python3
"""macOSのユーザー用ランチャーを実行し、対象アプリの実ウィンドウだけを撮影する。

python3 -B tests/visual_qa.py --hajimu /path/to/nihongo --output /tmp/atelier-qa
macOS / Swift / 画面収録権限 / Pillow（取得画像の指標用）が必要。
GitHubや外部の計測サービスには送らない。公開資料にはウィンドウ単体の画像だけ使う。
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]



def evidence(runtime):
    """実行した版をソース・依存・画像のハッシュで識別する（Mac利用者名は記録しない）。"""
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    files = [ROOT / "atelier.jp", ROOT / "native/physics_lab.hjp", ROOT / "hajimu.lock",
             ROOT / "hajimu_packages/engine_3d/hajimu-prebuilt.hjp",
             ROOT / "hajimu_packages/engine_physics/hajimu-prebuilt.hjp"]
    assets = {str(p.relative_to(ROOT)): digest(p)
              for p in sorted((ROOT / "assets/render").glob("*")) if p.is_file()}
    return {
        "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "os": f"{platform.system()} {platform.mac_ver()[0]} ({platform.machine()})",
        "runtime_sha256": digest(runtime),
        "sha256": {str(p.relative_to(ROOT)): digest(p) for p in files},
        "render_assets_sha256": hashlib.sha256(json.dumps(assets, sort_keys=True).encode()).hexdigest(),
    }


def native_pid(parent):
    result = subprocess.run(["pgrep", "-P", str(parent)], text=True, capture_output=True)
    return [int(x) for x in result.stdout.split()]


def capture(out, wid):
    from PIL import Image, ImageStat

    subprocess.run(["screencapture", "-x", "-o", "-l", str(wid), str(out)], check=True, timeout=10)
    with Image.open(out) as source:
        im = source.convert("RGB")
        # タイトルバーを除いた中央の画素を検証。空の黒画面で「成功」にしない。
        w, h = im.size
        if w < 500 or h < 350:
            raise RuntimeError(f"unexpected screenshot resolution: {w}x{h}")
        scene = im.crop((w // 10, h // 6, w * 9 // 10, h * 9 // 10)).resize((128, 90))
        spread = round(sum(ImageStat.Stat(scene).stddev) / 3, 2)
        palette = len(scene.getcolors(maxcolors=128 * 90) or [])
        if spread < 7 or palette < 40:
            raise RuntimeError(f"scene appears blank (σ {spread}, colors {palette})")
        return {"pixels": [w,h], "sample_color_count": palette, "sample_stddev": spread}


def run_scene(index, runtime, helper, frames, output, inputs):
    launch = [sys.executable, "-B", "run.py", "--hajimu", str(runtime),
              "--scene", str(index), "--frames", str(frames)]
    proc = subprocess.Popen(launch, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    pid = None
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and proc.poll() is None:
            for child in native_pid(proc.pid):
                test = subprocess.run([helper, str(child), "window"], text=True, capture_output=True)
                if test.returncode == 0:
                    pid = child
                    window = int(test.stdout.strip())
                    break
            if pid is not None:
                break
            time.sleep(0.06)
        if pid is None:
            raise RuntimeError("could not find app-owned SDL window (Screen Recording permission required)")
        time.sleep(0.7)
        stats = capture(output / f"scene-{index}.png", window)
        expected_end = index
        if inputs:
            target = (index % 4) + 1
            code = [18, 19, 20, 21][target - 1]
            subprocess.run([helper, str(pid), "key", str(code)], check=True, timeout=6)
            expected_end = target
            time.sleep(0.25)
            capture(output / f"scene-{index}-switched.png", window)
        log = proc.communicate(timeout=90)[0]
        (output / f"scene-{index}.log").write_text(log, encoding="utf-8")
        ready = re.search(r"ATELIER_READY scene=(\d+)", log)
        done = re.search(r"ATELIER_DONE scene=(\d+) frames=(\d+) ticks=(\d+)", log)
        if (proc.returncode != 0 or not ready or int(ready.group(1)) != index
            or not done or int(done.group(1)) != expected_end or int(done.group(2)) != frames or int(done.group(3)) <= 0):
            raise RuntimeError(f"scene {index} did not render/advance/exit as expected:\n{log[-2000:]}")
        return {**stats, "scene": index, "end_scene": int(done.group(1)),
                "frames": int(done.group(2)), "physics_ticks": int(done.group(3))}
    except Exception:
        if proc.poll() is not None and not (output / f"scene-{index}.log").exists():
            tail = proc.communicate()[0] or ""
            (output / f"scene-{index}.log").write_text(tail, encoding="utf-8")
            if tail:
                print(tail[-1800:], file=sys.stderr)
        raise
    finally:
        if proc.poll() is None:
            # 終了対象はテストが起動したランチャーとその子だけ。
            for child in native_pid(proc.pid):
                try: os.kill(child, 15)
                except ProcessLookupError: pass
            proc.terminate()
            proc.communicate(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hajimu", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--scenes", nargs="+", type=int, choices=range(1,5), default=[1,2,3,4])
    parser.add_argument("--frames", type=int, default=350)
    parser.add_argument("--inputs", action="store_true", help="対象PIDだけに区画キーを送り最終sceneを照合")
    args = parser.parse_args()
    if platform.system() != "Darwin": parser.error("この画面QAはmacOS専用です")
    if not 120 <= args.frames <= 1000: parser.error("--frames must be 120–1000")
    args.output.mkdir(parents=True,exist_ok=True)
    if any(args.output.iterdir()): parser.error("--output は空のフォルダを指定してください")
    with tempfile.TemporaryDirectory(prefix="kinetic-native-qa-") as tmp:
        helper = str(Path(tmp) / "window")
        subprocess.run(["swiftc", str(ROOT/"tests/visual_qa.swift"), "-o", helper], check=True)
        # Check again after all cases: evidence must not silently mix different app revisions.
        subprocess.run([sys.executable, "-B", "build.py"], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        before = evidence(args.hajimu.resolve())
        rows = []
        for index in args.scenes:
            row = run_scene(index, args.hajimu.resolve(), helper, args.frames, args.output, args.inputs)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            rows.append(row)
        after = evidence(args.hajimu.resolve())
        if {k:v for k,v in before.items() if k!="utc"} != {k:v for k,v in after.items() if k!="utc"}:
            raise RuntimeError("テスト中に起動コード・依存・素材が変わりました。最終版で取り直してください")
        (args.output/"environment.json").write_text(json.dumps(after,indent=2)+"\n",encoding="utf-8")
        (args.output/"results.json").write_text(json.dumps(rows,indent=2)+"\n",encoding="utf-8")

if __name__ == "__main__":
    main()
