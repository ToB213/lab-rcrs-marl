# RCRS-MARL

RoboCup Rescue Simulationで土木隊の意思決定を学習するための基盤です。Phase 1では、標準テスト地図を使った土木隊2体の環境を実行できます。仕様全体は [docs/SPEC.md](docs/SPEC.md) を参照してください。

システム構成、1ステップのデータの流れ、ソースコードの配置は [システムアーキテクチャ](docs/ARCHITECTURE.md) を参照してください。

複数の地図で学習した土木隊の協調方策が、地図ごとの調整や再学習なしで未知地図の救助を支援できるかを調べます。環境を定量化し、方策の行動と救助成果との関係も分析します。現在は環境指標と行動ログを揃える開発段階です。[研究計画](docs/RESEARCH_PLAN.md) · [研究背景](docs/RESEARCH_BACKGROUND.md) · [本実験前の基盤整理](docs/EXPERIMENT_FOUNDATION.md) · [過去の実験・技術調査](docs/archive/README.md)

検証中に見つかったADF側の不具合と性能課題は [ADFの調査記録](docs/ADF_ISSUES.md) にまとめています。

Codexで作業を再開するには [作業指針](AGENTS.md) と [現在地](docs/PROJECT_STATUS.md) を参照してください。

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

準備スクリプトはビルド済みサーバーと生成済みADFサンプルをコピーし、サンプルのロックファイルから依存を解決します。 作業コピーの `SampleSearch` は、探索対象の建物を現在位置からの直線距離で選びます。移動・啓開にはADFの経路計画を使います。既存の作業領域やワーカーイメージに反映するには、新しく準備・ビルドしてください。準備後の実行には専用作業領域を指定します。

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

## コンテナによる2環境の検証

Dockerが利用できる開発機で、環境単位のポート分離を試せます。上記の手順で固定版サーバーとローカルの作業領域を用意した後、同じ入力からローカル用のイメージを作ります。

```sh
python scripts/build_container.py "$work_dir/rcrs" \
  reference/repositories/rcrs-sample-agent --tag rcrs-marl-worker:local
uv run --locked --python 3.13 python benchmarks/container_pilot.py \
  "$work_dir/runtime" "$work_dir/container-logs" --image rcrs-marl-worker:local
```

ホストは `ContainerEnv` の `reset`・`step`・`close` を使います。行動と観測は起動したコンテナの標準入出力で交換し、エピソードごとのログと行動ファイルは別々のディレクトリに保存します。ポート27931・27932はコンテナ内に閉じます。このイメージは参照地図とADFサンプルに由来するファイルを含むため、検証用にローカルで作成します。

### コンテナを維持した2環境のMAPPO検証

現行ソースからワーカーイメージを再構築します。学習プロセスはホストに置き、ワーカーはエピソード間で維持します。

```sh
python scripts/build_container.py "$work_dir/rcrs" \
  reference/repositories/rcrs-sample-agent --tag rcrs-marl-worker:learning
uv run --locked --python 3.13 python benchmarks/container_learning.py \
  "$work_dir/runtime" "$work_dir/container-learning-logs"
```

この実機検証はローカル版との一致確認、2環境のバッチ推論とMAPPO更新、強制停止した試行の除外と復旧を行います。同じ標準地図の2環境を対象にしています。通常の単一環境学習には上の学習・評価コマンドを使用します。

### Phase 3の並列学習と性能計測

```sh
python scripts/build_container.py "$work_dir/rcrs" \
  reference/repositories/rcrs-sample-agent --tag rcrs-marl-worker:phase3
uv run --locked --python 3.13 python -m rcrs_marl.experiment train \
  "$work_dir/runtime" "$work_dir/train-parallel" \
  --container-image rcrs-marl-worker:phase3 --workers 2 --episodes 8 --steps 12
uv run --locked --python 3.13 python benchmarks/parallel_scaling.py \
  "$work_dir/scaling" --image rcrs-marl-worker:phase3 --episodes 8 --steps 12
```

並列学習では同じ地図のワーカーを再利用し、各制御ステップで観測をまとめて推論します。途中で失敗した試行を更新から除外し、完走した試行でモデルを更新します。出力は単一環境学習と同じチェックポイント形式です。保存モデルの評価は通常のローカル評価コマンドを使います。性能計測はモデルを更新せず、初期化込みの速度、制御区間の速度、Dockerワーカー合計のCPU・メモリを記録します。

### 地図間評価

地図Aで学習した既存のチェックポイントを指定します。下記では、同じ固定版サーバーに付属するSakaeの地図を地図Bとし、リポジトリにある土木隊2体のシナリオを使います。

```sh
mkdir "$work_dir/sakae"
cp "$work_dir/rcrs/maps/sakae/map/map.gml" "$work_dir/sakae/map.gml"
cp configs/scenarios/sakae-two-police.xml "$work_dir/sakae/scenario.xml"
uv run --locked --python 3.13 python benchmarks/cross_map.py \
  "$work_dir/runtime" "$work_dir/sakae" /path/to/map-a-model.pt "$work_dir/cross-map" \
  --seed 1023 1024 1025 --steps 12 --action-timeout 20
```

