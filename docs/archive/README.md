# 研究案・予備実験のアーカイブ

本体の技術基盤を再利用できるよう、過去の研究案、シナリオ、結果をここにまとめた。整理直前のリポジトリはコミット `5bb7404` で再現できる。[現在地](../PROJECT_STATUS.md) · [現行の実験基盤](../EXPERIMENT_FOUNDATION.md)

| 保管場所 | 内容 |
|---|---|
| [研究計画](research/RESEARCH_PLAN.md) · [研究背景](research/RESEARCH_BACKGROUND.md) · [シナリオ設計](research/SCENARIO_DESIGN.md) | 当時の研究設計とサーベイ |
| [当時の現在地](research/PROJECT_STATUS_SNAPSHOT.md) · [基盤整備の記録](research/EXPERIMENT_FOUNDATION_SNAPSHOT.md) | 整理直前の前提、進捗、作業順序 |
| [近年の調査・予備実験](research/investigation/) · [その集計](research/investigation/artifacts/) | INV-09〜20。地図棚卸し、運用条件、比較実験、試行ID |
| [シナリオ設定](scenarios/) · [実験固有の実行コード](research/tools/) | 再現用の配置・シード・方策比較 |
| [技術調査](investigation/README.md) · [実験報告](reports/) · [成果物](reports/artifacts/) | 技術Phase 0〜4、先行パイロットと分析コード |

技術基盤の動作確認に使う2例は [configs/scenarios/](../../configs/scenarios/) にある。距離特徴量と救急到達を評価した旧スクリプトの入口は [旧パイロットの再現手順](research/LEGACY_PILOTS.md) にまとめた。外部資料の管理は [参照資料一覧](../../reference/README.md) を参照する。

## Git外に保存した実行データ

過去の試行記録が元の絶対パスで生ログを参照するため、ローカルの大容量データは実行時の場所で保管する。この表のパスは、当時のCodex作業領域の `work/` からの相対パス。

| 探すデータ | 作業領域での場所 |
|---|---|
| 三職種の生ログ | `coordination-help-runtime/episodes/<run ID>/`。報告の試行IDから参照 |
| 最新の一括比較 | `allocation-batch.o4NZUi/` |
| MAPPOのモデルと再評価 | `chain-mappo.FYTpYh/` |
| ランダム基準とSakaeの介入 | `route-random.fNq2TG/`、`sakae-support.0g9ILa/`、`sakae-prefix.IuaFTT/` |
| ローカルのMLflow記録 | `foundation-tracking-final/` など。試行の解決済み設定と出力ディレクトリに対応 |

作業領域全体の保管先はGit履歴とは別に管理する。ローカルデータを別の場所に移す場合は、試行記録の `episode_dir` とチェックポイントのパスも対応づける。
