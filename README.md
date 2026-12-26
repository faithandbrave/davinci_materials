# davinci_materials

DaVinci Resolve 用の映像素材。社交ダンスのイベント（夫婦のダンス発表、教室のダンスパーティ）やウェディング向けに、エレガントな素材を 3 種類そろえる。

| 種類 | 置き場所 | 中身 |
|---|---|---|
| タイトル | Effects > Titles > Elegant Dance | 2 行のタイトル 5 種 |
| 重ねるエフェクト | Effects > Generators > Elegant Dance | 映像の上に重ねる 5 種（赤い幕を含む） |
| ロゴアニメーション | Effects > Generators > Elegant Dance | ロゴ画像を差し替えて使う 7 種 |
| 赤い幕のクリップ | メディアプールに読み込む | 布シミュレーションで作ったアルファ付き ProRes |

テンプレートは Python から `.setting` を生成する。手で Fusion のノードを組むのではなく、寸法もイージングもコードに書いてあるので、バリエーションを増やすのも全体の調整も差分で追える。

## いまの状況

最終更新 2026-12-27。収録は 28 本。

| 素材 | 本数 | 状態 |
|---|---|---|
| タイトル（ボタニカル） | 5 | 動作確認済み |
| 名前テロップ | 4 | 動作確認済み |
| シネマ系タイトル | 3 | 動作確認済み |
| 章扉・エンドロール・バッジ | 3 | 動作確認済み |
| 重ねるエフェクト | 4 | 動作確認済み |
| ロゴアニメーション | 7 | 動作確認済み。影・モーションブラー付き |
| 写真スライドショー枠 | 1 | 動作確認済み |
| 赤い幕（Fusion 版） | 1 | 動作確認済み |
| 赤い幕（3D 版のクリップ） | 1 | 本番レンダー中 |

### まだ手を付けていないもの

- トランジション（`Edit/Transitions/` への書き出し経路から要る）。出荷テンプレートを調べた限り、必要なのは `MainInput1` / `MainInput2`（下と上のクリップ）と `MainOutput1` の `InstanceInput` / `InstanceOutput`、そして `Dissolve` を進行で動かす仕掛け。進行は `LUTBezier` のキーフレームで与えており、こちらの In/Out と同じく `comp.RenderStart` / `comp.RenderEnd` で正規化すれば式でも書けるはず
- 不透明な背景ループ（いまの重ねる素材は全部透過で、下に敷く絵がない）
- 9:16 の縦フレーム対応（シェイプ座標がフレーム幅基準なので、縦では装飾の縦位置がずれる）

### 決着した問題

- 幕の裾のバタつきは、布の減衰や硬さではなく丈が短いことが原因だった。丈を 5.3m から 6.7m に伸ばして自由な裾を画面の外に出すと、横揺れが平均 75%・ピーク 86% 減る。減衰や硬さを上げる方向は、揺れが減る前にひだが壊れるので使えない（減衰 0.5 / 8 / 16、硬さ 5.4 / 6.8 / 8.0 で実測）
- 残る揺れは、焼いた布を時間方向にならして消す（`--smooth`、既定 16）。ひだの形はフレーム間でほとんど変わらないので残り、速く振れる成分だけが落ちる。16 以降は数値が頭打ちになる
- ロゴのテンプレートが Resolve を落としていたのは、`Loader` の `GlobalOut` などを `Inputs` に書いていたため。出荷テンプレート 417 本にその例はひとつもない。範囲の指定は `Clips` テーブルでやる

## 動作要件

