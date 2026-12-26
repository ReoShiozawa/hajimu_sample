"""プレイ結果を、はじむの外からもう一度検算する（標準ライブラリのみ）。"""

import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest

CHAPTER = Path(__file__).resolve().parents[1]
HAJIMU = os.environ.get("HAJIMU_BIN") or shutil.which("hajimu")


@unittest.skipUnless(HAJIMU, "hajimu をPATHに置くか、環境変数 HAJIMU_BIN を指定してください")
class GameExamples(unittest.TestCase):
    def play(self, filename, *args, succeeds=True):
        result = subprocess.run(
            [HAJIMU, CHAPTER / filename, *args], capture_output=True,
            text=True, encoding="utf-8", timeout=10, stdin=subprocess.DEVNULL,
        )
        self.assertEqual(result.returncode == 0, succeeds, result.stdout + result.stderr)
        return result.stdout

    def test_number_guessing_boundaries(self):
        # 両端や中央だけでなく、候補が2個・1個になる場合も同じ手順で終わる。
        for answer in [1, 2, 49, 50, 51, 73, 99, 100]:
            with self.subTest(answer=answer):
                out = self.play("02_number_guessing.jp", str(answer))
                steps = re.findall(r"第\d+回: (\d+)", out)
                self.assertTrue(steps)
                self.assertEqual(int(steps[-1]), answer)
                self.assertLessEqual(len(steps), 7)

    def test_invalid_answer(self):
        out = self.play("02_number_guessing.jp", "101", succeeds=False)
        self.assertIn("1〜100の整数", out)

    def test_maze(self):
        self.assertIn("最短: 7歩", self.play("03_maze_game.jp"))
        self.assertIn("ゴールへの道はありません。", self.play("03_maze_game.jp", "--blocked"))

    def test_two_aces(self):
        out = self.play("04_blackjack.jp")
        self.assertIn("AS, AH → 12点", out)
        self.assertIn("AS, AH, 9C → 21点", out)

    def test_deal_does_not_repeat_cards(self):
        out = self.play("04_blackjack.jp", "--random")
        dealt = []
        for label in ("最後の手札", "親の手札"):
            cards, printed_score = re.search(label + r": (.+) → (\d+)点", out).groups()
            hand = cards.split(", ")
            ranks = [card[:-1] for card in hand]
            # Aをまず1点で数え、余裕があるときだけ一枚を11点にする。
            score = sum(1 if r == "A" else 10 if r in {"J", "Q", "K"} else int(r) for r in ranks)
            if "A" in ranks and score + 10 <= 21:
                score += 10
            self.assertEqual(score, int(printed_score))
            dealt.extend(hand)
        self.assertEqual(len(dealt), len(set(dealt)))


if __name__ == "__main__":
    unittest.main()
