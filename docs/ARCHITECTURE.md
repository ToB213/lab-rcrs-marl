# RCRS-MARL システムアーキテクチャ

開発の要件と完了条件は [SPEC.md](SPEC.md) にある。この文書は現在の実装の配置と境界を示す。

## 実行時の構成

現状は1つのRCRS環境を1つの実験プロセスから制御する。Pythonの実験プロセスが、JavaのRCRSとPythonのADFを子プロセスとして起動する。

```mermaid
flowchart LR
    subgraph Python["実験プロセス"]
        Run["学習・評価 CLI"]
        RL["共有 Actor / 中央 Critic"]
        Task["道路タスク・マスク・チーム報酬"]
        Env["RCRSEnv / PettingZoo"]
        Run --> RL
        RL <-->|方策入力と行動| Task
        Task <-->|道路指定と全体状態| Env
    end
    subgraph ADF["ADF プロセス"]
        Agent["土木隊2体 / ADF アダプター"]
    end
    subgraph Java["RCRS プロセス"]
        Kernel["カーネル・シミュレータ"]
        Collector["期限付き行動収集"]
        Viewer["全体状態ビューア"]
        Kernel <-->|対象時刻の行動| Collector
        Kernel -->|適用後の差分| Viewer
    end
    Env -->|時刻別の行動ファイル| Agent
    Kernel -->|エージェント知覚 TCP| Agent
    Agent -->|移動・啓開・休止 TCP| Kernel
    Viewer -->|全体状態と受理済みID| Env
    Run -->|保存| Artifacts["モデル・指標・TensorBoard"]
```

## エピソードと時刻の境界

1. **準備と初期化**。準備スクリプトが固定版RCRSとADFの作業コピーを作る。`reset` はエピソード用ディレクトリと連続した2ポートを確保し、カーネルとADFを起動する。土木隊2体の接続承認と準備運転3ステップ後の全体状態を確認して初期観測を返す。
2. **行動の受け渡し**。時刻 `n-1` の適用後状態から、道路タスク層が各隊の候補とマスクを作る。方策が選んだ道路、継続、待機を `RCRSEnv.step` が時刻 `n` のファイルとして一括で公開する。ADFは同じ時刻の入力を読み、既存の行動モジュールで移動・啓開・休止を実行する。
3. **同期と結果**。RCRSは対象時刻の土木隊の行動を期限付きで収集する。ビューアが時刻 `n` の適用後状態と受理された土木隊IDを出力し、環境が時刻と両IDを照合する。ADF側が次に受け取るエージェント知覚は時刻 `n+1`。学習側は適用前後の全体状態からチーム報酬を計算する。
4. **終了と障害**。規定ステップ数で打ち切る。行動の期限切れ、未受理、プロセス終了などの異常は `EpisodeFailure` として通知し、起動した子プロセスを回収する。学習側は完走したエピソードだけを更新に使う。`close` は実行中の子プロセスを停止する。

Actorは道路候補を共通のネットワークで採点し、2体でパラメータを共有する。中央Criticは両隊の位置と道路状態を学習時に使い、評価時の選択はActorが担当する。報酬の係数と現在の観測範囲は [Phase 2の報告](reports/2026-11-29-phase-2-mappo.md) を参照。複数環境の並列実行と地図間評価の完了条件は [仕様書のロードマップ](SPEC.md#15-開発ロードマップ) にある。

## ソースコードの配置

| 場所 | 責務 |
|---|---|
| `src/rcrs_marl/simulation/` | PettingZoo環境のライフサイクル、エピソードごとの同期と観測取得、ADFのタスク受け渡し |
| `src/rcrs_marl/learning/road_task.py` | 道路タスクの特徴量、行動マスク、報酬 |
| `src/rcrs_marl/learning/mappo.py` | Actor・Critic、ロールアウト、GAEとPPO更新 |
| `src/rcrs_marl/learning/experiment.py` | 学習・評価の実行、チェックポイントと指標の保存 |
| `integrations/rcrs-java/` | RCRSに組み込む行動コレクターと全体状態ビューア |
| `scripts/` | 固定版RCRSとADFの専用作業領域の準備 |
| `benchmarks/`、`tests/` | 実機での環境・障害検証と、特徴量・マスク・報酬の単体テスト |
| `docs/investigation/`、`docs/reports/` | 調査根拠、設計判断、実験結果と再現手順 |
| `reference/` | 外部資料の目録とローカル保管場所。読み取り専用 |

実験の入口は `python -m rcrs_marl.experiment`。環境は `rcrs_marl.environment.RCRSEnv` から利用する。学習コードは環境のAPIを通じてRCRSを操作する。別プロセスのADFに渡すプロジェクト側のコードはアダプターとその設定用入口だけで、PyTorchは実験側で使う。

実行時のJAR、ADF作業コピー、エピソードログ、モデルはリポジトリ外の作業領域へ置く。Javaの拡張は同領域でビルドする。Python wheelにはPythonパッケージが入り、環境の起動には別途READMEの準備手順が必要。

## 公開を検討する際の確認事項

本プロジェクト自身のライセンス選定と、Java拡張・ADF連携を含む依存元の利用条件と表示義務の確認が必要。参照資料、地図、生成済みサンプル、モデル、ログを公開物に含めるかはそれぞれ出典と配布条件を確認して判断する。参照コードの固定版は [参照資料一覧](../reference/README.md) に記録している。

初回公開前にはGit履歴と配布ファイルの対象を点検し、固定版の取得から環境を再構築できることを別環境で確認する。現在の準備はローカルの参照資料に基づく。
