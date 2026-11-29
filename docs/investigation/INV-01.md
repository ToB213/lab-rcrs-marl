# INV-01 — RCRSの起動・終了・リセット

2026-11-29、調査中。対象はSPEC §5.1、§5.4、§11.4。

- rcrs-server@565d6d4bf72e4acaed2a3bbacceb9ba29b26e635 の README.md:27 にビルド、:64 にテスト地図の起動例がある。modules/kernel/src/kernel/Kernel.java:430 に shutdown がある。実プロセスの終了と再初期化は実行検証待ち。
- `nix develop --no-write-lock-file --command sh -c 'java -version && python --version && uv --version'` は終了コード0。arm64 macOSで Java 21.0.13.1、Python 3.13.18、uv 0.13.9を確認。
- 次の検証では参照版を別作業領域に展開し、テスト地図で起動、接続待ち、停止、ポート解放、再起動を記録する。

## 実行検証

固定コミットを `git archive` で別の作業ディレクトリに展開し、Nix開発シェル内で `./gradlew completeBuild` を実行した。28秒で成功し、起動用JARが生成された。

[起動・停止プローブ](artifacts/INV-01/probe.py) を展開先のルートから `python /path/to/probe.py` で実行した。標準テスト地図と設定、seed 1023、TCP 37931を使用。Javaの作業ディレクトリは `scripts/` とする。標準設定の `loadabletypes.inspect.dir: ../jars` がそこから解決される。ルートと設定ディレクトリからの実行は `NoSuchConfigOptionException: kernel.gis` で失敗した。ログ名を起動スクリプトと同じ `rescue.log.7z` に合わせると起動できた。

```text
1 listener ready
1 exit 143 port released
2 listener ready
2 exit 143 port released
```

同じポートで2回待受けを確認し、各回SIGTERM後にポートを再取得できた。シミュレータ接続、正常なエピソード終了、再起動後の状態比較は未検証。

## 完了判定時の追記

動的な入力、期限付き行動収集、正常終了、ライブ全体状態の照合は[完了判定](../reports/2026-11-29-phase-0-decision.md)に記録した。本文の未検証箇所は記載時点の状況。