| 項目 | 内容 |
|---|---|
| DaVinci Resolve | Studio 21.2.2 で確認。Fusion Title テンプレートと Shape ツールを使うため、18 以降が必要 |
| Blender | 5.0.1 で確認。赤い幕の素材を作り直すときだけ必要で、テンプレートを使うだけなら要らない |
| ffmpeg | 連番 PNG を ProRes 4444 にまとめるときだけ必要。Homebrew で入る |
| Pillow | `tools/preview_motifs.py` でモチーフの形を確認するときだけ必要 |
| OS | macOS で確認（Apple Silicon）。テンプレート自体は OS 非依存だが、`build.py` の既定の配置先は macOS のパス |
| Python | 3.9 以降。`build.py` は標準ライブラリのみで動く |
| フォント | Snell Roundhand（筆記体）と Playfair Display（セリフ体）。未インストールだと Text+ がレンダーに失敗して何も出ない。Inspector でインストール済みのフォントに変えれば使える |
| 想定フレームサイズ | 16:9。Shape 座標がフレーム幅基準のため、他のアスペクトでは装飾の縦位置がずれる |

Snell Roundhand は macOS に標準で入っている。Playfair Display は Google Fonts から入手できる。

## インストール

この Mac の DaVinci Resolve に入れるだけなら、1 コマンドで済む。

```sh
./install.sh            # フォントを確認してテンプレートを入れる
./install.sh --check    # 何も書かずに、入るかどうかだけ見る
./install.sh --drfx     # 配布用の .drfx も作る
```

やっていることは 3 つで、個別にも叩ける。

| 段 | コマンド | 内容 |
|---|---|---|
| 1 | `tools/install_fonts.sh` | Snell Roundhand と Playfair Display を確認し、足りなければ入れる |
| 2 | `python3 build.py` | `.setting` を生成して Resolve のテンプレート置き場へ直接書く |
| 3 | `python3 tools/make_drfx.py` | 配布用の `.drfx` を作る（人に渡すときだけ） |

テンプレートの入れ先:

```
~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Templates/Edit/Titles/Elegant Dance/
~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Templates/Edit/Generators/Elegant Dance/
```

Resolve はテンプレートの追加をホットリロードするので、置けば Effects ライブラリの **Titles > Elegant Dance** と **Generators > Elegant Dance** にすぐ出る。ただしフォントを新しく入れた場合は、一覧が更新されないので Resolve を再起動すること。

赤い幕のクリップ（`media/curtain_open_1080.mov`）はテンプレートではないので、メディアプールに読み込んで、ロゴやタイトルの上のトラックに置く。**クリップ属性の Alpha Mode を Straight にすること。** Blender はアルファをストレートで書くので、ここを間違えると動く縁すべてに暗い縁取りが出る。

## 収録しているタイトル

| 名前 | 置きどころ | 装飾 |
|---|---|---|
| 01 Sprig | 画面中央・大 | タイトルの左右に小枝が開く |
| 02 Sprig Lower Third | 画面左下・小 | 細い罫線が引かれ、右端に小枝が開く |
| 03 Vine Divider | 画面中央・大 | 2 行の間に罫線と花が左右へ開く |
| 04 Vine Divider Corner | 画面右下・小 | 罫線と小枝（左右反転） |
| 05 Wreath | 画面中央・大 | 冠の中に 2 行を収める |

既定の文字は上段が筆記体（Snell Roundhand）で `Shall We Dance?`、下段がメインタイトル（Playfair Display）で `The Dance Party`。

## 重ねるエフェクト

映像やタイトルの上に重ねて使う。いずれも背景は透明なので、上のトラックに置いて合成モードを **Screen** か **Add** にする。

| 名前 | 内容 |
|---|---|
| 10 Curtain Reveal | 映画館の赤い幕が開く。文字も出せるが主は幕のほう |
| 20 Gold Sparkle | 金のきらきら。4 条の光を持つ星が、それぞれの周期で瞬く |
| 21 White Bubbles | 白いシャボン玉。下から上へゆっくり上がる。膜の環と照り返し付き |
| 22 Gold Bokeh | 玉ボケ。ピントの外れた光が流れて明滅する |
| 23 Falling Petals | 舞い落ちる花びら。横に揺れながら回って降りてくる |

20 番台はどれも **Amount / Size / Speed / Color** と In/Out を Inspector で変えられる。10 Curtain Reveal だけは幕専用の項目（幕の色、ひだの密度、飾り幕の有無、背景色と不透明度、文字の有無）を持つ。

