# 旧パイロットの再現手順

リポジトリルートから実行する。環境と作業領域は [README](../../../README.md#環境の準備) に従って準備する。

### 距離特徴量の比較

標準地図で距離あり・なしのMAPPOを同じ条件で学習し、標準地図とSakaeで最寄り道路Greedyと比較します。直線距離に戻したADFサンプルを含む作業領域を、現行ソースで準備してください。

```sh
uv run --locked --python 3.13 env PYTHONPATH=benchmarks python docs/archive/research/tools/distance_ablation.py \
  "$work_dir/runtime" "$work_dir/sakae" "$work_dir/distance-ablation" \
  --train-seed 42 123 --eval-seed 1024 1025 --episodes 4 --steps 12
```

両MAPPOのActorは同じ幅です。距離なしでは追加列に0を入れ、距離ありでは現在位置から候補道路の中心までの直線距離を `log1p(距離[m] / 100)` で渡します。学習後にチェックポイントを再読み込みし、評価中は更新しません。最初の啓開がない試行は、最初の啓開時刻を `null` として記録します。

### 救急隊の到達を測る固定ケース

更新後のソースで作業領域を準備し、標準テスト地図と固定シナリオを組み合わせます。

```sh
mkdir "$work_dir/rescue"
cp "$work_dir/rcrs/maps/test/map/map.gml" "$work_dir/rescue/map.gml"
cp docs/archive/scenarios/test-rescue-coordination.xml "$work_dir/rescue/scenario.xml"
uv run --locked --python 3.13 env PYTHONPATH=benchmarks python docs/archive/research/tools/rescue_coordination.py \
  "$work_dir/runtime" "$work_dir/rescue" "$work_dir/rescue-coordination.jsonl" \
  --seed 1023 --steps 40
```

経路優先度を共有する独立選択、固定分担、分担後の加勢、最寄り道路Greedyを比較します。道路網上の開通と、救急隊が市民と同じ区画に入った時刻を別々に記録します。指定道路に加え、カーネルが受理したコマンドと対象道路の残存修復コストを保存します。

救急隊の現在地から経路を更新する条件は、同じ固定ケースコマンドに
`--policies route-independent route-assigned nearest --steps 30` を追加して比較できます。
初期配置を切り替える場合は `test-rescue-coordination-offset.xml` または
`test-rescue-coordination-origin.xml` を地図ディレクトリの `scenario.xml` に使います。

### 救急隊の実到達を使う学習パイロット

作業領域と、初期配置・シード・学習／評価の区分を指定します。使用するのは標準テスト地図です。

```sh
uv run --locked --python 3.13 env PYTHONPATH=benchmarks python docs/archive/research/tools/rescue_suite.py \
  "$work_dir/runtime" docs/archive/scenarios/rescue-learning-cases.json "$work_dir/rescue-baselines"
uv run --locked --python 3.13 env PYTHONPATH=benchmarks python docs/archive/research/tools/rescue_learning.py \
  "$work_dir/runtime" docs/archive/scenarios/rescue-learning-cases.json "$work_dir/rescue-learning"
```

パイロットでは、救急隊の現在地から固定目標への経路上にある閉塞のうち、手前から最大3道路と待機を候補にします。初到達で共通報酬を加点して試行を終了します。保存したモデルは学習に使わなかったケースで再読み込みを確認します。
