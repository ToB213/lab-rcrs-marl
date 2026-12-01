# INV-12 開発シナリオの開始条件を実機確認

標準地図4配置とSakae 2配置を、待機・経路優先で各1回、準備運転後3制御ステップ実行した。12試行はすべて正常終了した。配置内の2方策で、時刻3の消防・救急・市民の区画、埋没度、HP、道路の瓦礫数と修復コストの記録が一致した。全配置で瓦礫を無視した3経路が存在し、市民は生存かつ埋没した状態で開始した。[試行IDと初期状態](artifacts/rescue-scenario-starts.json)

| 地図・配置 | 消防進入 | 救急進入 | 搬送 | 搬送距離 |
|---|---:|---:|---:|---:|
| 標準・971 → 避難所960 | 1 | 1 | 4 | 52.04 m |
| 標準・971 → 避難所248 | 1 | 1 | 6 | 80.03 m |
| 標準・266 → 避難所960 | 3 | 3 | 4 | 52.04 m |
| 標準・266 → 避難所248 | 3 | 3 | 6 | 80.03 m |
| Sakae・組1／迂回少 | 2 | 4 | 3 | 97.54 m |
| Sakae・組3／迂回少 | 3 | 3 | 9 | 348.36 m |

進入と搬送は、初期の瓦礫状態で区間をつなぐために通過する閉塞道路の最小本数。出発区画自身の閉塞は別指標。搬送距離は瓦礫なしの区画重心間の最短距離。[指標の定義](INV-11.md)

標準地図では同じ市民、土木隊配置、災害シードで、消防・救急の設定上の出発区画と避難所を交差させ、4条件を作れた。避難所の変更で搬送距離も28 m伸びるため、この比較で距離と閉塞の効果は分離できない。Sakaeの2配置では消防と救急の負荷が必ずしも同じ順序にならず、進入負荷を1つの低・高にまとめる判定は保留する。Sakaeの残りの組と地図をまたぐ負荷の共通範囲は未検証。

## 再現

```sh
nix develop -c uv run --locked --python 3.13 python benchmarks/rescue_chain.py \
  "$runtime" configs/scenarios/rescue-chain-development-refuge248.json "$case_output" \
  --steps 3 --action-timeout 20 --policies wait route --split development --shared-road-state
nix develop -c uv run --locked --python 3.13 python scripts/check_rescue_starts.py "$case_output"
```

標準地図の残り3件は設定ファイルを差し替える。Sakaeは [既存の配置一覧](../../configs/scenarios/rescue-chain-sakae-sweep.json) の該当項目を個別のJSONに保存し、`--map sakae` を追加する。新規2配置は開始条件の検証のみ。次は新規配置を通常の制御時間で実行し、実際の退出・到達・搬送を測る。最終評価の地図や条件範囲は未確定。
