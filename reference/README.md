# 参照資料一覧

確認日：2026-11-29。ローカルの実体とGitのorigin/HEADを読み取り確認した一覧。取得日時、上流の最新版との一致、相互互換性は未確認。APIの動作を検証した一覧ではない。

## 実際の配置

```text
reference/
├── README.md
├── data/Results_Thesis.xlsx
├── paper/
│   ├── GOYAL-REPORT-2020.pdf
│   └── MAPPO-2022.pdf
└── repositories/
    ├── MultiAgentDRL-RCRS/
    ├── PettingZoo/
    ├── RoboCup_Rescue_Simulator_Gym_Integration/
    ├── adf-core-python/
    ├── on-policy/
    ├── rcrs-core-python/
    ├── rcrs-sample-agent/
    └── rcrs-server/
```

資料は `reference/` に配置する。論文フォルダは `paper/` で、`.gitignore` もこの実体に合わせている。

## 参照コード

URLはローカルoriginから記録。フルコミットは確認時のHEADで、7件とも `git status --porcelain` の出力は空だった。

| ローカルパス | 取得元URL（origin） | 用途 | 取得済みコミット |
|---|---|---|---|
| `repositories/rcrs-server/` | https://github.com/roborescue/rcrs-server | サーバー起動・停止、同期、状態管理（INV-01/02/05） | `565d6d4bf72e4acaed2a3bbacceb9ba29b26e635` |
| `repositories/rcrs-core-python/` | https://github.com/adf-python/rcrs-core-python | Python通信、ステップ通知、状態取得（INV-02/05） | `582b22f2d0e6667f813d494a3b6110343e780c2c` |
| `repositories/adf-core-python/` | https://github.com/adf-python/adf-core-python | ライフサイクル、タスクと行動の接続（INV-03/04） | `a2972bcfd3255c19c905de796ef79c96cf09f2ff` |
| `repositories/MultiAgentDRL-RCRS/` | https://github.com/animeshgoyal9/MultiAgentDRL-RCRS | Goyalの複数エージェントRL実装（INV-06） | `03494bdf2fb5b9ad7f26d0f5f741eff6ec75ad3b` |
| `repositories/RoboCup_Rescue_Simulator_Gym_Integration/` | https://github.com/animeshgoyal9/RoboCup_Rescue_Simulator_Gym_Integration | GoyalのGym接続・リセット方式（INV-06） | `bfacdafdee4f9bde70db02e90cc6ab54eb544fad` |
| `repositories/PettingZoo/` | https://github.com/Farama-Foundation/PettingZoo | Parallel APIと環境の検証方法（INV-07） | `eec83ee0ab6c82645454936b4fd09fbda79b05b4` |
| `repositories/on-policy/` | https://github.com/marlbenchmark/on-policy | MAPPOの学習処理・再利用範囲（INV-08） | `de66d7a4b23fac2513f56f96f73b3f5cb96695ac` |
| `repositories/rcrs-sample-agent/` | https://github.com/adf-python/adf-core-python （CLI生成元、ユーザー申告） | 生成されたサンプルの土木隊タスク選択・行動実装を調査（INV-04） | 生成時のCLIコミットは未確認（下記参照） |

`rcrs-core-python` の実際のoriginは `adf-python/rcrs-core-python`。過去の候補URL `https://github.com/roborescue/rcrs-core-python` との同一性・差分は未確認。`rcrs-sample-agent` は、ユーザー申告によると次のコマンドで生成したプロジェクトであり、独立した上流リポジトリのcloneではない。

```sh
uvx --from git+https://github.com/adf-python/adf-core-python.git adf-core-python
```

ローカル `repositories/rcrs-sample-agent/pyproject.toml` にADF Core PythonのGit依存指定があり、`uv.lock` はその依存を `a2972bcfd3255c19c905de796ef79c96cf09f2ff` に固定している。これは生成されたプロジェクトの依存コミットであり、生成時にuvxが使用したCLIのコミットを証明するものではない。元コマンドにリビジョン指定はないため、生成時のCLIコミットは未確認とする。親リポジトリのHEADをサンプルの取得版として扱わない。生成コマンドは出自の記録であり、参照フォルダで再実行して上書きしない。


## 論文・実験データ

| ローカルパス | 参照URL・入手元 | 用途 | 版・確認状況 |
|---|---|---|---|
| `paper/GOYAL-REPORT-2020.pdf` | 入手元URL未確認（既存配置資料） | Goyalの設計・実験条件と実装を照合（INV-06） | Gitコミット対象外。本文・書誌の照合は未実施 |
| `paper/MAPPO-2022.pdf` | 関連論文：https://arxiv.org/abs/2103.01955 | MAPPO、CTDE、学習設計の確認（INV-08） | ローカルPDFと当該論文の版の一致は未確認。ファイル名だけで出版年・版を確定しない |
| `data/Results_Thesis.xlsx` | 入手元URL未確認（既存配置資料） | Goyalの実験条件・結果の確認候補（INV-06） | 内容・報告書との対応は未確認。Gitコミット対象外 |

未確認の取得元URLやコミットを補完しない。使用時に資料のSHA-256と本文上の根拠を記録する。

## オンライン資料（調査時の確認先）

以下は関連する公式資料のURL。今回Web本文は確認していないため、採用時には取得済みコードに対応するバージョンと閲覧日を調査記録に残す。

| 資料 | URL | 用途 |
|---|---|---|
| PettingZoo Parallel API | https://pettingzoo.farama.org/api/parallel/ | 環境契約の確認（INV-07） |
| PettingZoo環境作成 | https://pettingzoo.farama.org/content/environment_creation/ | 環境実装・検証手順の確認（INV-07） |
| Gymnasium | https://gymnasium.farama.org/ | spaces、seed、終了条件の確認 |
| PyTorch | https://docs.pytorch.org/docs/stable/index.html | モデル・学習の依存API確認 |
| NetworkX | https://networkx.org/documentation/stable/ | 道路グラフ処理のAPI確認 |
| RoboCup Rescue Simulation | https://rescuesim.robocup.org/ | シミュレータ関連の公式情報 |

## 取り扱い

既存資料・参照リポジトリは読み取り専用とし、実行時依存にしない。調査結果、ログ、設計判断は [docs/investigation/](../docs/investigation/README.md) に記録する。参照コードを採用・転用する際は、取得版のライセンスと依存関係を別途確認する。
