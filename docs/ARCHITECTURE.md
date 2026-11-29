# リポジトリ構成と責務

開発の要件と完了条件は [SPEC.md](SPEC.md) にある。この文書は現在の実装の配置と境界を示す。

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
