# 救急支援MAPPOの学習前・途中・学習後の比較

同じ初期値から学習した場合に、開発ケースで到達が改善するかを調べた。PyTorchの初期化と行動サンプリングのシードを42、43、44に変え、各シードで学習前、1ラウンド後、2ラウンド後を保存した。1ラウンドは既存の学習用3ケースから各1試行。学習・開発のシナリオシードは各ケースで固定した。

比較では全チェックポイントに同じ候補生成、同一道路への減点0.25、60制御ステップの上限を適用した。観測、学習報酬、救急隊の経路探索は従来のものを使用した。評価専用4ケースは使用していない。

## 結果

| 学習シード | 西・学習前 | 西・1ラウンド | 西・2ラウンド | 南・学習前／1ラウンド／2ラウンド |
|---|---:|---:|---:|---:|
| 42 | 35 | 36 | 33 | 37／37／37 |
| 43 | 47 | 47 | 47 | 37／37／37 |
| 44 | 31 | 36 | 32 | 37／37／37 |

数値は救急隊の初到達までの制御ステップ。学習前・1ラウンド後・2ラウンド後ともに6/6で到達した。6試行の平均は順に37.3、38.3、37.2ステップだった。西の学習前から2ラウンド後への変化は、シード順に2ステップ短縮、同じ、1ステップ延長。南の初到達時刻は全9試行で同じだった。学習中は18試行のうち17回到達し、シード43の第2ラウンドの西出口だけが60で打ち切りだった。

今回の規模では、減点0.25を適用すると未学習でも全件に到達する。到達時間に再現性のある学習効果も確認できなかった。現時点で本評価用モデルは選定しない。まず開発用に、分担ルールだけで解けるケースと、途中で分担と加勢を切り替える価値があるケースを少数用意し、経路優先・割当と未学習モデルで差を観測できるか確かめる。

## 検証と再現

全チェックポイントを読み込み、各更新でactorとcriticのパラメータが変化したこと、最終保存モデルが2ラウンド後と一致することを確認した。開発18試行の全677ステップで、候補、送信ファイルの道路ID、2隊の受理コマンドを照合し、市民区画への初到達を状態ログから再集計した。本体テスト7件、Ruffチェック、差分チェックに合格した。[シード別の結果とチェックポイントのハッシュ](artifacts/rescue-mappo-learning-rounds.json)

```sh
for seed in 42 43 44; do
  out="$work_dir/rescue-seed-$seed"
  nix develop -c uv run --locked --python 3.13 env PYTHONPATH=benchmarks python docs/archive/research/tools/rescue_learning.py \
    "$work_dir/runtime" docs/archive/scenarios/rescue-learning-cases.json "$out" \
    --steps 60 --rounds 2 --seed "$seed" --save-rounds --skip-smoke
  for round in 0 1 2; do
    nix develop -c uv run --locked --python 3.13 env PYTHONPATH=benchmarks python docs/archive/research/tools/rescue_replay.py \
      "$work_dir/runtime" docs/archive/scenarios/rescue-learning-cases.json \
      "$out/eval-$round" "$out/round-$round.pt" \
      --selection penalized --duplicate-penalty 0.25
  done
done
```
