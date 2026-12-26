# davinci_materials

DaVinci Resolve 用のタイトル素材。社交ダンスのイベント（夫婦のダンス発表、
教室のダンスパーティ）向けに、MotionVFX の mWedding のようなエレガントな
タイトルアニメーションを Fusion Title テンプレートとして用意する。

テンプレートは Python から `.setting` を生成する。手で Fusion のノードを
組むのではなく、寸法もイージングもコードに書いてあるので、バリエーションを
増やすのも全体の調整も差分で追える。

## 使い方

```sh
python3 build.py
```

書き出し先（既定）:

```
~/Library/Application Support/Blackmagic Design/DaVinci Resolve/
    Fusion/Templates/Edit/Titles/Elegant Dance/
```

Resolve はテンプレートの追加をホットリロードする。書き出せば Effects
ライブラリの **Titles > Elegant Dance** にすぐ出る。再起動は要らない。

タイムラインに置いたら、Inspector で文字・フォント・色・位置と、
In / Out のオン・オフと長さ（%）を変えられる。

## 収録しているタイトル

| 名前 | 置きどころ | 装飾 |
|---|---|---|
| 01 Laurel | 画面中央・大 | タイトルの左右に月桂樹の小枝が開く |
| 02 Laurel Lower Third | 画面左下・小 | 細い罫線が引かれ、右端に小枝が開く |
| 03 Vine Divider | 画面中央・大 | 2 行の間に罫線と葉が左右へ開く |
| 04 Vine Divider Corner | 画面右下・小 | 罫線と小枝（左右反転） |
| 05 Wreath | 画面中央・大 | 月桂冠の中に 2 行を収める |
| 10 Curtain Reveal | 画面全体 | 映画館の赤い幕が開く。金のきらきら付き |

既定の文字は上段が筆記体（Snell Roundhand）で `Shall We Dance?`、
下段がメインタイトル（Playfair Display）で `The Dance Party`。

`10 Curtain Reveal` は **Show Title** のチェックで文字を消せる。ロゴ画像を
出したいときは文字を切って、ロゴを別のクリップとして上のトラックに重ねる
（Resolve の Fusion Title からは画像ファイルを直接読めない。後述）。

`assets/sample_logo_dance_party.png` はロゴ合成の確認用サンプル。

## In / Out の仕組み

クリップの尺に追従させるため、キーフレームではなく Fusion の式で進行を出す。

```
DUR  = comp.RenderEnd - comp.RenderStart + 1
TIn  = clamp((time - comp.RenderStart) / (InPct/100 * DUR))
TOut = clamp((comp.RenderEnd - time)    / (OutPct/100 * DUR))
```

タイムライン上で尺を変えても、In / Out の割合はそのまま保たれる。
チェックを外すとその区間は 1 に固定され、アニメーションが止まる。

イージングは smootherstep `t³(6t²-15t+10)`。両端が速度 0 から入るので
上品に見える。ease-out 系（`1-(1-t)^n`）は出だしが速すぎて、In が短いと
一瞬で出きってしまう。

要素ごとに遅らせ量（`STAGE_DELAYS`）を変えてあり、
メインタイトル → 筆記体の行 → 装飾、の順に現れる。
Out では逆順に消える。

## ファイル

| ファイル | 役割 |
|---|---|
| `fusionfmt.py` | Fusion 独自のテーブル形式シリアライザ |
| `engine.py` | タイミングエンジン（Ctrl ツール）と GroupOperator ビルダー |
| `parts.py` | 2 行テキスト、葉・罫線・月桂冠、赤い幕、きらきら、合成 |
| `build.py` | 各テンプレートの定義と書き出し |

## Fusion で踏んだ落とし穴

Resolve 21.2.2 で実際に当たったもの。どれも黙って壊れるか、Resolve ごと
落ちるので、再発したらここを見ること。

### sPolygon の Polyline は BezierSpline 経由でつなぐ

静的な値を `Polyline` に直接書くと、Fusion のレンダースレッドが SIGSEGV で
落ちる。出荷テンプレート（`Templates.drfx`）は例外なく、キーフレームを 1 つ
だけ持つ `BezierSpline` を経由させている。`parts.shape_polyline` がこれを行う。

### sDuplicate の UsePath は使わない

出荷テンプレート 900 本あまりの中に使用例が 1 つもない。葉の配置は Python 側で
ベジェ曲線を評価して焼き込む。副作用として、葉ごとに現れる時刻をずらせる。

### ジェネレータには Image タブを必ず入れる

`sRender` を `.setting` から作ると Auto Resolution が切れた 320x240 で生成され、
シェイプが 1/12 の大きさで描かれる。ドキュメントの既定値（オン）とは違う。
`parts.generator_image_tab()` を必ず入れること。

### Loader は使えない

Resolve の Loader は EXR 前提で、PNG を渡すとレンダースレッドごと落ちる。
テンプレートから画像ファイルを読むことはできない。

### ID コンボは FuID で書く

`ApplyMode` や Background の `Type` のような ID コンボ／ID マルチボタンは
`Input { Value = FuID { "Multiply" } }` の形。文字列をそのまま書くと入力が空に
なり、ツールがレンダーに失敗する。`engine.fuid()` を使う。

### 幕はマスクで切ってから動かす

先に Transform でずらしてからマスクを掛けると、マスクが画面に固定されて
幕が動かない。`RectangleMask` → `BrightnessContrast(MultiplyByMask)` →
`Transform` の順にする。

### きらきらはノイズの閾値抜きでは作れない

FastNoise を高コントラストにして峰だけ拾う作りだと、峰の広がりがそのまま出て
金色の絨毯になる。4 条の星を個別に置き、各自の周期で瞬かせるほうが、
形も密度も狙いどおりになる。

## 確認用の書き出し

`preview/` に書き出す。Git では追跡しない。
