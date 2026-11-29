# RCRS-MARL

RoboCup Rescue Simulationで土木隊の意思決定を学習するための基盤です。Phase 1では、標準テスト地図を使った土木隊2体の環境を実行できます。仕様全体は [docs/SPEC.md](docs/SPEC.md) を参照してください。

システム構成、1ステップのデータの流れ、ソースコードの配置は [システムアーキテクチャ](docs/ARCHITECTURE.md) を参照してください。

## 環境の準備

`nix develop` を実行します。以下のコマンドはリポジトリのルートから実行してください。Java側とADF側は専用作業領域に構築します。

```sh
work_dir="$(mktemp -d)"
mkdir "$work_dir/rcrs"
git -C reference/repositories/rcrs-server archive 565d6d4bf72e4acaed2a3bbacceb9ba29b26e635 \
  | tar -x -C "$work_dir/rcrs"
(cd "$work_dir/rcrs" && ./gradlew completeBuild)
python scripts/prepare_phase1.py \
  "$work_dir/rcrs" reference/repositories/rcrs-sample-agent "$work_dir/runtime"
```

準備スクリプトはビルド済みサーバーと生成済みADFサンプルをコピーし、サンプルのロックファイルから依存を解決します。準備後の実行には専用作業領域を指定します。

## 実行

```sh
uv run --locked --python 3.13 python benchmarks/random_episodes.py "$work_dir/runtime" \
  --episodes 100 --steps 5 --policy-seed 20261129
uv run --locked --python 3.13 python benchmarks/check_environment.py "$work_dir/runtime"
```

ランダム方策は各土木隊の道路候補から独立に選びます。1エピソードは準備の3ステップと外部制御の5ステップです。道路候補の順序はエンティティID順で、`road_ids` から参照できます。観測は土木隊2体の位置と全候補道路の障害物数です。値 `-1` は未定義を表します。報酬はMVP用の0固定です。

`reset` は新しいカーネルとADFを起動します。`step` は同じ時刻の両方の行動を受理したことを確認し、ビューアの適用後状態を返します。エピソードの上限は打ち切りとして返されます。タイムアウト、片方の行動欠落、プロセス異常は `EpisodeFailure` として報告し、当該エピソードのプロセスを停止します。呼び出し側はこの試行を学習データから除外してください。カーネルとADFのログは実行ID別に `runtime/episodes/` へ保存します。

## Phase 2の学習・評価

上記の手順で、最新版のビューアとADFアダプターを含む専用作業領域を新規に準備します。学習用のActorは道路候補ごとに共有ネットワークで採点します。道路の選択、前回の道路タスクの継続、待機を扱い、障害物が確認できない道路や継続できないタスクをマスクします。中央Criticは土木隊2体の位置と全候補道路の状態を使います。

```sh
uv run --locked --python 3.13 python -m rcrs_marl.experiment train \
  "$work_dir/runtime" "$work_dir/train" --episodes 8 --steps 12 --seed 42
uv run --locked --python 3.13 python -m rcrs_marl.experiment evaluate \
  "$work_dir/runtime" "$work_dir/eval" --episodes 4 --steps 12 --seed 42 \
  --checkpoint "$work_dir/train/model.pt"
```

学習はCPUで実行し、チェックポイント、JSONL指標、TensorBoardログを出力します。評価はモデルを読み込み、同じ地図・シミュレーションseedで貪欲方策とマスク付きランダム方策を比較します。

チーム報酬は、初回啓開1件につき1、両端が既知で新たに開いた道路間の接続1件につき0.25、経過1ステップにつき−0.01です。接続の開通は両端道路の障害物数が0であることを使った近似です。重みは `--clearance`・`--connectivity`・`--time-cost` で変更でき、評価にはチェックポイントの重みを使います。
