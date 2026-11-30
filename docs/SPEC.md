# RCRS-MARL システム仕様書

Version: 0.1.0  
Status: Draft

## 1. 目的

RoboCup Rescue Simulation（RCRS）上で、マルチエージェント強化学習（MARL）の学習・評価を実行するための基盤を開発する。

以下を実現する。

- RCRSと強化学習アルゴリズムの接続
- 複数エージェントの観測・行動・報酬の管理
- シミュレーションの同期実行
- エピソードの自動管理
- 複数環境での並列学習
- 異なる地図における学習済み方策の評価

## 2. 開発スコープ

### 2.1 対象

- RCRS Serverとの連携
- ADF Core Pythonとの連携
- MARL環境インターフェース
- シミュレーションプロセス管理
- 状態空間・行動空間・報酬関数の定義
- 学習・評価パイプライン
- 実験結果の記録

### 2.2 対象外

- シミュレーションエンジンの独自開発
- 経路探索や基本行動の独自実装
- 新規強化学習アルゴリズムの開発
- 独自GUIの開発
- 分散学習クラスタの構築

## 3. 技術構成

| コンポーネント | 採用技術 |
|---|---|
| シミュレータ | RCRS Server |
| エージェントフレームワーク | ADF Core Python |
| 開発言語 | Python |
| パッケージ管理 | uv |
| MARL環境インターフェース | PettingZoo Parallel API |
| 深層学習 | PyTorch |
| 初期学習アルゴリズム | MAPPO |
| グラフ処理 | NetworkX |
| 実験設定 | YAML |
| 学習ログ | TensorBoard |
| テスト | pytest |
| 静的解析 | Ruff / basedpyright |

RCRS ServerおよびADF Core Pythonは既存実装を利用する。原則として上流リポジトリへの変更を必要としない構成を目指す。

## 4. システムアーキテクチャ

システムは以下の5つのコンポーネントで構成する。

### 4.1 Trainer

強化学習アルゴリズムの実行を担当する。

- 方策ネットワークによる行動選択
- Rolloutデータの収集
- Actor・Criticの更新
- モデルの保存・読み込み

### 4.2 Environment

MARL環境としてのインターフェースを提供する。

- 環境の初期化
- 観測情報の生成
- 行動の受け付け
- 報酬の計算
- エピソード終了判定
- Action Maskの生成

### 4.3 Simulation Runtime

シミュレーションの実行を管理する。

- RCRS Serverの起動・停止
- エージェントの起動・停止
- シミュレーションステップの同期
- エピソードのリセット
- 異常終了・タイムアウトの検出
- 並列環境の管理

### 4.4 Agent Adapter

ADF Core Pythonと学習環境を接続する。

- エージェントの観測情報の取得
- 学習モデルが選択したタスクの受け渡し
- タスク実行状態の管理
- 行動結果の取得

経路探索、移動、道路啓開などの具体的な行動はADF側のモジュールに委譲する。

### 4.5 RCRS Server

既存のRCRS Serverを利用し、環境状態の更新およびエージェントとの通信を担当する。

## 5. 環境インターフェース

PettingZoo Parallel APIに準拠する。

### 5.1 reset

新しいエピソードを開始する。

```python
observations, infos = env.reset(
    seed=seed,
    options=options,
)
```

処理内容：

1. 既存のシミュレーションを終了する。
2. 地図およびシナリオを設定する。
3. RCRS Serverを起動する。
4. エージェントを接続する。
5. 初期観測を取得する。
6. エピソード管理情報を初期化する。

### 5.2 step

全学習対象エージェントの行動を受け取り、環境を1ステップ進める。

```python
observations, rewards, terminations, truncations, infos = (
    env.step(actions)
)
```

処理内容：

1. 全エージェントの行動を受け取る。
2. 行動の妥当性を検証する。
3. 各エージェントに行動を通知する。
4. シミュレーションを進行させる。
5. 更新後の環境状態を取得する。
6. 観測・報酬・終了状態を返す。

### 5.3 state

Centralized Criticが利用する環境全体の状態を返す。

```python
state = env.state()
```

エージェント個別の観測情報と、学習用のグローバル状態は区別する。

### 5.4 close

関連するシミュレーションプロセスおよび通信リソースを解放する。

## 6. エージェント設計

### 6.1 学習対象

初期実装ではPolice Force（土木隊）のみを学習対象とする。

| エージェント | 制御方式 |
|---|---|
| Police Force | 強化学習 |
| Fire Brigade | 既存ルールベース |
| Ambulance Team | 既存ルールベース |

初期の動作検証では、土木隊のみを配置した簡略化シナリオも使用する。

### 6.2 意思決定

強化学習モデルは高レベルのタスク選択のみを担当する。

```text
Observation
    ↓
Policy Network
    ↓
Target Selection
    ↓
ADF Action Module
    ↓
RCRS Server
```

