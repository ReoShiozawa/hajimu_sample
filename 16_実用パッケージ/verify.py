"""実行結果と失敗時のメッセージを検査。利用者のデータやログは変更しない。"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
CLI = shutil.which(sys.argv[1] if len(sys.argv) > 1 else "hajimu")
if not CLI:
    sys.exit("verify.py の引数に処理系のパスを指定してください")


def check(name, expected, answers="", failure=False):
    p = subprocess.run([CLI, name], cwd=work, input=answers + "\n", encoding="utf-8",
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45)
    if (p.returncode != 0) != failure or expected not in p.stdout or p.returncode < 0:
        sys.exit(f"{name}: expected {expected!r}, status={p.returncode}\n{p.stdout}")
    print("OK", name, expected)


with tempfile.TemporaryDirectory() as folder:
    work = Path(folder)
    for path in ROOT.glob("*.jp"):
        shutil.copy(path, work)
    for filename in ["notes.html", "sales.csv", "hajimu.json", "hajimu.lock"]:
        shutil.copy(ROOT / filename, work)
    shutil.copytree(ROOT / "hajimu_packages", work / "hajimu_packages")
    for name, expected in {
        "01_http": "q=A%26B", "02_crypto": "注文を受け付けました",
        "03_datetime": "2026-01-02T03:00:00", "04_log": "真", "05_config": "9000",
        "06_auth": "43", "07_html": "[東京, 京都]", "08_onnx": "1", "09_science": "2.236",
        "10_japanese": "gakkou", "11_stats": "12\n4", "12_linalg": "[2, 3]",
        "13_nn": "[4]", "14_chemistry": "44.009", "15_features": "[[0, 1, 0, 0, 0]]",
        "16_signal": "[2, 4, 4, 4, 2]",
    }.items():
        check(name + ".jp", expected)
    check("search.jp", "該当段落: 2 総一致: 3", "予約")
    check("search.jp", "総一致: 0", "未掲載")
    check("search.jp", "検索語を入力", " ", True)
    check("mass.jp", "質量 (g): 36.03", "H2O\nmol\n2")
    check("mass.jp", "物質量 (mol): 1", "CO2\ng\n44.009")
    check("mass.jp", "化学式を確認", "Xx", True)
    check("mass.jp", "量は正の数", "H2O\ng\n-2", True)
    check("demand.jp", "予想注文数: 20", "40")
    check("demand.jp", "整数を入力", "2x", True)
    (work / "sales.csv").write_text("people,orders\n1,2\n2,4\n3,6\n4,8\n5,10\n")
    check("demand.jp", "予想注文数: 6", "3")
    (work / "sales.csv").write_text("people,orders\n1,2\n")
    check("demand.jp", "5日分以上", "3", True)