作りはパーティクルではなく、粒を 1 つずつシェイプとして置いて位置と明るさを式で動かしている。パーティクルは種を変えるたびに結果が変わり、尺を変えると破綻するが、式なら尺に追従し、何度レンダーしても同じ絵になる。乱数も決まった種から引いているので、やり直しても配置は変わらない。

動きはクリップの尺で正規化してある（`comp.RenderEnd` を見る）ので、タイムライン上で尺を変えても速さの印象が変わらない。

## ロゴアニメーション

ロゴ画像を差し替えて使う。Inspector の **Logo Image** でファイルを選ぶ。差し替える前は同梱の仮ロゴが出る。

| 名前 | 系統 | 内容 |
|---|---|---|
| 30 Logo Veil | エレガント | 霞の向こうから像を結ぶ。下に細い金の罫線が左右へ伸びる |
| 31 Logo Shine | エレガント | ロゴの内側だけを金の光が横切る |
| 32 Logo Laurel | エレガント | 左右にモチーフの小枝が開く。中央は必ず空ける |
| 35 Logo Pop | 元気 | キレよく拡大して着地。光条が一瞬走る |
| 36 Logo Slide | 元気 | 横からすべって止まり、下を帯が走る |
| 40 Logo Cinematic | シネマ | 暗がりから立ち上がり、ゆっくり寄って止まる |
| 41 Logo Street | ストリート | 色収差のずれが寄り集まって像が合う |

**Logo Size / Offset X / Offset Y** で位置と大きさを決める。アクセント（罫線、帯、光条、小枝）は **Show Accent** で消せる。

映画タイトル系の寄りは In のあいだだけで止めている。止まったあとも動き続けると、上に重ねた文字が読みにくくなる。ストリート系の色収差も、寄り集まったあとは素のロゴに戻す。色が残ると素材として使いにくい。

### Loader の落とし穴

ロゴ画像は Fusion の `Loader` で読む。ここで 3 回つまずいたので記録しておく。

**1. `Clip` は Input ではない。** ファイル名は `Clips = { Clip { Filename = ... } }` という別のテーブルに入る。`Inputs` に書くと Resolve はログに 1 行残して落ちる。スクリプト API の `GetInput("Clip")` はファイル名を返すので紛らわしいが、ファイル形式の上では Input ではない。

**2. 静止画の Loader は有効範囲が 1 フレームしかない。** `GlobalOut` と `HoldLastFrame` を伸ばさないと、2 フレーム目以降は真っ黒になる。

**3. その 2 つを値として書くと、Resolve が読み込み時に 0 に戻す。** 式で与えると上書きされない。

**4. Loader の出力は画像そのものの大きさ。** 直後に `Letterbox` を置いて画面の大きさに揃えないと、Transform の数値が画像ごとに違う意味になる。

仮ロゴは `setting:/Images/logo_placeholder.png` という相対パスで参照する。`.setting` と同じ階層の `Images/` に置く必要があるので、`install.sh` と `tools/make_drfx.py` が自動で配置する。

## 装飾のモチーフ

01 から 05 は Inspector の **Motif** で装飾の形を切り替えられる。

| Motif | 形 |
|---|---|
| Laurel | 月桂樹。茎の上下に尖った葉が 1 枚ずつ |
| Tulip | チューリップ。3 枚の花弁のカップと根元の葉 |
| Sakura | 桜。5 枚の丸い花弁 |
| Rose | バラ。中心から巻く渦と、それを囲う弧の線画 |

モチーフごとに枝を 1 本ずつコンプに入れてあり、選ばれていないものは Merge の Blend が 0 になる。Blend が 0 の Merge は Fusion が上流の描画ごと省くので、4 種類入れてもレンダーが重くなるのは選ばれた 1 本だけ。

## 赤い幕

赤い幕は 2 通り用意してある。

