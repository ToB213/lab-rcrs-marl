# 救急隊の待機理由と学習前の比較

固定目標の救急隊が探索中に瓦礫ありと判断して除外した道路と、見つかった経路を、`RCRS_TRACE_AMBULANCE=1` のときだけ記録する。経路探索の条件、行動、報酬は従来どおり。開発用の西・南を使い、評価専用4ケースは実行していない。

## 待機と実移動の照合

| ケース | MAPPO・独立選択で経路から除外した道路 | MAPPO・分担強制で初めて経路を採用 |
|---|---|---|
| 西 | 256と278が全60ステップ。910が32ステップ | 時刻15に 271 → 256 → 912 → 940。時刻35に到達 |
| 南 | 初めの22ステップで269と279。その後の38ステップで269、274、971 | 時刻39に 266 → 279 → 971 → 899 → 959。時刻40に到達 |

表の時刻はカーネル時刻。独立選択では救急隊の探索が両ケースとも60ステップ連続で経路を見つけられず、全回が待機として受理された。分担強制で採用した経路には、独立選択で除外され続けた西の256と、南の終盤に除外された971が含まれた。除外一覧は探索中に遭遇した道路に限る。特定の瓦礫を単独で撤去する試行は行っておらず、個々の瓦礫が車両を物理的に通せなかったかは未確認。

6試行の全261制御ステップで、救急隊が記録した経路または待機がカーネルの受理内容と一致し、指示前の出発区画が前ステップの世界状態と一致した。独立選択・分担強制の再実行では、前回と候補、土木隊の選択と受理コマンド、救急隊の区画、到達時刻が一致した。道路266で移動が89回受理されても交通シミュレータが動けなかった[最寄りGreedyの試行](2026-11-30-ambulance-road-266.md)とは、コマンド上も挙動が異なる。

## 学習前との最小比較

学習済みモデルと同じ乱数シード42で初期化した未学習モデルを、同じ候補・減点0.25・60制御ステップで実行し、[学習済みの結果](2026-11-30-rescue-mappo-duplicate-penalty.md)と比較した。

| ケース | 未学習 | 学習済み |
|---|---:|---:|
| 西 | 35 | 33 |
| 南 | 37 | 37 |

数値は初到達の制御ステップ。両方とも2/2に到達し、南では土木隊の選択列も全ステップで一致した。西の2ステップ差は初期化1種類・配置1件の結果なので、学習の寄与を安定した効果としては確認できていない。次の比較は開発ケースで、同じ初期値の学習前と途中・学習後を複数の学習シードで追う。減点、報酬、候補、救急隊の経路探索は揃える。

## 再現

実行前に、準備済みの作業用ランタイムの `adf/rcrs_marl/simulation/adf_adapter.py` に本体のアダプターをコピーする。以下は準備済みランタイムを `$work_dir/runtime` に置いた場合。学習済みチェックポイントの作成手順は[道路266の調査報告](2026-11-30-ambulance-road-266.md)を参照。

```sh
nix develop -c env PYTHONPATH="$PWD/benchmarks" uv run --locked --python 3.13 python -c \
  'import sys, torch; from rescue_learning import RescueMAPPO; torch.set_num_threads(1); torch.manual_seed(42); torch.save({"model": RescueMAPPO().state_dict()}, sys.argv[1])' \
  "$work_dir/rescue-untrained-seed42.pt"

for mode in independent distinct; do
  nix develop -c env RCRS_TRACE_AMBULANCE=1 uv run --locked --python 3.13 \
    env PYTHONPATH=benchmarks python docs/archive/research/tools/rescue_replay.py "$work_dir/runtime" \
    docs/archive/scenarios/rescue-learning-cases.json "$work_dir/rescue-route-audit-$mode" \
    "$work_dir/rescue-learning-60/rescue-model.pt" --selection "$mode"
done
nix develop -c env RCRS_TRACE_AMBULANCE=1 uv run --locked --python 3.13 \
  env PYTHONPATH=benchmarks python docs/archive/research/tools/rescue_replay.py "$work_dir/runtime" \
  docs/archive/scenarios/rescue-learning-cases.json "$work_dir/rescue-route-audit-untrained" \
  "$work_dir/rescue-untrained-seed42.pt" --selection penalized --duplicate-penalty 0.25
```

各エピソードの `adf.out` に探索ログが出る。照合した記録は[時刻別ログ](artifacts/rescue-ambulance-route-audit.jsonl)に収録した。Nix環境で本体テスト7件とRuffに合格。
