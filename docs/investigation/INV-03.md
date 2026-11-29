# INV-03 — ADFエージェントのライフサイクル

2026-11-29、調査中。対象はSPEC §4.4、§6.2。

adf-core-python@a2972bcfd3255c19c905de796ef79c96cf09f2ff の src/adf_core_python/core/agent/platoon/platoon.py:49 に post_connect、:121–137 に think がある。think は tactics に判断を委譲し、行動がありエージェントIDが確定していれば、現在時刻を使ってコマンドに変換し送信する。

次は接続から think までの呼出経路と土木隊の tactics を追跡し、外部タスクを渡す候補箇所を特定する。実際の差し替えと実行結果の取得は未確認。

## 完了判定時の追記

動的な入力、期限付き行動収集、正常終了、ライブ全体状態の照合は[完了判定](../reports/2026-11-29-phase-0-decision.md)に記録した。本文の未検証箇所は記載時点の状況。