### 3D の布シミュレーション（`blender/curtain.py`）

市販の幕素材がどう作られているかを調べたところ、3D の布シミュレーションをアルファ付きでレンダーしたものか、実物の布を黒バックで撮影したもののどちらかだった。平面を左右にずらす作りは見当たらない。実際、後述の Fusion 版では布が寄らないので立体的な開閉にならない。

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/curtain.py -- \
    --out media/curtain_hd --width 1920 --height 1080 --samples 64

ffmpeg -framerate 24 -i media/curtain_hd/curtain_%04d.png \
    -c:v prores_videotoolbox -profile:v 4444 -alpha_quality 1 \
    -pix_fmt yuva444p10le media/curtain_open_1080.mov
```

幕を 1 枚ずつひだ付きの板ポリゴンとして吊り、上端だけをピン留めして外へ寄せる。残りの頂点は布シミュレーションが引きずって畳む。上部には開かない飾り幕を別に吊り、その裾に山型のタブ（ダグドエッジ）と小さな房を下げる。背景は透明なので、Resolve では上のトラックに置くだけで下のクリップが透けて見える。閉じる動きが要るときはクリップを逆再生する。

#### ロゴを載せる前提の設計

この素材は中央にロゴや映像を重ねて使う。中央ほどひだを浅くして静かな面として空け、外側へ行くほど深くして画面の端で布の重さを見せている。ひだが中央まで立て込んでいると、載せた文字が読めない。

左右の幕は合わせ目で互いを突き抜けやすい。ひだの折りの厚みは実測 1.7 m あり、同じ平面に 2 枚置けばぶつかる。実物と同じく右の幕の内側だけを手前へ重ねるが、急に出すと中央に段差の線が出る。ロゴの位置なので、浅く広くかけて境が分からないようにしてある。

#### 階調を数値で合わせる

「重い」「ペラペラ」は目で言い合っても収束しないので、参考素材の階調を測って目標にする。

```sh
python3 tools/sweep_curtain.py --frame 14   # パラメータを振って目標との差をスコア化
```

|  | 目標 | 当初 | 現在 |
|---|---|---|---|
| 明暗比 p95/p05 | 6.7 | 1.8 | 6.5 |
| 輝度 30 未満の面積 | 83% | 1% | 71% |
| 中央値 | 15 | 55 | 17.5 |

効いた順に、ひだの深さ（0.165 → 0.56）、拡散反射を 0 回にすること、ひだをピンチプリーツにすること、主光源を硬くすること（4 m → 0.9 m）、sheen の緑青を落とすこと。効かなかったのは、ひだの面の比率と、露出だけを下げることだった。

#### 開き方

溜めてから一気に開き、行き過ぎて戻る、というアニメ的な付け方も試したが、重いベロアでやると布が振り回されて、ばらけたように見える。静かに動き出し、一定の速さで滑り、長くかけて止まるほうがエレガントに見える。行き過ぎも跳ね返りも入れていない。

### Fusion だけで作る版（`10 Curtain Reveal`）

素材ファイルを使わず、布地も飾り幕もすべて Fusion の中で作る。立体感では 3D 版に及ばないが、Inspector だけで色も尺も変えられて、素材の管理が要らない。

- 縦じわは大小 2 枚のノイズを重ね、その明るさで「影の赤」と「照りの赤」を混ぜる
- 幕は外端を支点に横方向だけ縮めながら引く
- 上部の飾り幕は裾が波打ち、縁に金のモールが入って、後ろの幕に影を落とす（**Show Valance** で消せる）
- **Background Color** と **Background Opacity** で、幕の奥の背景を指定できる。黒でも白でも好きな色にでき、不透明度 0 にすれば透明になるので、エンディングで映像の上から幕を閉じる使い方もできる
- **Show Title** のチェックを外すと文字が消える。ロゴ画像を出したいときは文字を切って、ロゴを別のクリップとして上のトラックに重ねる

`assets/sample_logo_dance_party.png` はロゴ合成の確認用サンプル。

## In / Out の仕組み

クリップの尺に追従させるため、キーフレームではなく Fusion の式で進行を出す。

```
DUR  = comp.RenderEnd - comp.RenderStart + 1
TIn  = clamp((time - comp.RenderStart) / (InPct/100 * DUR))
TOut = clamp((comp.RenderEnd - time)    / (OutPct/100 * DUR))
```

タイムライン上で尺を変えても、In / Out の割合はそのまま保たれる。チェックを外すとその区間は 1 に固定され、アニメーションが止まる。

イージングは smootherstep `t³(6t²-15t+10)`。両端が速度 0 から入るので上品に見える。ease-out 系（`1-(1-t)^n`）は出だしが速すぎて、In が短いと一瞬で出きってしまう。

要素ごとに遅らせ量（`STAGE_DELAYS`）を変えてあり、メインタイトル → 筆記体の行 → 装飾、の順に現れる。Out では逆順に消える。

## ファイル

| ファイル | 役割 |
|---|---|
| `fusionfmt.py` | Fusion 独自のテーブル形式シリアライザ |
| `engine.py` | タイミングエンジン（Ctrl ツール）と GroupOperator ビルダー |
| `parts.py` | 2 行テキスト、モチーフ、罫線、冠、赤い幕、合成 |
| `overlays.py` | 重ねるエフェクト（きらきら、シャボン玉、玉ボケ、花びら） |
| `logos.py` | ロゴアニメーション（Loader の扱いを含む） |
| `build.py` | 各テンプレートの定義と書き出し |
| `blender/curtain.py` | 赤い幕の布シミュレーションとレンダー |
| `tools/preview_motifs.py` | モチーフの形だけを PNG に描いて確かめる |

## Fusion で踏んだ落とし穴

Resolve 21.2.2 で実際に当たったもの。どれも黙って壊れるか、Resolve ごと落ちるので、再発したらここを見ること。

### sPolygon の Polyline は BezierSpline 経由でつなぐ

静的な値を `Polyline` に直接書くと、Fusion のレンダースレッドが SIGSEGV で落ちる。出荷テンプレート（`Templates.drfx`）は例外なく、キーフレームを 1 つだけ持つ `BezierSpline` を経由させている。`parts.shape_polyline` がこれを行う。

書き方に迷ったら、Resolve が同梱しているテンプレートを展開して突き合わせるのが早い。Blackmagic の著作物なのでリポジトリには入れていない。

```sh
unzip -d /tmp/drfx "/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Resources/Fusion/Templates/Templates.drfx"
```

### sDuplicate の UsePath は使わない

出荷テンプレート 900 本あまりの中に使用例が 1 つもない。花や葉の配置は Python 側でベジェ曲線を評価して焼き込む。副作用として、ひとつずつ現れる時刻をずらせる。

### ジェネレータには Image タブを必ず入れる

`sRender` を `.setting` から作ると Auto Resolution が切れた 320x240 で生成され、シェイプが 1/12 の大きさで描かれる。ドキュメントの既定値（オン）とは違う。`parts.generator_image_tab()` を必ず入れること。

### Loader は使える（以前「使えない」と書いていたのは誤り）

ここには以前「Resolve の Loader は EXR 前提で、PNG を渡すと落ちる」と書いていたが、誤診だった。落ちていたのは `Clip` を `Inputs` に書いていたため。正しい書き方は「ロゴアニメーション」の節にまとめてある。テンプレートから画像を読むことはできる。

### ID コンボは FuID で書く

`ApplyMode` や Background の `Type` のような ID コンボ／ID マルチボタンは `Input { Value = FuID { "Multiply" } }` の形。文字列をそのまま書くと入力が空になり、ツールがレンダーに失敗する。`engine.fuid()` を使う。

### 重ねたシェイプは AllowCombining を切る

既定の `AllowCombining = 1` のままだと、重ねた花弁と芯がひとつの形として塗り分けられ、中心に穴が空く。

### 幕はマスクで切ってから動かす

先に Transform でずらしてからマスクを掛けると、マスクが画面に固定されて幕が動かない。`RectangleMask` → `BrightnessContrast(MultiplyByMask)` → `Transform` の順にする。

### きらきらはノイズの閾値抜きでは作れない

FastNoise を高コントラストにして峰だけ拾う作りだと、峰の広がりがそのまま出て金色の絨毯になる。4 条の星を個別に置き、各自の周期で瞬かせるほうが、形も密度も狙いどおりになる。

### Shape 座標のフレーム上端は 0.5 ではない

Shape ツールの座標はフレーム幅が 1.0 なので、16:9 ならフレーム上端は 0.28125。0.5 と思って置くと画面外に出る。

### 金 1 色では塗りの重なりを見せられない

同じ色の形を重ねても境目が出ないので、花弁が溶けて丸い塊になる。重なりを見せたい形（バラ）は塗らずに線で描く。

## Blender で踏んだ落とし穴

### ノードもソケットも UI 言語で訳される

`nodes["Principled BSDF"]` も `inputs["Base Color"]` も、日本語 UI では引けない。変わらないのは `bl_idname` と `identifier` なので、そちらで探す。

### 4.4 以降は action.fcurves が無い

アクションがスロット構造になったので、`action.layers[].strips[].channelbags[].fcurves` をたどる。

### 寄せるだけでは裾が中央に残る

上端を縮めるだけだと、垂れた裾が振り子のように中央へ戻ってくる。束ごと画面の外まで逃がす。

## 配布する形

`.drfx` は DaVinci Resolve のテンプレート配布形式で、正体は無圧縮の ZIP。マニフェストも署名もなく、フォルダ構造だけで成立している。ダブルクリックすると Resolve が開き、テンプレート置き場へ展開される。

```sh
python3 tools/make_drfx.py        # dist/Elegant Dance Titles.drfx を作る
python3 tools/make_drfx.py --no-thumbs   # サムネイルを作らない（Resolve 不要）
```

サムネイルは Resolve に代表フレームを 1 枚書き出させて `名前.wide.png`（52×52→52×29）と `名前.wide@2x.png`（104×58）に縮める。Resolve 同梱テンプレート 116 本がこの命名なので合わせてある。

3D の幕（`media/curtain_open_1080.mov`）は Fusion テンプレートではないので `.drfx` には入らない。配布は「`.drfx`（タイトル 6 種）＋ アルファ付き ProRes の幕クリップ」の 2 点になる。

## 確認用の書き出し

```sh
python3 tools/render_previews.py              # 全部
python3 tools/render_previews.py --only 01 05 # 名前の頭で絞る
```

テンプレートごとに 1 本ずつ `preview/clips/` に書き出す。まとめて 1 本にすると、どこが何番か探すのに巻き戻すことになる。分けておけば直したものだけ見直せる。

`preview/` は Git では追跡しない。コンタクトシートは `preview/sheets/` に置いてある。

## 幕を測る

見た目の印象だけで直すと堂々めぐりになるので、連番を数字で確かめる。

```sh
python3 tools/measure_curtain.py media/curtain_hd
```

- **coverage** 頭と尻に何も起きていない区間があるか。ここで冒頭 30 フレームが完全な静止画だと分かった
- **speed** 開き幅の 1 フレームあたりの増分。一定なら抑揚が画面に出ていない。最大／最小の比が 2 倍に届かないと等速に見える
- **lag** 内側の縁が抜ける時刻を高さ別に比べる。差が大きいほど裾が遅れて引きずられている。実物の緞帳は 4〜8 フレーム
- **alpha** 半透明画素の幅と縁の画素値。Blender は**ストレートアルファ**で書くので、Resolve ではクリップ属性の Alpha Mode を Straight にする。モーションブラーを入れると縁が 20 px 程度の階調になるため、ここを間違えると動く縁すべてに暗い縁取りが出る