### 6.3 タスク実行状態

エージェントは以下の実行状態を持つ。

| 状態 | 説明 |
|---|---|
| IDLE | 新規タスクを選択可能 |
| MOVING | タスク対象へ移動中 |
| EXECUTING | タスクを実行中 |
| UNAVAILABLE | 行動不能 |

タスク実行中は、原則として現在のタスクを継続する。

初期実装では、Action Maskによって不要なタスク変更を制限する。

## 7. 観測空間

観測情報は以下の要素から構成する。

### 7.1 Agent Features

- 現在位置
- HP
- タスク実行状態
- 現在のタスク
- 行動可能状態

### 7.2 Task Features

- タスク種別
- 対象道路の位置
- 対象までの距離
- 道路の閉塞状態
- 推定啓開コスト
- タスクの実行可能性

### 7.3 Team Features

- 他エージェントの位置
- 他エージェントの実行状態
- 他エージェントの担当タスク

### 7.4 Environment Features

- 道路ネットワークの接続関係
- 道路の通行可能状態

初期実装では完全観測を前提とする。

部分観測への拡張を考慮し、各エージェントの観測と環境全体の状態を独立して管理する。

取得できない情報は未知状態として扱い、既知の値と区別する。

## 8. 行動空間

土木隊の行動は以下のいずれかとする。

- 道路啓開タスクの選択
- 現在のタスクの継続
- 待機

道路啓開タスクは対象道路によって識別する。

### 8.1 地図非依存性

地図固有の道路IDをニューラルネットワークの固定出力に直接対応させない。

各タスク候補を共通の特徴量で表現し、共有ネットワークによって候補ごとのスコアを計算する。

```text
Task Features
    ↓
Shared Scoring Network
    ↓
Candidate Scores
    ↓
Masked Softmax
    ↓
Selected Task
```

道路IDは、選択されたタスクをADF側に通知するための識別子として使用する。

### 8.2 Action Mask

以下の行動を必要に応じて無効化する。

- 完了済みタスク
- 実行不能なタスク
- 存在しないタスク
- タスク実行中の不必要な再選択

候補数の異なる環境はPaddingとMaskによってバッチ処理する。

Padding上限は実行設定で管理し、方策ネットワークの学習済みパラメータを地図の候補数に依存させない。

## 9. 報酬関数

報酬関数は交換可能なモジュールとして実装する。

初期実装では全土木隊が共通のチーム報酬を使用する。

基本報酬：

- 道路啓開の完了に対する正の報酬
- 啓開による通行可能性の改善に対する正の報酬
- 経過時間に対する負の報酬

同一タスクの完了報酬を重複して計上しない。

救助成果や消防隊・救急隊の活動への貢献を評価する報酬は、基本的な学習の成立を確認した後に追加する。

具体的な報酬係数は実験設定として管理する。

## 10. 学習方式

初期アルゴリズムとしてMAPPOを採用する。

### 10.1 Actor

- 同種エージェント間でパラメータを共有する。
- 各エージェントの観測を入力とする。
- タスク候補ごとの行動確率を出力する。
- Action Maskを適用する。

### 10.2 Critic

- 環境全体の状態を入力とする。
- 状態価値を推定する。
- 学習時のみ使用する。

### 10.3 実行方式

Centralized Training with Decentralized Execution（CTDE）を採用する。

学習時にはグローバル状態を利用するが、評価時のActorは定義されたエージェント観測のみを利用する。

初期の完全観測設定では、Actorも環境全体の情報を利用できるものとする。

### 10.4 モデル構造

初期実装ではMLPと集合情報の集約処理を利用する。

GNN、Attention、RNNなどの導入は初期実装の必須要件としない。

## 11. シミュレーション管理

### 11.1 ステップ同期

同一シミュレーションステップに属する全学習対象エージェントの観測と行動を対応付ける。

異なるステップの観測・行動を混在させない。

各データには以下の識別情報を付与する。

- Environment ID
- Episode ID
- Step ID
- Agent ID

同期方式はRCRS ServerおよびADF Core Pythonの実装調査後に確定する。

### 11.2 エピソード終了

以下を区別する。

- Termination：定義されたタスク終了条件を満たした場合
- Truncation：最大ステップ数に到達した場合

プロセス異常終了や通信障害による不完全なRolloutは、正常な学習データと区別する。

### 11.3 並列実行

複数の独立したRCRS環境を並列実行する。

各環境は独立した以下のリソースを持つ。

- RCRS Serverプロセス
- エージェント実行環境
- 通信ポート
- 地図・シナリオ設定
- 乱数シード
- ログ出力先

Trainerは各環境からRolloutを収集する。

初期実装では単一マシン上のマルチプロセス実行を対象とする。

### 11.4 障害処理

以下の異常を検出する。

