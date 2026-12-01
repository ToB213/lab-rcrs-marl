# 実験基盤

RCRS・ADFの起動と同期、PettingZoo環境、救助評価のCLI、MAPPOの試験学習、試行記録の保存を提供する。環境の準備は [README](../README.md#環境の準備)、構成は [アーキテクチャ](ARCHITECTURE.md) を参照する。

| 作業 | 実行入口 |
|---|---|
| 環境の準備と動作確認 | `scripts/prepare_phase1.py`、`benchmarks/check_environment.py` |
| 三職種の救助工程の記録 | `benchmarks/rescue_chain.py` |
| シナリオの開始条件の確認 | `scripts/screen_rescue_scenarios.py` |
| 救助工程の集計 | `scripts/summarize_rescue_chain.py` |
| 学習と再評価の試験 | `benchmarks/rescue_chain_learning.py` |
| MLflowへの取込 | `benchmarks/import_experiment.py` |

報酬や候補規則は各試験入口の設定。過去に用いた比較条件と結果は [アーカイブ](archive/README.md) に保存している。

### 三職種ベンチマークの共通出力

`rescue_chain.py` は解決済み設定を `resolved.json`、方策ごとの実行状態を `trials.jsonl`、時刻別の結果を従来どおり `chain.jsonl` に保存する。入力ハッシュとGitコミットに加え、作業ツリーに変更があるかも記録する。試行に失敗した場合は理由を記録し、終了コードに反映する。再実行は新しい出力先を指定する。

### 共通記録とMLflowへの取込

三職種ベンチマーク、救急到達の試験学習、チェックポイントの再評価で `resolved.json` と `trials.jsonl` を共通に保存する。従来の時刻別ログ・学習指標の形式は維持する。MLflowには実行ディレクトリを親、各シミュレータ試行を子として登録する。試行状態は `rcrs_status`、エピソードIDは `rcrs_episode_id`。失敗した試行にも対応するローカル生ログの場所を記録する。コピーする成果物にはハッシュを付け、同じファイル一式の再取込では既存の完了済み登録を返す。

### 三職種のMAPPOパイロット

手書き方策とMAPPOは `benchmarks/rescue_chain.py` の同じ観測取得と道路IDから行動番号への変換を使う。MAPPOは既知の閉塞道路と待機から選択する。道路特徴には修復コスト、各隊と救助工程の始点・終点からの距離、進入・搬送経路上の候補、埋没度、残り時間を使う。比較する場合、手書き側も `--shared-road-state` を付ける。

```sh
nix develop -c uv run --locked --python 3.13 python benchmarks/rescue_chain_learning.py \
  "$runtime" configs/scenarios/rescue-chain-development.json "$train_output" \
  --steps 12 --train-rounds 2
nix develop -c uv run --locked --python 3.13 python benchmarks/rescue_chain_learning.py \
  "$runtime" docs/archive/scenarios/rescue-chain-sakae-refuge-187521.json "$replay_output" \
  --map sakae --steps 12 --checkpoint "$train_output/rescue-chain-model.pt"
```

基本報酬は生存降車で一度だけ +1。死亡と制御期限では0、初回の終端で学習軌跡を止める。評価用のシミュレーションは設定した制御期限まで記録する。パイロットは一回の更新につき同じ地図の1試行を使用する。MAPPOの学習量や割引率を含む本実験の設定は未確定。

候補制約の効果を調べるときは、学習側の `--candidate-mode route-union` と、同じ閉塞候補・待機を一様に選ぶ `random-route` を比較する。災害シードはシナリオ設定、方策の乱数は `--policy-seed` で管理する。MAPPOの `--sample` では同じ初期モデルのチェックポイントを使い、乱数を揃えて学習前後を比較する。

```sh
nix develop -c uv run --locked --python 3.13 python benchmarks/rescue_chain.py \
  "$runtime" docs/archive/scenarios/rescue-chain-inner-start.json "$random_output" \
  --steps 300 --policies random-route --policy-seed 42 --shared-road-state
```
