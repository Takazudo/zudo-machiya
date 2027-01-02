# サイトの検査と公開

設計ドキュメントは <https://zudo-machiya.zudolab.dev/> で公開しています。Cloudflare Workers が `doc/dist` の静的ファイルを配信します。

[初回の公開](https://github.com/Takazudo/zudo-machiya/actions/runs/52477277437)では、公開後の検査を含む 5 ジョブがすべて成功しました。自動公開を有効にする前の [main への push](https://github.com/Takazudo/zudo-machiya/actions/runs/53095307407) では、`deploy` と `live` はスキップされました。各版の公開結果は、その push の `deploy` と `live` で確認します。

## 公開が動く条件

[validate.yml](../../.github/workflows/validate.yml) の `deploy` は、main の同じ実行で `documentation`、`boards`、`chassis` がすべて通ったあとに、次のどちらかのときだけ動きます。

| きっかけ | 条件 |
| --- | --- |
| 手動 | Actions の Validate を main で「Run workflow」し、`deploy` にチェックを入れる |
| main への push | リポジトリ変数 `CLOUDFLARE_DEPLOY` が `on` になっている。未設定なら `deploy` は skip され、失敗にもならない |

配信するのは、その実行で検査した成果物そのものです。作り直しません。main が先へ進んでいたら、古い版は公開せずに終わります。Pull request では動かず、Secrets も渡りません。

## 初回の設定

実際の Cloudflare と GitHub の設定は、公開の担当者が行います。

1. GitHub の Environment `production` を作り、Deployment branches を `main` だけにする。
2. その Environment に Secrets を 2 つ入れる。リポジトリ全体の Secrets には入れない。

   | 名前 | 値 |
   | --- | --- |
   | `CLOUDFLARE_API_TOKEN` | 下の権限だけを持つ、このサイト専用のトークン |
   | `CLOUDFLARE_ACCOUNT_ID` | `zudolab.dev` を持つアカウントの ID |

3. 上の「手動」で公開する。Worker `zudo-machiya` ができる。ドメインがまだないので、続く `live` は失敗する。
4. Cloudflare で Worker `zudo-machiya` の Settings → Domains & Routes から、Custom Domain `zudo-machiya.zudolab.dev` を付ける。先に、このホスト名を使う DNS レコードや別の Worker がないことを確かめる。
5. 失敗した `live` だけを再実行する。成果物は 14 日残る。
6. トークンを、下の「Worker ができたあと」の権限のものに入れ替える。
7. main への push で自動公開するなら、リポジトリ変数 `CLOUDFLARE_DEPLOY` を `on` にする。

ドメインを [wrangler.toml](../../doc/wrangler.toml) に書かないのは、CI の Wrangler 4.177.0 が、使用中のホスト名でも確認なしで付け替えるためです。書かなければ、ゾーンの権限も要りません。

### トークンの権限

| 時期 | 権限 |
| --- | --- |
| 初回（Worker を作る） | Workers 製品全体の Admin。対象は `CLOUDFLARE_ACCOUNT_ID` のアカウントだけ |
| Worker ができたあと | Worker `zudo-machiya` だけの Editor。必ず入れ替え、初回のトークンは失効させる |

ゾーン、DNS、KV、R2、D1 の権限は付けません。根拠は [Cloudflare の権限の説明](https://developers.cloudflare.com/workers/authorization/workers/)です。Editor では Worker を作れず、旧来の Workers Scripts → Edit も Editor に当たると書かれています。初回の作成が拒否されたら、まず Admin になっているかを確かめます。

## 元に戻す

1. 変数 `CLOUDFLARE_DEPLOY` を消し、自動公開を止める。
2. Cloudflare の Worker `zudo-machiya` → Deployments で、前の版へ Rollback する。版の Message が commit の SHA、Tag が先頭 7 桁になっている。
3. 原因の commit を revert して main に入れ、手動で公開し直す。

最初の版には戻り先がありません。取り下げるときは Custom Domain を外します。`workers.dev` とプレビューの URL は無効なので、外せば公開は止まります。

## 手元で確かめる

認証情報は使いません。Node 26.15.0 以上で、先に `pnpm build` を実行します。

```sh
pnpm --dir tools/deploy install --frozen-lockfile
pnpm --dir tools/deploy test
node tools/deploy/check-dist.mjs
pnpm --dir tools/deploy exec wrangler deploy --config "$PWD/doc/wrangler.toml" --dry-run
pnpm --dir tools/deploy exec wrangler dev --config "$PWD/doc/wrangler.toml" --port 8799
node tools/deploy/check-served.mjs http://127.0.0.1:8799   # 別の端末で
```

| 検査 | 確かめること |
| --- | --- |
| `check-dist.mjs` | 主要ページと 3D モデルがそろい、60 ページ以上あり、許可した種類のファイルだけで、各ページの canonical URL が正しい |
| `check-served.mjs` | 全ファイルが配信され、ページ以外はビルドとバイト単位で一致する。末尾の `/` への転送、存在しない URL と非公開の URL の 404 |

`check-served.mjs` は公開後のサイトにもそのまま使えます。3D の操作、表示、検索はブラウザで別に確かめます。

ページには図の描画ライブラリの取得先として `esm.sh` が書かれていますが、Mermaid の図があるページでしか読み込みません。今のサイトにその図はありません。