- サーバー起動失敗
- エージェント接続失敗
- 通信タイムアウト
- ステップ同期失敗
- プロセス異常終了

異常発生時には関連プロセスを停止し、原因を記録する。

## 12. 実験管理

### 12.1 実験設定

以下を外部設定ファイルで管理する。

- 地図
- シナリオ
- エージェント構成
- 最大シミュレーションステップ数
- 並列環境数
- 乱数シード
- 観測設定
- 報酬設定
- モデル設定
- 学習ハイパーパラメータ

### 12.2 記録項目

| 分類 | 記録項目 |
|---|---|
| 学習 | 累積報酬、Actor Loss、Critic Loss、Entropy |
| タスク | 完了数、完了率、完了時間 |
| 環境 | 地図、シナリオ、乱数シード |
| 性能 | Steps/sec、エピソード実行時間、リセット時間 |
| リソース | CPU使用量、メモリ使用量、GPU使用量 |
| 障害 | タイムアウト数、異常終了数 |

### 12.3 再現性

各実験について、使用した設定、モデル、乱数シード、ソースコードのバージョンを保存する。

環境の決定性は保証せず、複数シードによる評価を可能にする。

## 13. 評価機能

学習処理と評価処理を分離する。

評価時にはモデルのパラメータを更新しない。

以下の評価方式を提供する。

| 方式 | 説明 |
|---|---|
| Heuristic | 既存ルールベース戦略 |
| Random | 有効なタスクからランダムに選択 |
| In-domain | 学習に使用した地図で評価 |
| Cross-map | 学習に使用していない地図で評価 |

Cross-map評価では、学習済みモデルを再学習せずに利用できることを要件とする。

地図の構造的類似性の定義および汎化性能の分析方法は、本基盤とは独立した研究上の実験設計として扱う。

## 14. ディレクトリ構成

```text
rcrs-marl/
├── src/
│   └── rcrs_marl/
│       ├── env/
│       ├── runtime/
│       ├── agents/
│       ├── observation/
│       ├── action/
│       ├── reward/
│       ├── models/
│       ├── training/
│       ├── evaluation/
│       └── metrics/
├── configs/
├── scripts/
├── benchmarks/
├── tests/
├── docs/
├── pyproject.toml
└── README.md
```

## 15. 開発ロードマップ

### Phase 0 — Integration Investigation

- RCRS Serverの実行制御の確認
- ADF Core Pythonのライフサイクルの確認
- タスク選択モジュールの確認
- 状態取得方法の確認
- ステップ同期方式の確定

完了条件：外部プログラムからタスクを指定し、実行結果を取得できる。

### Phase 1 — Environment MVP

- Agent Adapter
- Simulation Runtime
- reset / step / close
- 複数エージェントの同期
- Random Policyによる動作確認

完了条件：手動操作なしで100エピソードを連続実行できる。

### Phase 2 — MARL Integration

- 観測・行動空間
- Action Mask
- 報酬関数
- MAPPOとの接続
- 学習ログ・モデル保存

完了条件：小規模環境でMAPPOの学習と保存済みモデルによる評価が実行できる。

### Phase 3 — Parallel Execution

- 複数環境の並列実行
- プロセス管理
- バッチ推論
- 性能計測

完了条件：1・2・4・8並列環境のスループットとリソース使用量を比較できる。

### Phase 4 — Cross-map Evaluation

- 地図非依存の観測・行動表現
- 可変長タスク候補の処理
- 未学習地図へのモデル適用
- ベースラインとの比較

完了条件：地図Aで学習したモデルを、再学習なしで地図Bに適用し、評価結果を取得できる。

Phase 4以降の研究上の検証は [土木隊の協調・他隊支援の研究計画](RESEARCH_PLAN.md) を参照する。

## 16. 未確定事項

以下はPhase 0以降の技術検証によって確定する。

- RCRS Serverのステップ進行制御方法
- ADF Core Pythonとの具体的な接続方式
- グローバル状態の取得方法
- サーバー側の変更の必要性
- MAPPO既存実装の再利用範囲
- 観測特徴量の詳細と正規化方法
- 報酬関数の具体的な定義
- 実用的な並列環境数
- 学習に必要な環境ステップ数

## 17. 参考資料

- RCRS Server  
  https://github.com/roborescue/rcrs-server

- ADF Core Python  
  https://github.com/adf-python/adf-core-python

- Goyal, A. (2020). Multi-Agent Deep Reinforcement Learning for RoboCup Rescue Simulator. University of Texas at Austin.

- RCRS-Gym Integration  
  https://github.com/animeshgoyal9/RoboCup_Rescue_Simulator_Gym_Integration

- PettingZoo  
  https://pettingzoo.farama.org/

- MAPPO Reference Implementation  
  https://github.com/marlbenchmark/on-policy
