#!/usr/bin/env python3
"""実SDLウィンドウへの入力を、変更前の学習用コードに観測だけを足して検査する。

python3 -B tests/trace_input.py --hajimu /path/to/nihongo --output /tmp/atelier-input
3D・物理パッケージを用意したmacOSで実行。キーは実験中のPID・窓だけに送る。
本体 atelier.jp は書き換えない。コードの実行、物体追加・選択・削除は実処理をそのまま使う。
"""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

from visual_qa import ROOT, capture, evidence

# macOSの物理キーコード。SDL上で得たキー名と一対一で照合する。
KEYS = [("4",21), ("SPACE",49), ("B",11), ("N",45), ("C",8), ("TAB",48),
        ("I",34), ("F",3), ("X",7), ("Y",16), ("G",5), ("V",9), ("L",37),
        ("H",4), ("R",15), ("ESC",53)]
FIELDS = ["scene","paused","stepOnce","gravity","speed","quality","helpOpen","selected","camDist"]
TRUE, FALSE = "真", "偽"


def observed_source(original):
    """入力処理を呼んだ直後の状態だけを記録。条件分岐・操作処理・クロックは変えない。"""
    names = json.dumps([name for name,_ in KEYS])
    values = [f'文字列化(state["{f}"])' for f in FIELDS] + ['文字列化(len(objects))','文字列化(world_ticks)', '文字列化(G["マウスX"]())', '文字列化(G["マウスY"]())']
    fields = ' + "|" + '.join(values)
    code = (f'\n        各 qaKey を {names} の中:\n'
            '            もし G["キー押し"](G["キーコード"](qaKey)) なら\n'
            f'                表示("QA|" + qaKey + "|" + {fields})\n'
            '            終わり\n        終わり\n')
    location = '        controls_tick(dt)'
    if original.count(location) != 1:
        raise RuntimeError("入力処理の位置が変わったため、観測点を再確認してください")
    return original.replace(location, location + code)


def check(log):
    rows = [line.split("|") for line in log.splitlines() if line.startswith("QA|")]
    if [row[1] for row in rows] != [name for name,_ in KEYS]:
        raise AssertionError("実行窓にすべてのキーが順に届いていません")
    samples = {r[1]:dict(zip(FIELDS + ["count","ticks","mouseX","mouseY"],r[2:],strict=True)) for r in rows}
    def n(key,field):
        return float(samples[key][field])
    assert n("4","scene")==4 and samples["SPACE"]["paused"]==TRUE
    assert all(n(key,"count")==n(prev,"count")+1 for key,prev in [("B","SPACE"),("N","B"),("C","N")])
    # OSのポインタ移動もSDLから観測する。ボタンの仮実装に直接座標を渡さない。
    assert n("B","mouseX") < n("N","mouseX") < n("C","mouseX"), "pointer move did not reach SDL"
    assert n("TAB","selected")>=0 and n("F","camDist") <=16
    assert n("X","count")==n("F","count")-1 and n("X","selected")==-1
    assert samples["Y"]["stepOnce"]==TRUE and n("G","ticks")==n("Y","ticks")+1
    assert abs(n("G","gravity")+1.62)<1e-8 and n("V","speed")==.25
    assert samples["L"]["quality"]==FALSE and samples["H"]["helpOpen"]==TRUE
    assert n("R","count")==n("4","count") and n("R","ticks")==0 and samples["R"]["paused"]==FALSE
    assert "ATELIER_DONE scene=4" in log and "エラー -->" not in log
    return samples


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hajimu",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    args=ap.parse_args()
    if platform.system()!="Darwin": ap.error("このウィンドウQAはmacOS専用です")
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()): ap.error("書き損じ防止のため --output は空フォルダを指定してください")
    sys.path.insert(0,str(ROOT))
    from run import resolve_runtime, validate_packages, validate_local_physics
    from build import build
    runtime=resolve_runtime(str(args.hajimu)); validate_packages(); validate_local_physics()
    built=build()
    with tempfile.TemporaryDirectory(prefix="kinetic-input-trace-") as name:
        tmp=Path(name); home=tmp/"home"; home.mkdir()
        for asset in ("assets","native","hajimu_packages","hajimu.json","hajimu.lock"):
            (tmp/asset).symlink_to(ROOT/asset)
        (tmp/"observe.jp").write_text(observed_source(built.read_text(encoding="utf-8")),encoding="utf-8")
        helper=tmp/"window"
        subprocess.run(["swiftc",str(ROOT/"tests/visual_qa.swift"),"-o",str(helper)],check=True)
        with (out/"trace.log").open("w",encoding="utf-8") as fp:
            proc=subprocess.Popen([str(runtime),"observe.jp","1","4000"],cwd=tmp,
                env={**os.environ,"HOME":str(home)},stdout=fp,stderr=subprocess.STDOUT)
            try:
                deadline=time.monotonic()+10
                while time.monotonic()<deadline and proc.poll() is None:
                    match=subprocess.run([str(helper),str(proc.pid),"window"],capture_output=True,text=True)
                    if match.returncode==0:
                        wid=int(match.stdout.strip()); break
                    time.sleep(.07)
                else:
                    raise RuntimeError("テスト実行窓が開きませんでした。trace.log を参照してください")
                time.sleep(.45)
                for key,code in KEYS:
                    # 新しい物体は工作台を指した位置に生じる。ユーザーの実カーソル位置に依存させない。
                    positions={"B":("0.46","0.56"),"N":("0.53","0.56"),"C":("0.60","0.56")}
                    if key in positions:
                        subprocess.run([str(helper),str(proc.pid),"move",*positions[key]],check=True,timeout=6)
                    subprocess.run([str(helper),str(proc.pid),"key",str(code)],check=True,timeout=6)
                    time.sleep(.10)
                    if key=="H": capture(out/"help.png",wid)
                if proc.wait(timeout=8): raise RuntimeError("テスト実行が異常終了しました")
            finally:
                if proc.poll() is None: proc.terminate();proc.wait(timeout=5)
        samples=check((out/"trace.log").read_text(encoding="utf-8"))
        result={"source":evidence(runtime),"actual_keys":samples}
        (out/"input-results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(f"PASS: {len(samples)} native keys and state transitions")

if __name__=="__main__":
    main()
