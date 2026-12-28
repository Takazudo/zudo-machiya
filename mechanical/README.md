# C Panorama 筐体と基板の組合せ (R05)

P15 と Board L を PCB ファイルの座標どおりに置いた、パラメトリックな筐体モデルと適合検査。ここで確かめたのは名目寸法の CAD だけで、印刷、組立、通電はしていない。製造承認でもない。

| ファイル | 内容 |
| --- | --- |
| [machiya/chassis.py](machiya/chassis.py) | 筐体の寸法 (`Params`) と形状。3U レールとパイロット穴 160 個はフレーム N2 と一体 |
| [machiya/kicad.py](machiya/kicad.py) | Board L と、固定リビジョンの P15 から外形、穴、部品位置、端子を読む |
| [machiya/envelopes.py](machiya/envelopes.py) | 部品の占有形状。図面とパッケージの寸法から書いた箱と円柱で、メーカーの 3D データは含まない |
| [machiya/lamp.py](machiya/lamp.py) | 全体の組立 |
| [machiya/fit.py](machiya/fit.py) | 干渉、接続、開口、操作、着脱の検査 |
| [fit-report.json](fit-report.json) | 実測値。J3 を付けた場合と付けない場合の両方 |

座標は mm、Z が上、正面が -Y。Z = 0 は底板の下面。

## 実行

Python 3.12 を使う。P15 は複製していないので、先に [P15 の手順](../hardware/p15/README.md#照合の実行) で zudo-pd を取得する。

```sh
uv venv --python 3.12 .circuit-cache/mechanical
uv pip install --python .circuit-cache/mechanical/bin/python -r mechanical/requirements.txt

.circuit-cache/mechanical/bin/python mechanical/build.py          # 報告を更新し、mechanical/out に STEP、STL、GLB、断面図を書く
.circuit-cache/mechanical/bin/python mechanical/build.py --check  # 報告が古ければ失敗する
.circuit-cache/mechanical/bin/python -m unittest discover -s tests/fit
```

zudo-pd がないと `build.py` は終了コード 4、テストは skip になる。どちらも「未実行」で、合格ではない。`mechanical/out` は commit しない。

## 結果

J3 の有無どちらでも、0.001 mm³ を超える重なりは 0 件だった。

| 項目 | 名目値 |
| --- | --- |
| 外形 | 119.3 × 119.3 × 162.7 mm。R04 から変更なし |
| JOUT1 と J2 | 6 端子の位置とネットが一致。基板間隔 11.0 mm、ピンのかかり 6.1 mm |
| P15 のリード先端と底板 | 3.6 mm |
| P15 の部品上端と Board L (JOUT1 を除く) | 7.8 mm |
| 基板スペーサーと最も近い部品 | 1.6 mm (LED10) |
| Board L の端と側面拡散板 | 16.55 mm |
| パネル溝と拡散板溝の遊び | 0.6 mm と 0.7 mm |
| PA12 部品の合計 | 132.3 cm³ |

底板に基板を付けたまま下へ抜く動き、蓋の持上げ、側面パネル、拡散板、銘板の抜差しも、名目形状では当たらない。

## R04 からの変更

- **基板ねじ H1 を上下逆にした。** R04 は LED 側にナットがあり、(-26, 26) のナットが LED10 の占有形状に当たる。頭を LED 側、ナットを底板の下に移した。頭と LED10 の間は 0.22 mm になる。
- **基板の仮形状を実際の部品配置に置き換えた。** RV1 の中心は R04 の仮形状より 2.5 mm 手前で、突出は 8.2 mm ではなく約 2 mm だった。

フレーム、蓋、脚、板、スペーサーの寸法は変えていない。側面パネルは無地で、取付穴だけを持つ。

## 使い方と整備で残る点

- **USB の口は外面から 30.0 mm 奥にある。** 16 × 8 mm のプラグは通るが、短いプラグは全体が筐体に入り、指でつまめないおそれがある。口は P15 の端からも 0.35 mm 奥なので、差込みの深さは現物で確かめる。
- **J3 を付けると調光ホイールに触れる範囲が狭くなる。** 直径 14 mm の指を真っすぐ入れると仮定すると、触れる方向は J3 なしで 120°、ありで 55°。底板の窓を Y = 40 mm まで延ばすと 185° と 120° になる。この変更は入れていない。
- **ホイールは机から 24.2 mm、スイッチは 20.2 mm の高さにある。** どちらも底から操作する。
- **J3 用のプラグは、窓の縁との間が片側 0.05 mm しかない。** 幅 2.8 mm のプラグを仮定した値。
- **スペーサーと着座したヘッダーの高さは、どちらも名目 11.0 mm。** 余裕がないので、締める前に実測する。

指、USB プラグ、J3 用プラグの寸法は仮定で、`fit.py` の先頭にある。

## 部品形状の照合

[tests/fit/test_supplier_models.py](../tests/fit/test_supplier_models.py) は、占有形状が固定リビジョンのメーカー 3D データを包むことを確かめる。データは zudo-pd から直接読み、ここには置かない。

PCB が参照する WRL を使う。同名の STEP には原点の違うものがあり、RV1 では Y に 2.5 mm、Z に 1 mm ずれる。KiCad の STEP 出力をそのまま適合検査に使ってはいけない。

## 未実施

実機への組込み、印刷公差と反り、ヘッダーの挿入深さ、USB プラグの挿抜、操作感、熱、光学、耐久性は `NOT RUN` のままである。
