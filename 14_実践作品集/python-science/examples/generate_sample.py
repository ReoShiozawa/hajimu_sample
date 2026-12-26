"""同梱する教育用の合成データを標準ライブラリだけで再生成する。"""
import csv
import math
import random
import sys

rng = random.Random(20261226)
writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(["length_cm", "trial", "cycles", "elapsed_s", "split"])
for length in range(20, 131, 10):
    group = "test" if length in (30, 60, 90, 120) else "train"
    for trial in (1, 2, 3):
        cycles = 10
        # 10往復の所要時間に ±0.08秒以内の架空の計時誤差を加える。
        elapsed = cycles * 2 * math.pi * math.sqrt((length / 100) / 9.81)
        writer.writerow([length, trial, cycles, f"{elapsed+rng.uniform(-0.08,0.08):.3f}", group])
