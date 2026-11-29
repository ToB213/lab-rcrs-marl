# INV-01 — RCRSの起動・終了・リセット

2026-11-29、調査中。対象はSPEC §5.1、§5.4、§11.4。

- rcrs-server@565d6d4bf72e4acaed2a3bbacceb9ba29b26e635 の README.md:27 にビルド、:64 にテスト地図の起動例がある。modules/kernel/src/kernel/Kernel.java:430 に shutdown がある。実プロセスの終了と再初期化は実行検証待ち。
- `nix develop --no-write-lock-file --command sh -c 'java -version && python --version && uv --version'` は終了コード0。arm64 macOSで Java 21.0.13.1、Python 3.13.18、uv 0.13.9を確認。
- 次の検証では参照版を別作業領域に展開し、テスト地図で起動、接続待ち、停止、ポート解放、再起動を記録する。
