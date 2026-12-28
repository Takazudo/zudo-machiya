# P15 r1 共有電源入力基板

Machiya は [zudo-pd](https://github.com/Takazudo/zudo-pd) の P15 r1 を変更せずに使う。基板データはこのリポジトリに複製せず、固定リビジョン `f700caa21759c2ef99a6296e100664f996eb4b43` を読み取り専用で照合する。

ここで確かめたのは、ソースの同一性と CAD データの整合までである。実物の P15 はまだ確認しておらず、NVM の書込みも通電もしていない。製造承認でもない。

| ファイル | 内容 |
| --- | --- |
| [contract.json](contract.json) | 固定リビジョン、7 対象のハッシュ、外形、取付穴、コネクタ、Board L との接続、NVM、サービス時の条件 |
| [findings-review.json](findings-review.json) | KiCad の警告を 1 件ずつ確認した記録 |
| [verification.json](verification.json) | 最後に実行した照合の結果 |

## Board L との接続

P15 の JOUT1 と Board L の J2 を、同じ端子番号どうしでつなぐ。

| 端子 | P15 | Board L | 条件 |
| --- | --- | --- | --- |
| 1、2 | VBUS_OUT | VBUS_L | 書込み済みの個体では 15 V 契約後に出力する。P15 側に電流制限はない |
| 3 | ATT | ATT | Low で有効なオープンドレイン。P15 側にプルアップはない |
| 4 | PDOK | PDOK | Low で有効なオープンドレイン。P15 側にプルアップはない |
| 5、6 | GND | GND | 戻り |

P15 の座標に X +16.5 mm を足すと Board L の座標になる。MH1 と MH2 は Board L の穴と重なり、MH3 は P15 だけが使う。コネクタにキーはないので、逆向きや 1 列ずれた挿入は形状では防げない。

## 接続する前に個体ごとに行うこと

Board L を外したまま、[P15-NVM-1 から P15-NVM-7](https://github.com/Takazudo/zudo-pd/blob/f700caa21759c2ef99a6296e100664f996eb4b43/doc/src/content/docs/architecture/board-p15-programming.md) をすべて通す。順序と条件は `contract.json` の `service` にまとめた。

P15 のシンクスイッチの後段には、電圧範囲を監視する回路がない。書込み前の個体は 5 V をそのまま通すか、20 V を要求するおそれがある。全項目は現在 `NOT RUN` である。

## 照合の実行

Python 3.12 以降、git、Docker を使う。KiCad は digest で固定した公式コンテナの 10.0.6 で動かし、ネットワークを切った隔離コピーだけを読ませる。

```sh
git clone --no-checkout https://github.com/Takazudo/zudo-pd .circuit-cache/upstream/zudo-pd
docker pull kicad/kicad@sha256:18693567392b80da435f9fa952ce3a3e534c66eb5a6033f5b9c80aa3b19dd3ec

python3 tests/p15/verify.py --native --report hardware/p15/verification.json
python3 -m unittest discover -s tests/p15
```

別の場所にある clone は `P15_UPSTREAM` で指定する。Docker か固定イメージがないと、`--native` は終了コード 4 で「未実行」を返す。

`verify.py` は次を確かめる。

- 固定した上流の検証器で、共有 reference と 7 対象、凍結パッケージのハッシュを照合する。reference と実ファイルが一緒に書き換わっても、`contract.json` のハッシュと合わなければ失敗する。
- 上流のツールで NVM イメージを組み直し、内容が 5 V と 15 V / 3 A の 2 つの要求だけであることを確かめる。
- PCB の全パッド、回路図から出力したネットリスト、回路の仕様を端子ごとに突き合わせる。
- ERC、DRC、回路図と PCB の照合を実行し、警告が `findings-review.json` と 1 件ずつ一致することを確かめる。
- 元の設定で無視される規則も、隔離コピーで有効にして実行する。

負例テストは、対象の改変、欠落、切詰め、別基板への差替え、古いリビジョン、端子の入替え、コネクタの向き、取付穴のずれ、断線、規則の無効化が失敗になることを確かめる。

## KiCad 10.0.6 の結果

エラー、未接続、除外設定はいずれも 0 件だった。

| 検査 | 警告 | 内容 |
| --- | --- | --- |
| DRC | 48 | ライブラリとの差 28、文字の高さ 16、基板端のシルク 2、パッド上のシルク 2 |
| DRC、無視規則も有効 | 53 | 上記に加え、配線端のずれ 2、コートヤードなし 2、部品種別 1 |
| ERC | 23 | ピン種別の未設定。無視規則を有効にしても同じ |
| 回路図と PCB の照合 | 3 | 回路図に記号がない取付穴 MH1、MH2、MH3 |

PCB と回路図は元のファイル名が異なり、そのままでは KiCad の照合機能が対にしない。隔離コピーの中だけで PCB の名前を回路図にそろえて実行した。中身は変えていない。

### 製造や実物で確認が残る点

- 基板に埋め込まれたコートヤードはライブラリの現行版より小さい。元の DRC では部品どうしの重なりが 0 件だが、現行版の大きさでは 18 組が重なる。パッド間隔は DRC に適合している。
- J2 と J3 にはコートヤードがなく、ポゴ治具と周辺部品の間隔は判定されていない。端子名の文字も 0.6 から 0.7 mm と小さい。
- J1 は SMD 登録だが、シェルの固定足はスルーホールである。
- U1 と Q1 のピン種別が未設定なので、ERC は出力どうしの衝突を検出できない。接続は 1 件ずつ仕様と照合した。

上流の `boards/board-p15/README.md` と `draft-checks.json` にある件数 (ERC 29 件など) は以前の実行記録で、固定リビジョンの再実行結果とは一致しない。

## 未実施

個体の識別、受入検査、NVM の書込みと読戻し、Board L への挿入、通電は `NOT RUN` のままである。固定リビジョンの zudo-pd のルートにはライセンスファイルがない。