`map_dir` は `map.gml` と `scenario.xml` のあるディレクトリです。地図を切り替えるときは地図ごとに新しい環境を作ります。評価はMAPPO・マスク付きランダム・最寄り道路Greedyを同じ地図とシードで走らせ、指標と入力のSHA-256を保存します。初めて試す地図は `--random-only` で動作確認できます。

### 距離特徴量の比較

標準地図で距離あり・なしのMAPPOを同じ条件で学習し、標準地図とSakaeで最寄り道路Greedyと比較します。直線距離に戻したADFサンプルを含む作業領域を、現行ソースで準備してください。

```sh
uv run --locked --python 3.13 python benchmarks/distance_ablation.py \
  "$work_dir/runtime" "$work_dir/sakae" "$work_dir/distance-ablation" \
  --train-seed 42 123 --eval-seed 1024 1025 --episodes 4 --steps 12
```

両MAPPOのActorは同じ幅です。距離なしでは追加列に0を入れ、距離ありでは現在位置から候補道路の中心までの直線距離を `log1p(距離[m] / 100)` で渡します。学習後にチェックポイントを再読み込みし、評価中は更新しません。最初の啓開がない試行は、最初の啓開時刻を `null` として記録します。

### 救急隊の到達を測る固定ケース

更新後のソースで作業領域を準備し、標準テスト地図と固定シナリオを組み合わせます。

```sh
mkdir "$work_dir/rescue"
cp "$work_dir/rcrs/maps/test/map/map.gml" "$work_dir/rescue/map.gml"
cp configs/scenarios/test-rescue-coordination.xml "$work_dir/rescue/scenario.xml"
uv run --locked --python 3.13 python benchmarks/rescue_coordination.py \
  "$work_dir/runtime" "$work_dir/rescue" "$work_dir/rescue-coordination.jsonl" \
  --seed 1023 --steps 40
```

経路優先度を共有する独立選択、固定分担、分担後の加勢、最寄り道路Greedyを比較します。道路網上の開通と、救急隊が市民と同じ区画に入った時刻を別々に記録します。指定道路に加え、カーネルが受理したコマンドと対象道路の残存修復コストを保存します。

救急隊の現在地から経路を更新する条件は、同じ固定ケースコマンドに
`--policies route-independent route-assigned nearest --steps 30` を追加して比較できます。
初期配置を切り替える場合は `test-rescue-coordination-offset.xml` または
`test-rescue-coordination-origin.xml` を地図ディレクトリの `scenario.xml` に使います。

### 救急隊の実到達を使う学習パイロット

作業領域と、初期配置・シード・学習／評価の区分を指定します。使用するのは標準テスト地図です。

```sh
uv run --locked --python 3.13 python benchmarks/rescue_suite.py \
  "$work_dir/runtime" configs/scenarios/rescue-learning-cases.json "$work_dir/rescue-baselines"
uv run --locked --python 3.13 python benchmarks/rescue_learning.py \
  "$work_dir/runtime" configs/scenarios/rescue-learning-cases.json "$work_dir/rescue-learning"
```

パイロットでは、救急隊の現在地から固定目標への経路上にある閉塞のうち、手前から最大3道路と待機を候補にします。初到達で共通報酬を加点して試行を終了します。保存したモデルは学習に使わなかったケースで再読み込みを確認します。

### 啓開・埋没救助・避難所搬送の比較

現行の準備スクリプトで作ったランタイムを使います。土木隊2隊の割当を比較し、固定方策の消防隊と救急隊が市民を救出・搬送するまでを記録します。

```sh
uv run --locked --python 3.13 python benchmarks/rescue_chain.py \
  "$work_dir/runtime" configs/scenarios/rescue-chain-development.json "$work_dir/rescue-chain"
```

出力先には次のファイルを保存します。`--map sakae` でSakae、`--split development` で開発用と指定できます。

- `resolved.json`。地図・シナリオ・シード・観測・方策などの有効設定、Gitコミットと作業ツリーの状態、生成入力のSHA-256。
- `trials.jsonl`。方策ごとの実行状態、エピソードID、生ログのパス、降車時刻と生存降車の有無。実行に失敗した場合は理由も保存する。
- `chain.jsonl`。各時刻の割当と救助工程。正常終了した試行をエピソードIDで `trials.jsonl` と結べる。

`--shared-road-state` を指定すると、消防隊と救急隊の経路探索に直前の世界状態の道路情報を共通で渡します。カーネルの受理コマンドは各エピソードの `kernel.log` で確認できます。

### MLflowへの取込

三職種ベンチマーク、`rescue_learning.py`、`rescue_replay.py` の共通出力を、作業領域のローカルMLflowへ登録できます。実行ディレクトリを `$run_output` に指定します。

```sh
nix develop -c uv run --locked --python 3.13 \
  --with mlflow-skinny==3.18.0 --with sqlalchemy --with alembic \
  python benchmarks/import_experiment.py "$run_output" "$work_dir/tracking"
```

実行単位のMLflow IDが返ります。子実行は `rcrs_episode_id` で検索でき、`trial.json` から結果と生ログの場所を確認できます。設定・集計・出力ディレクトリにあるチェックポイントは親実行に保存します。
