"""DaVinci Resolve / Fusion の .setting ファイルを書き出すための最小シリアライザ。

Fusion の設定ファイルは Lua のテーブルリテラルに近い独自形式を使う。
ここでは Python の値をその形式に変換するだけの機能を持つ。

  Node("TextPlus", {...})      -> TextPlus { ... }
  Ordered({...})               -> ordered() { ... }
  Raw("time * 2")              -> そのまま出力
"""

from __future__ import annotations

import re

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class Raw(str):
    """エスケープせずそのまま出力する文字列。"""


class Ordered(dict):
    """`ordered() { ... }` として出力される辞書。"""


class Table:
    """位置指定の要素と名前付きフィールドが混ざったテーブル。

    Fusion のキーフレームは `{ 0, Flags = {...}, Value = ... }` のように
    最初の要素だけ名前なしで書く。
    """

    __slots__ = ("items", "fields")

    def __init__(self, items, fields=None, **kw):
        self.items = list(items)
        self.fields: dict = dict(fields or {})
        self.fields.update(kw)


class Node:
    """`Ctor { ... }` 形式のコンストラクタ呼び出し。"""

    __slots__ = ("ctor", "fields")

    def __init__(self, ctor: str, fields: dict | None = None, **kw):
        self.ctor = ctor
        self.fields: dict = {}
        if fields:
            self.fields.update(fields)
        self.fields.update(kw)


def _quote(s: str) -> str:
    out = s.replace("\\", "\\\\").replace('"', '\\"')
    out = out.replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")
    return f'"{out}"'


def _num(v: float) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return repr(round(float(v), 10))


def _key(k: str) -> str:
    return k if _IDENT.match(k) else f"[{_quote(k)}]"


def dumps(value, indent: int = 0) -> str:
    """値を Fusion の設定テキストに変換する。"""
    pad = "\t" * indent
    inner = "\t" * (indent + 1)

    if isinstance(value, Raw):
        return str(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return _num(value)
    if isinstance(value, str):
        return _quote(value)
    if isinstance(value, Table):
        parts = [dumps(v, indent + 1) for v in value.items]
        parts += [
            f"{_key(str(k))} = {dumps(v, indent + 1)}" for k, v in value.fields.items()
        ]
        if not parts:
            return "{ }"
        one = "{ " + ", ".join(parts) + " }"
        if len(one) <= 110 and "\n" not in one:
            return one
        return "{\n" + inner + (",\n" + inner).join(parts) + "\n" + pad + "}"
    if isinstance(value, Node):
        if not value.fields:
            return f"{value.ctor} {{ }}"
        body = _fields(value.fields, indent + 1)
        return f"{value.ctor} {{\n{body}\n{pad}}}"
    if isinstance(value, dict):
        prefix = "ordered() " if isinstance(value, Ordered) else ""
        if not value:
            return f"{prefix}{{ }}"
        body = _fields(value, indent + 1)
        return f"{prefix}{{\n{body}\n{pad}}}"
    if isinstance(value, (list, tuple)):
        if not value:
            return "{ }"
        parts = [dumps(v, indent + 1) for v in value]
        if all(len(p) < 24 and "\n" not in p for p in parts):
            return "{ " + ", ".join(parts) + " }"
        joined = (",\n" + inner).join(parts)
        return "{\n" + inner + joined + "\n" + pad + "}"
    raise TypeError(f"serialize できない型: {type(value)!r}")


def _fields(d: dict, indent: int) -> str:
    pad = "\t" * indent
    lines = []
    for k, v in d.items():
        if isinstance(k, int):
            lines.append(f"{pad}[{k}] = {dumps(v, indent)}")
        else:
            lines.append(f"{pad}{_key(str(k))} = {dumps(v, indent)}")
    return ",\n".join(lines)


def dump_setting(tools: Ordered) -> str:
    """トップレベルの `{ Tools = ordered() { ... } }` を書き出す。"""
    return dumps({"Tools": tools}, 0) + "\n"
