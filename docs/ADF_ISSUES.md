# ADF Core Pythonの不具合・性能課題

RCRS-MARLの検証中に見つかった事項を、別途ADF側で対処する際の引き継ぎとして記録する。以下の再現と計測は、ADF Core Pythonの固定コミット `a2972bcfd3255c19c905de796ef79c96cf09f2ff` を対象とする。

| 項目 | 確認結果 | RCRS-MARLでの扱い |
|---|---|---|
| 瓦礫の頂点で啓開方向の計算がゼロ除算になる | 実機で再現した不具合 | 座標が一致する場合に瓦礫ID指定へ切り替える |
| 建物候補ごとにA*を繰り返す | 実機で計測した性能課題 | 作業用サンプルの建物候補選択に直線距離を使う |

## 瓦礫の頂点でのゼロ除算

- **再現条件**。Sakae、seed 1023、[遠距離の開発ケース](archive/scenarios/rescue-sakae-development.json)を使用する。本体の `VertexSafeClear` を無効にしてADF既定の啓開処理を使うと、最寄りGreedyと経路優先・分担のみの両方で、カーネル時刻9に土木隊609445223の行動が欠落した。 `adf.out` に `ZeroDivisionError: float division by zero`、`kernel.out` に `RCRS_DEADLINE step=9 missing=[609445223]` が出る。
- **発生箇所**。ADFの `default_extend_action_clear.py` にある `DefaultExtendActionClear._get_area_clear_action` が、隊と同じ座標にある瓦礫の頂点への方向を `_scale_clear` で正規化する。方向ベクトルの長さがゼロになる。
- **本体側の回避策**。`VertexSafeClear` は例外時に隊と同じ座標の頂点がある瓦礫を探し、該当する場合に `AKClear` を返す。修正後の最寄りGreedyでは時刻9に瓦礫993657002への啓開コマンドが受理された。上流対応時には、頂点と同じ座標でも有効なコマンドを返すことと、通常の方向付き啓開が維持されることを回帰確認する。[回避策の実装](../src/rcrs_marl/simulation/adf_adapter.py) · [実験報告と再現手順](archive/reports/2026-11-30-rescue-sakae-near-far.md)

## 建物候補ごとのA*による処理時間増加

- **再現条件と計測**。Sakae、seed 1023、土木隊2隊の準備運転で計6件を計測した。固定版の既定構成では `SampleSearch` が建物候補ごとに `get_distance` を呼び、候補270件または353件と同数のA*が実行された。候補選択だけで1.77〜4.19秒かかり、3秒の行動収集期限を超える例があった。
- **本体側の回避策**。準備スクリプトで作るADFサンプルの作業コピーでは、建物候補の比較を直線距離に戻した。候補選択後の移動・啓開に使う経路計画は維持している。
- **上流対応時の手掛かり**。同じグラフと辺コストを使った単一探索の試作では、計測6件すべてで選択結果が一致し、候補選択は0.15〜1.87ミリ秒だった。上流で経路距離による選択を維持する場合は、到達不能、同距離の候補、カスタムプランナーでも既存の選択の意味が保たれるかを確認する。[詳細報告と再現手順](archive/reports/2026-11-30-adf-search-performance.md) · [計測データ](archive/reports/artifacts/adf-search/sakae-seed-1023.jsonl)

## 関連する調査

道路266の救急隊停止は、RCRSの交通シミュレータが瓦礫内部にいる隊を移動不可とした挙動だった。[道路266の調査](archive/reports/2026-11-30-ambulance-road-266.md)

標準地図の市民959・避難所960・シード1029でも、道路266で退出停止を観察した。経路優先は道路266に繰り返し割り当て、カーネル時刻29・53・103・203では両土木隊が同一座標への `AKMove` を送った。制御25～299で修復コストが313のまま、消防・救急は出発区画を退出しなかった。低レベル移動の障害として記録し、原因がADF、RCRSの交通処理、瓦礫の形状のどれにあるかは未確定。[試行と初期条件](archive/research/investigation/INV-16.md)
