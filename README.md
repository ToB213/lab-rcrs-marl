# RCRS-MARL

RoboCup Rescue Simulationで土木隊の意思決定を学習するための基盤です。Phase 1では、標準テスト地図を使った土木隊2体の環境を実行できます。仕様全体は [docs/SPEC.md](docs/SPEC.md) を参照してください。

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
