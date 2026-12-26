#!/bin/bash
# この素材一式を、この Mac の DaVinci Resolve に入れる。
#
#   ./install.sh              # フォントを確認してテンプレートを入れる
#   ./install.sh --check      # 何も書かずに、入るかどうかだけ見る
#   ./install.sh --drfx       # 配布用の .drfx も作る
#
# 自分の環境に入れるだけならこれで済む。人に渡すときは --drfx で
# dist/Elegant Dance Titles.drfx を作り、相手にダブルクリックしてもらう。

set -euo pipefail
cd "$(dirname "$0")"

CHECK=0
MAKE_DRFX=0
for a in "$@"; do
  case "$a" in
    --check) CHECK=1 ;;
    --drfx)  MAKE_DRFX=1 ;;
    *) echo "知らない引数: $a" >&2; exit 2 ;;
  esac
done

TEMPLATES="$HOME/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Templates/Edit"

echo "== 1. 動作環境"
python3 --version
if [ ! -d "/Applications/DaVinci Resolve/DaVinci Resolve.app" ]; then
  echo "  DaVinci Resolve が /Applications に見つかりません" >&2
  exit 1
fi
echo "  DaVinci Resolve: あり"
if pgrep -f "MacOS/Resolve" >/dev/null; then
  echo "  起動中です。入れ終えたらフォント一覧の更新のために再起動してください"
fi

echo
echo "== 2. フォント"
if [ "$CHECK" -eq 1 ]; then
  ./tools/install_fonts.sh --check || true
else
  ./tools/install_fonts.sh || true
fi

echo
echo "== 3. テンプレート（タイトルと重ねるエフェクト）"
if [ "$CHECK" -eq 1 ]; then
  echo "  入れ先: $TEMPLATES"
  python3 build.py --out "$(mktemp -d)" | sed 's/^/  /'
  echo "  （--check なので実際には入れていません）"
else
  python3 build.py | sed 's/^/  /'
  # ロゴのテンプレートは setting:/Images/... で仮ロゴを参照する
  for kind in Titles Generators; do
    d="$TEMPLATES/$kind/Elegant Dance/Images"
    [ -d "$TEMPLATES/$kind/Elegant Dance" ] || continue
    mkdir -p "$d" && cp assets/logo_placeholder.png "$d/"
  done
  echo "  入れ先: $TEMPLATES"
fi

if [ "$MAKE_DRFX" -eq 1 ]; then
  echo
  echo "== 4. 配布用パッケージ"
  python3 tools/make_drfx.py | sed 's/^/  /'
fi

cat <<'MSG'

== 使い方

タイトル
  Effects ライブラリ > Titles > Elegant Dance に 5 種類出ます。
  タイムラインに置いて、Inspector で文字・装飾のモチーフ・In/Out を変えます。

重ねるエフェクト
  Effects ライブラリ > Generators > Elegant Dance に 12 種類出ます。
  赤い幕（10）、重ねるエフェクト（20番台）、ロゴ（30〜40番台）です。
  映像やタイトルの上のトラックに置き、合成モードを Screen か Add に
  してください。Amount / Size / Speed / Color を変えられます。

赤い幕
  media/curtain_open_1080.mov をメディアプールに読み込み、タイトルやロゴの
  上のトラックに置きます。幕が開いて下のクリップが見えます。
  閉じる動きが要るときは、クリップを逆再生してください。

  ★ クリップ属性の Alpha Mode を Straight にしてください。
    Blender はアルファをストレートで書きます。モーションブラーで縁が
    20px ほどの階調になるため、ここを間違えると動く縁すべてに
    暗い縁取りが出ます。
MSG
