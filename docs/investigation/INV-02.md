# INV-02 — ステップ進行と同期

2026-11-29、調査中。対象はSPEC §5.2、§11.1。

rcrs-server@565d6d4bf72e4acaed2a3bbacceb9ba29b26e635 の modules/kernel/src/kernel/Kernel.java:373–416 では、エージェントへの更新送信後に当該ステップのコマンドと状態差分を記録し、完了通知を発火する。更新送信には前ステップのコマンドが渡る。rcrs-core-python@582b22f2d0e6667f813d494a3b6110343e780c2c の src/rcrscore/agents/agent.py:49 では think が時刻と状態差分を引数に取る。

次は行動の締切と待ち合わせ条件を追跡し、複数エージェントの観測・送信行動・適用結果を時刻付きログで照合する。外部からの進行制御は未確認。

`maps/test/config/kernel.cfg:29–34` では `kernel.TimedCommandCollector` と1000 msを指定している。`modules/kernel/src/kernel/TimedCommandCollector.java:24–38` は期限まで待機した後、指定時刻のコマンドを各エージェントから集める。全員の応答を待つ同期はこの設定では保証されない。実行検証では、期限内の応答と欠落した応答を別々に観測する。
