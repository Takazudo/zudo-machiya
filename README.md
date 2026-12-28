# Machiya

C Panorama ランプの回路、基板、ファームウェア、筐体、設計ドキュメントです。R01 の進み具合は [Epic](https://github.com/Takazudo/zudo-machiya/issues/1) で管理しています。

**机上の設計と照合までが済んでいます。実物への通電、書込み、点灯、組立はすべて `NOT RUN` です。** ここにあるものは製造や発注の承認ではありません。

公開予定のサイト <https://zudo-machiya.zudolab.dev/> は**まだ公開していません**。

| 場所 | 内容 |
| --- | --- |
| [hardware/p15](hardware/p15/README.md) | 共有の電源基板 P15 を変更せずに使うための照合 |
| [hardware/board-l](hardware/board-l/README.md) | LED 駆動と制御の基板 |
| [firmware/board-l](firmware/board-l/README.md) | Board L のファームウェア。未書込み |
| [mechanical](mechanical/README.md) | 筐体と基板の適合 |
| [doc](doc/src/content/docs/project/index.mdx) | 日本語の設計ドキュメント。まず[概要](doc/src/content/docs/project/index.mdx)と[次の作業](doc/src/content/docs/project/next-actions.mdx)へ |
| [tools/deploy](tools/deploy/README.md) | サイトの公開前の検査、公開の条件、元に戻す手順 |
| [circuit/WORKFLOW.md](circuit/WORKFLOW.md) | 根拠と文書を変更するときの手順 |

## ドキュメントを作る

Node 26.15.0 以上、pnpm 11.5.2、Python 3.12 以上を使います。

```sh
pnpm install --frozen-lockfile
pnpm circuit:doctor
pnpm circuit:check
pnpm circuit:generate
pnpm check
pnpm build
pnpm check:site
```

`pnpm check` は、部品表、回路図、3D 表示の定義が Board L の仕様と一致することも確かめます。仕様を変えたときは作り直します。

```sh
python3 circuit/drawings/draw.py
python3 circuit/drawings/stage.py
```

3D モデルは `mechanical/build.py` が作る `machiya-r05.glb` を `doc/public/models/` に置いたものです。筐体を変えたら作り直して置き換えます。

`doc/src/content/docs/components/` と `circuit/generated/` は生成物なので、手で編集せず、元の根拠と一緒に commit します。メーカーの資料や 3D データ、非公開の原本は Git とサイトに入れません。`.claude/` の内容の一部もサイトに載ります。

サイトの雛形は [MIT の告知](LICENSE.starter)の対象です。依存パッケージの出どころは [ZUDO_DEPS_PINS.md](ZUDO_DEPS_PINS.md) にあります。
