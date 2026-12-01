# 過去の実験・技術調査のアーカイブ

本実験の基盤整理に入るまでの技術調査と予備実験を収録する。現時点の研究方針と手順は [研究計画](../RESEARCH_PLAN.md) と [実験基盤の整理](../EXPERIMENT_FOUNDATION.md) を参照する。

| 保管場所 | 内容 |
|---|---|
| [技術調査](investigation/README.md) | Phase 0の調査項目、再現用コード、観測ログ |
| [実験報告](reports/) | 技術Phase 0〜4、学習パイロット、三職種の救助・搬送比較 |
| [実験成果物](reports/artifacts/) | 時刻別の集計、チェックポイントのハッシュ、照合コード、実験用の差分 |

主要な入口は [Phase 4の地図間適用](reports/2026-11-30-phase-4-cross-map.md)、[MAPPOの学習パイロット](reports/2026-11-30-rescue-mappo-learning-rounds.md)、[Sakaeの300ステップ比較](reports/2026-12-01-rescue-chain-sakae-300.md)。報告本文には当時の判定と条件を保存している。

再実行に使うシナリオ定義は [configs/scenarios/](../../configs/scenarios/) にある。外部参照資料の所在は [参照資料一覧](../../reference/README.md) に記載する。

Git外の生ログ・モデルは実験時の作業領域にある。救助比較の生ログは主にランタイムの `episodes/<run ID>/`、モデルは各学習実行の出力ディレクトリにある。アーカイブの集計や各報告に記載した実行ID・ハッシュから対応づける。
