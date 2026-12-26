#!/bin/bash
# macOS: Finderからダブルクリックして作品を選ぶ。ネットワーク通信はしない。
set -u
# Finderから起動した場合も、スクリプト自身のディレクトリで実行する。
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf 'Python 3を用意してください。\n'; read -r -p 'Enterで閉じる'; exit 1
fi

# AppleScriptは選択ダイアログだけを担当する。
# キャンセルなら正常終了し、Pythonを実行しない。
choice="$(osascript -e 'choose from list {"文化祭の採算帳", "棚番", "振り子実験室", "はじむ物理工房"} with title "はじむ 実践作品 Pro" with prompt "使う作品を選んでください。" OK button name "開く" cancel button name "閉じる"' 2>/dev/null)" || exit 0
case "$choice" in
  はじむ物理工房)
    python3 launch.py atelier
    ;;
  棚番)
    # 練習・通常を分けることで、学習中に通常の台帳を変更しない。
    mode="$(osascript -e 'choose from list {"練習台帳（サンプル）", "本番台帳（自分の備品）"} with title "棚番" with prompt "台帳を選んでください。" OK button name "開く" cancel button name "閉じる"' 2>/dev/null)" || exit 0
    case "$mode" in
      練習台帳*) python3 launch.py inventory --demo ;;
      本番台帳*) python3 launch.py inventory ;;
      *) exit 0 ;;
    esac
    ;;
  文化祭の採算帳|振り子実験室)
    project=sales
    [[ "$choice" = 振り子実験室 ]] && project=science
    mode="$(osascript -e 'choose from list {"サンプルデータを使う", "自分のCSVを使う"} with title "データ選択" OK button name "次へ" cancel button name "閉じる"' 2>/dev/null)" || exit 0
    case "$mode" in
      サンプル*) python3 launch.py "$project" --open ;;
      自分*)
        # ファイル名を必ず引用符で囲み、空白や日本語を含む名前も1個の引数として扱う。
        csv="$(osascript -e 'POSIX path of (choose file with prompt "CSVファイルを選択してください。" of type {"public.comma-separated-values-text","public.text"})' 2>/dev/null)" || exit 0
        if [[ "$project" = sales ]]; then
          budget_mode="$(osascript -e 'choose from list {"予算なし", "予算CSVを使う"} with title "予算・採算" with prompt "固定費や目標を分析に含めますか？" OK button name "次へ" cancel button name "閉じる"' 2>/dev/null)" || exit 0
          if [[ "$budget_mode" = "予算CSVを使う" ]]; then
            budget="$(osascript -e 'POSIX path of (choose file with prompt "店舗別予算CSVを選択してください。" of type {"public.comma-separated-values-text","public.text"})' 2>/dev/null)" || exit 0
            python3 launch.py "$project" --csv "$csv" --budget "$budget" --open
          elif [[ "$budget_mode" = "予算なし" ]]; then
            python3 launch.py "$project" --csv "$csv" --open
          else
            exit 0
          fi
        else
          python3 launch.py "$project" --csv "$csv" --open
        fi
        ;;
      *) exit 0 ;;
    esac
    ;;
  *) exit 0 ;;
esac

# 終了コードは直前の実行が成功したかを示す。失敗時だけ表示を残す。
rc=$?
if [[ $rc -ne 0 ]]; then
  printf '\nエラーが発生しました。上のメッセージをご確認ください。\n'
  read -r -p 'Enterで閉じる'
fi
exit "$rc"
