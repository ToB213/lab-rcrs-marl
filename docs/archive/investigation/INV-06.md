# INV-06 — Goyal実装との比較

調査中。[固定版一覧](../../../reference/README.md) の2件を参照。Gym Integration の `PyRCRSClient/RCRS_gRPC_Client/PyClient_RCRS.py:17–47` は複数のローカルgRPC接続を使用する。MultiAgentDRL-RCRS の `rcrs-server-master/boot/MultiAgent.py:67–108` では reset が端末・固定パス・待機時間に依存し、step が2体分の入力を既存サーバーとADFへの呼び出しにまとめる。

プロセス境界と複数エージェントの入力集約を設計の比較に使う。固定パス、固定ポート、時刻合わせの待機、旧gym型の戻り値を移植しない。派生サーバーとのソース互換性と転用ライセンスは未確認。直接転用の判断は保留する。
