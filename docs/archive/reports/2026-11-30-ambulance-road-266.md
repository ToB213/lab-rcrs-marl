# 道路266での救急隊停止

南の開発ケース（seed 1028、救急隊732423966、市民区画959）について、同じ初期配置で実行した3方策のカーネルログ、交通ログ、世界状態ログを照合した。最寄りGreedyでは、救急隊の座標が障害物の内部にあり、交通シミュレータが移動を無効化していた。

| 土木隊の方策 | 交通ログで障害物内部と判定された時刻 | 道路266を出た時刻 | 市民区画への到達 |
|---|---:|---:|---:|
| 最寄りGreedy | 2–123 | なし | なし |
| 経路優先・独立 | 2–30 | 51 | 52 |
| 経路優先・割当 | 2–27 | 35 | 36 |

表はカーネル時刻。準備運転3ステップを除くと到達は49・33制御ステップ。

- Greedyでは時刻35–123の全89回、救急隊が経路 `266 → 279 → 971 → 899 → 959` を指定した。交通ログに経路拒否はなく、世界状態の救急隊座標は時刻0–123を通じて `(110090, 41625)` のままだった。道路266の障害物5件の形状と残存修復コスト409は時刻6以降変化しなかった。
- 到達した2試行は、道路266を出た時刻にGreedyと同一の経路を使用した。割当では退出時にも道路266に修復コスト60が残っていた。障害物内部の判定が消えてから退出までには時間差もあり、出発道路の啓開に加えて経路上の状況が影響し得る。個々の障害物や周辺区画の効果を単独で変える実験はしていない。
- 参照元のRCRSサーバー（`565d6d4bf72e4acaed2a3bbacceb9ba29b26e635`）では `modules/traffic3/src/traffic3/objects/TrafficAgent.java` の `beginTimestep` が `insideBlockade` を呼び、内部にいる場合は `setMobile(false)` を実行する。`modules/traffic3/src/traffic3/simulator/TrafficSimulator.java` の `handleMove` は、経路先頭に含まれる現在区画を読み飛ばす。この停止を説明する経路送信の不具合は見つからなかったため、救急隊の実装は変更しなかった。

再現には[120制御ステップの実行手順](2026-11-30-rescue-horizon.md)を使用。出力先の各エピソードで `kernel.log` の `Filtered commands`（救急隊ID 732423966、AKMoveは4866）、`traffic.log` の `inside blockade`、`rescue.log.7z` の世界状態を確認する。世界状態の読み出しにはRCRSの `ZipLogReader#getWorldModel` を使用した。

## 60制御ステップでの学習確認

Nix開発環境で既存の学習パイロットを `--steps 60`、既定の2ラウンド、学習乱数シード42で実行した。学習3ケース×2ラウンドは全6試行で到達し、更新とチェックポイントの再読み込みを確認した。開発用比較2ケースはどちらも60制御ステップで未到達だった。スクリプトの出力では両ケースが `heldout_smoke` と表示されるが、今回実行したのは診断に使用済みの開発ケースで、評価専用4ケースは実行していない。

同じ開発2ケースで最寄りGreedyは1/2、経路優先の独立・割当は各2/2だった。今回の学習試行は各ケース1回の小規模確認なので、次は開発2ケースで土木隊の候補・選択・実際の啓開を経路優先と照合し、到達できなかった理由を絞る。

```sh
nix develop -c uv run --locked --python 3.13 env PYTHONPATH=benchmarks python docs/archive/research/tools/rescue_learning.py \
  "$work_dir/runtime" docs/archive/scenarios/rescue-learning-cases.json \
  "$work_dir/rescue-learning-60" --steps 60
```
