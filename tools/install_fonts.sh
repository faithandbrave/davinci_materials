#!/bin/bash
# テンプレートが使うフォントを確認して、足りないものを入れる。
#
#   tools/install_fonts.sh          # 確認して、足りなければ入れる
#   tools/install_fonts.sh --check  # 確認するだけ。何も入れない
#
# Playfair Display は Google Fonts (SIL Open Font License 1.1) から取ってきて
# ~/Library/Fonts に置く。Snell Roundhand は macOS に標準で入っているもので、
# 配布物がないため、無い場合は Font Book から戻してもらう。

set -euo pipefail

CHECK_ONLY=0
[ "${1:-}" = "--check" ] && CHECK_ONLY=1

FONT_DIR="$HOME/Library/Fonts"
BASE="https://raw.githubusercontent.com/google/fonts/main/ofl/playfairdisplay"

# 入れるファイル: 置き名 と 取得元
FILES=(
  "PlayfairDisplay[wght].ttf|$BASE/PlayfairDisplay%5Bwght%5D.ttf"
  "PlayfairDisplay-Italic[wght].ttf|$BASE/PlayfairDisplay-Italic%5Bwght%5D.ttf"
)

have_family() {
  # フォント名が macOS に登録されているかを調べる
  python3 - "$1" <<'PY'
import subprocess, sys
name = sys.argv[1]
try:
    out = subprocess.run(
        ["system_profiler", "-json", "SPFontsDataType"],
        capture_output=True, text=True, timeout=120,
    ).stdout
except Exception:
    out = ""
sys.exit(0 if name.lower() in out.lower() else 1)
PY
}

report() {
  local name="$1"
  if have_family "$name"; then
    echo "  [ok]   $name"
    return 0
  fi
  echo "  [なし] $name"
  return 1
}

echo "必要なフォントを確認します"
SNELL_OK=0
PLAYFAIR_OK=0
report "Snell Roundhand" && SNELL_OK=1 || true
report "Playfair Display" && PLAYFAIR_OK=1 || true

if [ "$SNELL_OK" -eq 0 ]; then
  cat <<'MSG'

Snell Roundhand が見つかりません。macOS に標準で入っている書体で、配布物が
ないため自動では入れられません。Font Book を開いて「ファイル > 標準フォントを
復元」を実行してください。別の筆記体を使う場合は、テンプレートの Inspector の
Script Font を変えれば済みます。
MSG
fi

if [ "$PLAYFAIR_OK" -eq 1 ]; then
  echo
  echo "足りないものはありません"
  exit 0
fi

if [ "$CHECK_ONLY" -eq 1 ]; then
  echo
  echo "Playfair Display が未インストールです（--check のため何もしません）"
  exit 1
fi

echo
echo "Playfair Display を Google Fonts から入れます"
echo "  ライセンス: SIL Open Font License 1.1"
echo "  入れ先:     $FONT_DIR"

mkdir -p "$FONT_DIR"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

for entry in "${FILES[@]}"; do
  name="${entry%%|*}"
  url="${entry#*|}"
  echo "  取得中: $name"
  if ! curl -fsSL --retry 2 --max-time 120 -o "$tmp/font.ttf" "$url"; then
    echo "  取得に失敗しました: $url" >&2
    exit 1
  fi
  # 中身が本当に TrueType か、先頭 4 バイトで確かめる
  if ! python3 - "$tmp/font.ttf" <<'PY'
import sys
head = open(sys.argv[1], "rb").read(4)
sys.exit(0 if head in (b"\x00\x01\x00\x00", b"true", b"ttcf", b"OTTO") else 1)
PY
  then
    echo "  TrueType として読めないファイルでした。中止します" >&2
    exit 1
  fi
  mv "$tmp/font.ttf" "$FONT_DIR/$name"
  echo "  置きました: $FONT_DIR/$name"
done

echo
echo "入れ終わりました。DaVinci Resolve を起動したままだとフォント一覧が"
echo "更新されないので、再起動してから使ってください。"
