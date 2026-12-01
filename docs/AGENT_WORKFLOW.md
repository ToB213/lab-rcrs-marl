# Codexの作業ガイド

## 最初に読む

1. ルートの [AGENTS.md](../AGENTS.md) と [現在地](PROJECT_STATUS.md) を読む。Gitの状態と直近のコミットを確認し、既存の作業を把握する。
2. 現在の作業範囲は [現在地](PROJECT_STATUS.md)、実装の要件は [仕様書](SPEC.md)、現行実装は [アーキテクチャ](ARCHITECTURE.md) から確認する。
3. 基盤整理の作業では [実験基盤の整理](EXPERIMENT_FOUNDATION.md) を見る。過去の調査や比較結果が必要になった時点で [アーカイブ](archive/README.md) を参照する。

## 作業から検証まで

| 対象 | 最初に確認する場所 |
|---|---|
| RCRSの起動・同期・ADF連携 | `src/rcrs_marl/simulation/`、`integrations/rcrs-java/`、`scripts/prepare_phase1.py` |
| 配置・地図・手書き方策 | `configs/scenarios/`、`benchmarks/rescue_chain.py`、`benchmarks/rescue_route.py` |
| 学習・報酬・モデルの互換性 | `src/rcrs_marl/learning/`、`benchmarks/rescue_learning.py`、`benchmarks/rescue_replay.py` |
| ADF固有の障害 | [ADFの調査記録](ADF_ISSUES.md) |

- 依頼された範囲で完了条件を決め、調査、実装、必要な検証、ローカルコミットまで進める。短い検証のたびの報告は省き、途中共有は方向を変える発見や判断が必要な場合に絞る。
- 実験の前に、地図・シナリオ・災害シード・学習シード・上限・比較対象・観測条件を記録する。途中で条件を変えた場合は、別の実行として理由と結果を残す。実行障害と正常な打ち切りを区別する。
- 検証する条件は既存の最小ケースから始める。RCRS連携を変更した場合は、終了コードに加え、関係する状態遷移を時刻別ログで確認する。実機の準備と起動は [README](../README.md#環境の準備) に従う。
- 外部ツールは、実際に置き換える処理を決め、作業領域の短い実行で互換性と再現性を確認する。採用時は依存を固定し、導入理由と影響を記録する。

本体の検証コマンドはリポジトリルートから実行する。

```sh
nix develop -c ruff check src benchmarks scripts tests
nix develop -c uv run --locked --with pytest --python 3.13 python -m pytest -q tests
git diff --check
```

## 記録の置き場所

- 仕様や方針の変更は該当する正本を更新する。現在地と次の作業は [PROJECT_STATUS.md](PROJECT_STATUS.md) に集約する。
- 新しい調査は `docs/investigation/`、節目の実験と設計判断は `docs/reports/` に記録する。詳細な生ログ、環境、モデルは作業領域に置き、報告には試行ID、所在、必要なハッシュを残す。再現に必要な小さな集計や照合コードは報告から参照できる場所に置く。
- 報告の最小項目は「目的と対象」「何を固定し何を変えたか」「実行と検証結果」「根拠のログ」「未確認事項と次の作業」。別チャットで再開する場合も、この情報とコミットを参照して続行できるようにする。
