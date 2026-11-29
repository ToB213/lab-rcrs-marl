# INV-07 — PettingZoo Parallel API

調査中。PettingZoo@eec83ee0ab6c82645454936b4fd09fbda79b05b4 の `pettingzoo/utils/env.py:311–411` と `pettingzoo/test/parallel_test.py:31` を参照。

resetで観測とinfo、stepで観測・報酬・終了・打切り・infoをエージェントID別に返す。stateには全体状態、closeには所有プロセスの解放を対応付ける。エージェント単位のspacesを保持し、可変候補は設定上限までパディングしてマスクする案とする。自然終了と上限による打切りを区別し、通信欠落は別の障害として記録する。環境実装後にparallel_api_testと、seed・マスク・同期の検証を行う。
