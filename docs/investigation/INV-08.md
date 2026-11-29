# INV-08 — MAPPO再利用範囲

調査中。on-policy@de66d7a4b23fac2513f56f96f73b3f5cb96695ac の `onpolicy/algorithms/r_mappo/r_mappo.py:8`、`algorithm/r_actor_critic.py:12,120`、`onpolicy/utils/shared_buffer.py:21,70–73` を参照。

学習更新とActor/Critic分離は参照できる。共有バッファの行動マスクは固定の act_space.n を軸とするため、そのままではSPECの候補単位の共通スコアリングを満たさない。候補入力・採点・マスクはプロジェクト側で設計する。全体状態はCritic入力へ対応付け、バッファと並列runnerは固定形状への変換と終了・打切りの整合が取れた場合に再利用候補とする。ライセンス、依存互換性、実際の学習は未検証。
