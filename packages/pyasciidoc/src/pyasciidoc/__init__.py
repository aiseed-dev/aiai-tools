"""pyasciidoc: a CJK-friendly AsciiDoc parser for Python, built on markdown-it-py.

Why not reuse an existing Python AsciiDoc implementation (``asciidoc`` /
``asciidoc3``)? Both are ports of the original ASCII-oriented AsciiDoc.py —
a quick smoke test shows they fail to recognize emphasis next to
Japanese/Chinese/Korean text (``*太字*と_斜体_のテスト文です`` renders as
literal asterisks/underscores, unconverted) — the same class of problem
``mdit-py-cjk-friendly`` solves for CommonMark. Patching a large, legacy,
ASCII-oriented codebase for CJK boundary rules is a bigger and riskier lift
than building AsciiDoc's (much smaller) syntax as markdown-it-py rules and
reusing its proven CJK-aware delimiter scanning (``StateInline.scanDelims``,
patched by ``mdit_py_cjk_friendly.cjk_friendly``) directly.

v0 scope (intentionally small — grows by golden-fixture-driven increments,
same discipline as mdit-py-cjk-friendly/pywashi): document/section headings
(``= Title`` .. ``====== h6``), constrained emphasis (``*strong*``,
``_em_``), comments (``// line`` and ``////`` block), admonitions as
paragraphs (``NOTE:``/``TIP:``/``IMPORTANT:``/``WARNING:``/``CAUTION:``) or
delimited blocks (``[NOTE]`` + ``====`` ... ``====``), single-level lists
(``* item`` / ``- item`` unordered, ``. item`` ordered), links
(``https://x[text]`` bracketed or bare, ``link:target[text]``), images
(block ``image::target[alt]``, inline ``image:target[alt]``), tables
(``|===`` ... ``|===``, first row is the header), quote blocks
(``[quote, author, source]`` + ``____`` ... ``____``, or bare ``____``),
footnotes (``footnote:[text]``), roles (block ``[.name]`` applied to
the following paragraph, open-block ``[.name]`` + ``--`` ... ``--`` for
multi-paragraph content, inline ``[.name]#text#``), nested lists
(``**``/``..`` marker repetition, five levels), thematic breaks
(``'''`` -> ``<hr>``), and listing/literal
blocks (``----`` ... ``----``, rendered verbatim with no inline parsing —
for code examples containing ``*``/``_``/``:`` that would otherwise be
misread as emphasis or a macro). CommonMark's own ``[text](url)`` /
``![alt](src)`` / ``<autolink>`` are disabled (not AsciiDoc syntax, and
their label-scanning machinery was the attack surface for a hang — see
CHANGELOG 0.4.1); backticks (constrained monospace, which happens to match
AsciiDoc's own syntax) and HTML entities are kept. Emphasis content is
inline-parsed recursively (code/links/footnotes inside ``*bold*`` work).
Unconstrained emphasis (``**can be mid-word**``), cell-spanning tables,
include, cross-references, and indexes are not implemented yet.

Usage::

    from pyasciidoc import render
    render("= 表題\\n\\nこれは*重要*です。\\n")
    # -> '<h1>表題</h1>\\n<p>これは<strong>重要</strong>です。</p>\\n'
"""

from __future__ import annotations

import re

from markdown_it import MarkdownIt
from markdown_it.rules_block.state_block import StateBlock
from markdown_it.rules_core.state_core import StateCore
from markdown_it.rules_inline.state_inline import StateInline
from markdown_it.token import Token

from mdit_py_cjk_friendly import cjk_friendly

__version__ = "0.5.0"
__all__ = ["asciidoc", "render", "__version__"]

# ---------------------------------------------------------------------------
# 見出し: ``= Title`` (レベル1) .. ``====== h6`` (レベル6)。AsciiDocの見出しは
# CommonMarkのATX(#)と違う文字なので、markdown-it-pyの heading ルールとは
# 衝突しない(別途無効化する必要はない)。
# ---------------------------------------------------------------------------

_HEADING_RE = re.compile(r"^(=+)[ \t]+(\S.*?)[ \t]*$")


def _heading_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    line = state.src[pos:maximum]
    m = _HEADING_RE.match(line)
    if not m or len(m.group(1)) > 6:
        return False
    if silent:
        return True

    level = len(m.group(1))
    state.line = startLine + 1

    token = state.push("heading_open", f"h{level}", 1)
    token.markup = m.group(1)
    token.map = [startLine, state.line]

    token = state.push("inline", "", 0)
    token.content = m.group(2).strip()
    token.map = [startLine, state.line]
    token.children = []

    state.push("heading_close", f"h{level}", -1)
    return True


# ---------------------------------------------------------------------------
# コメント: ``// 行コメント`` と ``////`` 〜 ``////`` のブロックコメント。
# 出力に一切残さない(トークンを積まずstate.lineを進めるだけ)。実務文書には
# 注記・レビューコメントが要る、というユーザー指摘への対応の一部。
# ---------------------------------------------------------------------------

_LINE_COMMENT_RE = re.compile(r"^//(?!/)")
_BLOCK_COMMENT_DELIM_RE = re.compile(r"^/{4,}[ \t]*$")


def _comment_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    line = state.src[pos:maximum]

    if _BLOCK_COMMENT_DELIM_RE.match(line):
        if silent:
            return True
        nextLine = startLine
        while True:
            nextLine += 1
            if nextLine >= endLine:
                break
            p = state.bMarks[nextLine] + state.tShift[nextLine]
            m = state.eMarks[nextLine]
            if _BLOCK_COMMENT_DELIM_RE.match(state.src[p:m]):
                nextLine += 1
                break
        state.line = nextLine
        return True

    if _LINE_COMMENT_RE.match(line):
        if silent:
            return True
        state.line = startLine + 1
        return True

    return False


# ---------------------------------------------------------------------------
# admonition(注記): ``NOTE: text`` .. ``CAUTION: text`` で始まる段落を
# <div class="admonition {label}"><p class="admonition-label">LABEL</p>
# <p>text</p></div> にする。中身は通常の段落と同じくインライン解析される
# (CJK対応の強調も効く)。段落の続き行(空行までの複数行)も本文に含める。
# ---------------------------------------------------------------------------

_ADMONITION_LABELS = ("NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION")
_ADMONITION_RE = re.compile(r"^(" + "|".join(_ADMONITION_LABELS) + r"):[ \t]+(\S.*)$")


def _admonition_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    line = state.src[pos:maximum]
    m = _ADMONITION_RE.match(line)
    if not m:
        return False
    if silent:
        return True

    label = m.group(1)
    lines = [m.group(2)]

    nextLine = startLine + 1
    lineMax = state.lineMax
    while nextLine < lineMax and not state.isEmpty(nextLine):
        p = state.bMarks[nextLine] + state.tShift[nextLine]
        mx = state.eMarks[nextLine]
        lines.append(state.src[p:mx])
        nextLine += 1

    content = "\n".join(lines).strip()
    state.line = nextLine

    token = state.push("admonition_open", "div", 1)
    token.attrs = {"class": f"admonition {label.lower()}"}
    token.markup = label
    token.map = [startLine, state.line]

    state.push("admonition_label_open", "p", 1).attrs = {"class": "admonition-label"}
    label_token = state.push("inline", "", 0)
    label_token.content = label
    label_token.children = []
    state.push("admonition_label_close", "p", -1)

    state.push("paragraph_open", "p", 1)
    inline_token = state.push("inline", "", 0)
    inline_token.content = content
    inline_token.children = []
    inline_token.map = [startLine, state.line]
    state.push("paragraph_close", "p", -1)

    state.push("admonition_close", "div", -1)
    return True


# ---------------------------------------------------------------------------
# リスト: ``* item``/``- item`` は箇条書き、``. item`` は番号付き。連続する
# 行をまとめて<ul>/<ol>にする。各項目の中身は通常どおりインライン解析される
# (CJK対応の強調も効く)。``*text*``(行頭でも直後に空白が無ければ強調)と
# 衝突しないよう、マーカーの直後に空白必須で判定する。
#
# 入れ子はAsciiDoc流のマーカー反復で表す: ``**``=2階層目の箇条書き、
# ``..``=2階層目の番号付き(5階層まで)。``-`` は1階層目専用(AsciiDocの仕様
# どおり反復による深化はしない)。深い項目は直前の<li>の中に子リストとして
# 入る。website記事コーパスの実測(ネストリスト29ファイル)に対応。
# ---------------------------------------------------------------------------

_UL_ITEM_RE = re.compile(r"^(\*{1,5}|-)[ \t]+(\S.*)$")
_OL_ITEM_RE = re.compile(r"^(\.{1,5})[ \t]+(\S.*)$")


def _emit_list(
    state: StateBlock, items: list[list], i: int, depth: int
) -> int:
    """items[i] を先頭に、depth 階層のリスト1つ分のトークンを積む。
    このリストに属さない最初の項目の添字を返す(呼び出し側が続きを処理)。"""
    tag = "ol" if items[i][1] else "ul"
    state.push(f"{tag}_open", tag, 1)
    while i < len(items) and items[i][0] >= depth:
        if items[i][0] > depth:
            # 親のliを経ずに深い項目が来た(通常は下のli内再帰で処理済み)。
            # 兄弟としてその深さのリストを開いて吸収する(保険)。
            i = _emit_list(state, items, i, items[i][0])
            continue
        if items[i][1] != (tag == "ol"):
            break  # 同じ深さで ol/ul が切り替わった: 閉じて呼び出し側で再開
        state.push("list_item_open", "li", 1)
        item_token = state.push("inline", "", 0)
        item_token.content = items[i][2]
        item_token.children = []
        i += 1
        if i < len(items) and items[i][0] > depth:
            i = _emit_list(state, items, i, items[i][0])
        state.push("list_item_close", "li", -1)
    state.push(f"{tag}_close", tag, -1)
    return i


def _list_rule(state: StateBlock, startLine: int, endLine: int, silent: bool) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    line = state.src[pos:maximum]

    if not (_UL_ITEM_RE.match(line) or _OL_ITEM_RE.match(line)):
        return False
    if silent:
        return True

    # [深さ, 番号付きか, 本文] の列に読み下す。項目でない行のうち、
    # インデントされた行は直前項目の折返し(principal text の継続。
    # Asciidoctor と同じく1項目が複数行に渡れる)として連結する。
    # インデントの無い非項目行はリストの終わり。連結は "\n" で行い、
    # インライン解析の softbreak として扱わせる——CJK に隣接する改行の
    # 空白抑制(cjk_friendly)がそのまま効く。
    items: list[list] = []  # [depth, is_ordered, text]
    nextLine = startLine
    lineMax = state.lineMax
    while nextLine < lineMax and not state.isEmpty(nextLine):
        p = state.bMarks[nextLine] + state.tShift[nextLine]
        mx = state.eMarks[nextLine]
        text = state.src[p:mx]
        um = _UL_ITEM_RE.match(text)
        om = None if um else _OL_ITEM_RE.match(text)
        if um:
            marker = um.group(1)
            items.append([1 if marker == "-" else len(marker), False, um.group(2)])
        elif om:
            items.append([len(om.group(1)), True, om.group(2)])
        elif items and state.tShift[nextLine] > 0:
            items[-1][2] += "\n" + text
        else:
            break
        nextLine += 1

    state.line = nextLine

    i = 0
    while i < len(items):
        i = _emit_list(state, items, i, items[i][0])
    return True


# ---------------------------------------------------------------------------
# 強調(制約あり形のみ・v0): 単一 ``*text*`` -> strong、単一 ``_text_`` -> em。
# CommonMarkと意味が逆(CommonMarkは単一*/_がem、**/__がstrong)なので、
# markdown-it-py既定の emphasis ルールはAsciiDocモードでは無効化する。
# 境界判定(前後がCJK/約物/空白かどうか)は state.scanDelims を再利用する
# (mdit_py_cjk_friendly.cjk_friendly でCJK対応済みのもの)。制約なし形
# (``**語の途中でも**成立``)はv0では未対応。
# ---------------------------------------------------------------------------


def _make_emphasis_rule(marker: str, tag: str):
    def rule(state: StateInline, silent: bool) -> bool:
        src = state.src
        start = state.pos
        if src[start] != marker:
            return False
        # marker自体の連続数を見る(**/__のような二重は制約なし形＝v0未対応)。
        # 直前の文字も同じmarkerなら、この位置は連続の途中(**の2文字目等)
        # なので単独markerとして扱わない。
        if start > 0 and src[start - 1] == marker:
            return False
        maximum = state.posMax
        run_end = start
        while run_end < maximum and src[run_end] == marker:
            run_end += 1
        if run_end - start != 1:
            return False

        opening = state.scanDelims(start, marker == "*")
        if not opening.can_open:
            return False

        pos = start + 1
        while pos < maximum:
            if src[pos] == marker and src[pos - 1] != marker:
                run_end2 = pos
                while run_end2 < maximum and src[run_end2] == marker:
                    run_end2 += 1
                if run_end2 - pos == 1:
                    closing = state.scanDelims(pos, marker == "*")
                    if closing.can_close:
                        break
            if src[pos] == "\n":
                return False
            pos += 1
        else:
            return False

        inner = src[start + 1 : pos]
        if not inner:
            return False
        if silent:
            state.pos = pos + 1
            return True

        state.push(f"{tag}_open", tag, 1)
        # 中身も通常どおりインライン解析する(強調の中のコード・リンク・
        # 脚注などが生のまま出ていた0.5.0までの制限を解消)。markdown-it-py
        # の inline.parse は新しい state で子トークン列を返すので、
        # そのまま現在のトークン列に連結すればレンダラが処理できる。
        inner_tokens = state.md.inline.parse(inner, state.md, state.env, [])
        state.tokens.extend(inner_tokens)
        state.push(f"{tag}_close", tag, -1)
        state.pos = pos + 1
        return True

    return rule


# ---------------------------------------------------------------------------
# リンク・画像(インライン): ``https://x[text]``(角括弧付き自動リンク)・
# 裸の ``https://x``(角括弧なし自動リンク)・``link:target[text]``
# (汎用マクロ。URLでない対象にも使う)・``image:target[alt]``
# (インライン画像)。
#
# いずれも「キーワード + ``:``」の形で、``:`` はmarkdown-it-pyの
# text ルールの終端文字集合に含まれる(拡張用に予約されている)ため、
# ``:`` の位置でルールが呼ばれた時点では直前の "https"/"link"/"image" は
# まだ ``state.pending``(未確定のプレーンテキストの溜め置き)に入って
# いるだけでトークン化されていない。そこで markdown-it-py 本体の
# linkify ルールと同じ手法(pending の末尾をキーワードとして正規表現で
# 検出し、マッチした分だけ pending を切り詰める)を使う。
# ---------------------------------------------------------------------------

_KEYWORD_RE = re.compile(r"(?:^|[^A-Za-z])([A-Za-z]+)$")
_BRACKET_TARGET_RE = re.compile(r"^(\S+?)\[(.*?)\]")
_BRACKET_ONLY_RE = re.compile(r"^\[(.*?)\]")
_URL_BODY_RE = re.compile(r"""//[^\s<>"'\[\]]+""")
_URL_TRAILING_PUNCT = ").,;:!?'\"、。」』】）"


def _ascii_prefix(s: str) -> str:
    """先頭から、URLに使えるASCII印字文字が続く部分だけを返す。URLは
    事実上ASCIIなので、直後に空白なしで和文が続いてもそこで止める
    (『https://example.com/を見て』のような文で和文まで飲み込まない)。"""
    i = 0
    while i < len(s) and 0x21 <= ord(s[i]) <= 0x7E:
        i += 1
    return s[:i]


def _rstrip_url_punct(body: str) -> str:
    """裸URLの文末の句読点・括弧を取り除く。ただし対応する開き括弧が
    URL内にある場合の ``)`` は保持する(Wikipedia形式
    ``…/wiki/Iron_(mineral)`` を壊さないため——閉じ括弧の数が開き括弧の
    数を超えない限り、その ``)`` はURL自身の一部と判断する)。"""
    while body and body[-1] in _URL_TRAILING_PUNCT:
        if body[-1] == ")" and body.count("(") >= body.count(")"):
            break
        body = body[:-1]
    return body


def _push_link(state: StateInline, url: str, text: str) -> None:
    token = state.push("link_open", "a", 1)
    token.attrs = {"href": url}
    # リンクテキストもインライン解析する(`code`や*強調*入りのリンク文字列
    # が生のまま出ないように)。テキストがURLそのもの(裸リンク・text省略)の
    # ときは解析すると自動リンクが再帰して<a>が入れ子になるので、素のまま。
    if text and text != url:
        state.tokens.extend(state.md.inline.parse(text, state.md, state.env, []))
    else:
        t = state.push("text", "", 0)
        t.content = text
    state.push("link_close", "a", -1)


def _push_inline_image(state: StateInline, target: str, alt: str) -> None:
    img = state.push("image", "img", 0)
    img.attrs = {"src": target}
    img.children = [Token("text", "", 0, content=alt)]


def _urlish_rule(state: StateInline, silent: bool) -> bool:
    """markdown-it-py の規約: silent=True で True を返すインラインルールは
    必ず state.pos を進めなければならない(parseLinkLabel が呼ぶ skipToken
    はルールを信用して pos を進めた前提で while ループを回すため、進めずに
    True を返すと pos が動かないまま無限ループする——CommonMark の link/
    image ルールが有効な間、`[` の直後にこのルールが発火する語句が来ると
    実際に踏んだ不具合)。そのため各分岐は「進める量(end)」を先に確定させ、
    非silentと同じ量を silent でも必ず state.pos に反映してから返す。
    """
    src = state.src
    pos = state.pos
    if src[pos] != ":":
        return False
    m = _KEYWORD_RE.search(state.pending)
    if not m:
        return False
    keyword = m.group(1)
    rest = src[pos + 1 :]

    if keyword in ("link", "image"):
        bm = _BRACKET_TARGET_RE.match(rest)
        if not bm:
            return False
        # `:` で始まる target は不成立(本文のまま)。ブロックマクロ形
        # `image::a[x]` が(ブロック側の不成立などで)段落として流れて
        # きたとき、インライン側が `:a` を target に立ててしまうのを防ぐ。
        if bm.group(1).startswith(":"):
            return False
        # 危険スキーム(javascript:/vbscript:/file:/data:。data:image は許可)
        # はリンク化せず本文のまま残す。判定は markdown-it-py 本体の
        # CommonMark link ルールと同じ md.validateLink に委譲する——
        # ここを通さず token.attrs に直接入れていたのが XSS 経路だった。
        # silent と非silent で判定が食い違うと pos 規約が崩れるため、
        # silent 分岐より前で判定する。
        if not state.md.validateLink(bm.group(1)):
            return False
        end = pos + 1 + bm.end()
        if silent:
            state.pos = end
            return True
        target, text = bm.group(1), bm.group(2)
        state.pending = state.pending[: -len(keyword)]
        if keyword == "link":
            _push_link(state, target, text or target)
        else:
            _push_inline_image(state, target, text)
        state.pos = end
        return True

    if keyword in ("http", "https"):
        um = _URL_BODY_RE.match(rest)
        if not um:
            return False
        body = _ascii_prefix(um.group(0))
        if len(body) <= 2:  # "//" だけではURLにならない
            return False
        after = rest[len(body) :]
        # 角括弧が閉じている場合だけテキスト付きリンクにする。開いたが
        # 閉じない(``https://x[unclosed``)場合はここで諦めず、下の
        # 裸URL扱いにフォールバックする——閉じ括弧が無いからといって
        # URL自体までリンクにしないのは行き過ぎ(修正前の不具合)。
        bm = _BRACKET_ONLY_RE.match(after) if after.startswith("[") else None
        if bm:
            end = pos + 1 + len(body) + bm.end()
            if silent:
                state.pos = end
                return True
            url = f"{keyword}:{body}"
            text = bm.group(1) or url
            state.pending = state.pending[: -len(keyword)]
            _push_link(state, url, text)
            state.pos = end
            return True

        # 裸のURL: 文末の句読点・括弧はリンクに含めない(対応する開き括弧が
        # ある場合は例外。_rstrip_url_punct 参照)
        trimmed = _rstrip_url_punct(body)
        if len(trimmed) <= 2:
            return False
        end = pos + 1 + len(trimmed)
        if silent:
            state.pos = end
            return True
        url = f"{keyword}:{trimmed}"
        state.pending = state.pending[: -len(keyword)]
        _push_link(state, url, url)
        state.pos = end
        return True

    if keyword == "footnote":
        fm = _BRACKET_ONLY_RE.match(rest)
        if not fm or not fm.group(1):
            return False
        end = pos + 1 + fm.end()
        if silent:
            state.pos = end
            return True
        state.pending = state.pending[: -len(keyword)]
        _push_footnote(state, fm.group(1))
        state.pos = end
        return True

    return False


# ---------------------------------------------------------------------------
# ハード改行: 行末の `` +``(空白+プラス)で段落内に <br> を入れる
# (AsciiDoc 標準構文)。CJK 隣接の softbreak は cjk_friendly が空白ごと
# 消すため、意図的な行分け(住所・チェーン図・詩など)はこの構文で表す。
# ---------------------------------------------------------------------------


def _hardbreak_rule(state: StateInline, silent: bool) -> bool:
    pos = state.pos
    if pos >= state.posMax or state.src[pos] != "\n":
        return False
    if not state.pending.endswith(" +"):
        return False
    if silent:
        state.pos = pos + 1
        return True
    state.pending = state.pending[:-2].rstrip()
    state.push("hardbreak", "br", 0)
    pos += 1
    maximum = state.posMax
    while pos < maximum and state.src[pos] == " ":
        pos += 1
    state.pos = pos
    return True


# ---------------------------------------------------------------------------
# 画像(ブロックマクロ): ``image::target[alt]`` は単独行で完結する。
# <div class="imageblock"><div class="content"><img></div></div> にする。
# 属性リストの最初の属性をaltとして使う(width等の追加属性はv0未対応)。
# 最初の属性が二重引用符で始まる場合はその中身(カンマを含んでよい)を
# altにする——``image::a.svg["x, y"]`` のaltが``"x``に化けないように。
# ---------------------------------------------------------------------------

_IMAGE_BLOCK_RE = re.compile(r"^image::(\S+)\[(.*?)\][ \t]*$")


def _first_attr(s: str) -> str:
    """属性リストの最初の1つを返す。二重引用符で始まる場合は引用符の
    中身をカンマ込みでそのまま返し、そうでなければ最初のカンマまで。"""
    s = s.strip()
    if s.startswith('"'):
        end = s.find('"', 1)
        if end != -1:
            return s[1:end]
    return s.split(",", 1)[0].strip()


def _image_block_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    line = state.src[pos:maximum]
    m = _IMAGE_BLOCK_RE.match(line)
    if not m:
        return False
    # インライン側(_urlish_rule)と同じ危険スキーム遮断。不成立なら
    # 行ごと paragraph に落ちて本文のまま表示される。
    if not state.md.validateLink(m.group(1)):
        return False
    if silent:
        return True

    target = m.group(1)
    alt = _first_attr(m.group(2))
    state.line = startLine + 1

    token = state.push("imageblock_open", "div", 1)
    token.attrs = {"class": "imageblock"}
    token.map = [startLine, state.line]
    state.push("imageblock_content_open", "div", 1).attrs = {"class": "content"}
    img = state.push("image", "img", 0)
    img.attrs = {"src": target}
    img.children = [Token("text", "", 0, content=alt)]
    state.push("imageblock_content_close", "div", -1)
    state.push("imageblock_close", "div", -1)
    return True


# ---------------------------------------------------------------------------
# 脚注: ``footnote:[本文]``。本文中には参照番号(上付き+アンカーリンク)を
# 残し、脚注そのものの一覧は文書末に集約する。集約は markdown-it-py の
# core ルール(inlineの後)で行う——インライン解析が終わって初めて
# footnote:[...] が何個あったか(state.env["footnotes"])が確定するため。
# ---------------------------------------------------------------------------

_FOOTNOTE_BACKREF = "↩"  # ↩


def _push_footnote(state: StateInline, text: str) -> None:
    notes = state.env.setdefault("footnotes", [])
    notes.append(text)
    n = len(notes)
    state.push("footnote_ref_open", "sup", 1).attrs = {"class": "footnote"}
    a = state.push("link_open", "a", 1)
    a.attrs = {"id": f"fnref-{n}", "href": f"#fn-{n}"}
    t = state.push("text", "", 0)
    t.content = str(n)
    state.push("link_close", "a", -1)
    state.push("footnote_ref_close", "sup", -1)


def _footnotes_core_rule(state: StateCore) -> None:
    notes = list(state.env.get("footnotes") or [])
    if not notes:
        return

    state.tokens.append(Token("footnotes_open", "div", 1, attrs={"class": "footnotes"}))
    state.tokens.append(Token("footnotes_list_open", "ol", 1))
    for i, text in enumerate(notes, start=1):
        state.tokens.append(
            Token("footnote_item_open", "li", 1, attrs={"id": f"fn-{i}"})
        )
        children = state.md.inline.parse(text, state.md, state.env, [])
        children.append(Token("text", "", 0, content=" "))
        children.append(
            Token(
                "link_open",
                "a",
                1,
                attrs={"href": f"#fnref-{i}", "class": "footnote-backref"},
            )
        )
        children.append(Token("text", "", 0, content=_FOOTNOTE_BACKREF))
        children.append(Token("link_close", "a", -1))
        inline = Token("inline", "", 0, content=text)
        inline.children = children
        state.tokens.append(inline)
        state.tokens.append(Token("footnote_item_close", "li", -1))
    state.tokens.append(Token("footnotes_list_close", "ol", -1))
    state.tokens.append(Token("footnotes_close", "div", -1))


# ---------------------------------------------------------------------------
# 区切りブロック(表・admonitionブロック形・引用ブロック形)の共通部品。
#
# 3つとも「開始行の次から、対応する閉じデリミタ行を探す」という同じ
# while ループを持っていた(表・admonitionブロック・引用ブロックの3箇所。
# コメントの閉じ ``////`` 探索は別物——コメントは中身を一切解釈せず
# 常に最初の ``////`` で閉じるのが正しい動作なので、下記のフェンス/
# コメント読み飛ばしを混ぜる対象ではなく、そのまま独立させてある)。
#
# ここを一本化したうえで、``` フェンスと ////ブロックコメントの中は
# 判定から除外する処理を1箇所だけに入れる——admonition/引用ブロックの
# 閉じデリミタ(====/____)が、コード例やコメントの中に同じ記号列を
# 含む技術文書で誤って早期発火し、本文が壊れる/消える不具合があった。
# ---------------------------------------------------------------------------

_FENCE_OPEN_RE = re.compile(r"^(`{3,}|~{3,})")


def _find_closing_line(
    state: StateBlock, fromLine: int, lineMax: int, delim_re: re.Pattern
) -> int:
    """fromLine から lineMax の手前までの範囲で、delim_re にマッチする
    最初の行を探して返す(見つからなければ lineMax=「閉じずに文書末まで
    消費する」)。``` /~~~ フェンスと ////ブロックコメントの中の行は、
    delim_re と同じ記号列を含んでいても判定対象から除外する。
    """
    in_fence = False
    fence_marker = ""
    in_comment = False
    line = fromLine
    while line < lineMax:
        p = state.bMarks[line] + state.tShift[line]
        e = state.eMarks[line]
        text = state.src[p:e]

        if in_fence:
            stripped = text.strip()
            ch = fence_marker[0]
            if stripped and set(stripped) <= {ch} and len(stripped) >= len(fence_marker):
                in_fence = False
            line += 1
            continue
        if in_comment:
            if _BLOCK_COMMENT_DELIM_RE.match(text):
                in_comment = False
            line += 1
            continue

        fm = _FENCE_OPEN_RE.match(text)
        if fm:
            in_fence = True
            fence_marker = fm.group(1)
            line += 1
            continue
        if _BLOCK_COMMENT_DELIM_RE.match(text):
            in_comment = True
            line += 1
            continue

        if delim_re.match(text):
            return line
        line += 1
    return lineMax


def _tokenize_within(state: StateBlock, begin: int, end: int) -> None:
    """[begin, end) をブロックとして再帰的に解釈する
    (``state.md.block.tokenize``。blockquote等の既定ルールと同じ手法)。

    paragraphルールは渡されたendLineを無視しstate.lineMaxまで先読みする
    (markdown-it-py本体の仕様)ため、呼び出しの間だけstate.lineMaxをend
    に絞る——絞らないと段落の継続判定が閉じデリミタより先まで食い込む
    (実装時に実際に踏んだ不具合)。例外が起きても確実に復元するよう
    try/finallyで囲む。
    """
    oldLineMax = state.lineMax
    state.lineMax = end
    try:
        state.md.block.tokenize(state, begin, end)
    finally:
        state.lineMax = oldLineMax


# ---------------------------------------------------------------------------
# 表: ``|===`` 〜 ``|===`` で囲むブロック。1行目=ヘッダー行(<th>)、
# 以降=本文行(<td>)。各行は先頭の ``|`` の直後がセルの始まりで、以後は
# ``|`` 区切り(先頭の空セグメントは捨てる)。セル結合・複数行セル・
# 列指定([cols=...])は非対応(v0では不要。必要になったら拡張)。
# ---------------------------------------------------------------------------

_TABLE_DELIM_RE = re.compile(r"^\|===[ \t]*$")


def _split_table_row(line: str) -> list[str]:
    # セル区切りは「直前がバックスラッシュでない | 」だけ。`\|` はセル内の
    # リテラルなパイプ（標準AsciiDocの流儀）。分割後に `\|` → `|` へ戻す。
    cells = re.split(r"(?<!\\)\|", line)
    if cells and cells[0].strip() == "":
        cells = cells[1:]
    return [c.strip().replace("\\|", "|") for c in cells]


def _push_table_row(state: StateBlock, cells: list[str], cell_tag: str) -> None:
    state.push("tr_open", "tr", 1)
    for c in cells:
        state.push(f"{cell_tag}_open", cell_tag, 1)
        cell_token = state.push("inline", "", 0)
        cell_token.content = c
        cell_token.children = []
        state.push(f"{cell_tag}_close", cell_tag, -1)
    state.push("tr_close", "tr", -1)


def _table_rule(state: StateBlock, startLine: int, endLine: int, silent: bool) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    if not _TABLE_DELIM_RE.match(state.src[pos:maximum]):
        return False
    if silent:
        return True

    lineMax = state.lineMax
    closeLine = _find_closing_line(state, startLine + 1, lineMax, _TABLE_DELIM_RE)

    rows: list[list[str]] = []
    for nextLine in range(startLine + 1, closeLine):
        p = state.bMarks[nextLine] + state.tShift[nextLine]
        e = state.eMarks[nextLine]
        line = state.src[p:e]
        if not line.strip():
            continue
        if line.startswith("|"):
            rows.append(_split_table_row(line))
        elif rows:
            # ``|`` で始まらない行は直前セルへの継続(折返し)として連結
            # する——Asciidoctorのセルは次の``|``か空行までが1セル。
            # 独立した行や偽のヘッダーにしない(修正前の不具合)
            rows[-1][-1] = f"{rows[-1][-1]}\n{line.strip()}"
        # rows が空(先頭行が``|``で始まらない)場合は継続先が無いので
        # 捨てる——偽のヘッダー行を作るより安全
    state.line = min(closeLine + 1, lineMax)

    if not rows:
        return True  # 空の表は何も出力しない

    token = state.push("table_open", "table", 1)
    token.map = [startLine, state.line]
    state.push("thead_open", "thead", 1)
    _push_table_row(state, rows[0], "th")
    state.push("thead_close", "thead", -1)
    if len(rows) > 1:
        state.push("tbody_open", "tbody", 1)
        for row in rows[1:]:
            _push_table_row(state, row, "td")
        state.push("tbody_close", "tbody", -1)
    state.push("table_close", "table", -1)
    return True


# ---------------------------------------------------------------------------
# リスト(コード)ブロック: ``----`` 〜 ``----``(4つ以上の-)で囲んだ範囲は
# 中身を一切解釈せず(インライン解析なし)、``<pre><code>``にそのまま出す。
# コメント・admonition/引用ブロックの閉じデリミタ探索(_find_closing_line)
# とは違い、フェンス/コメントの読み飛ばしは行わない——リストブロック自身が
# 「中身を一切解釈しない」区間そのものなので、コメント風の行(``////``)が
# 混ざっていても構造としては変わらず、最初に出てきた``----``で閉じるのが
# 正しい(``////``ブロックコメントの閉じ探索と同じ考え方)。
# 技術文書のコマンド例・コード例に``*``/``_``/``:``等を含む場合、
# 制約あり強調やurlish等のインライン構文に誤爆されないようにするための
# ものなので、これらの記号を含む例をそのまま出せることが目的。
# ---------------------------------------------------------------------------

_LISTING_DELIM_RE = re.compile(r"^-{4,}[ \t]*$")


def _listing_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    if not _LISTING_DELIM_RE.match(state.src[pos:maximum]):
        return False
    if silent:
        return True

    lineMax = state.lineMax
    nextLine = startLine + 1
    while nextLine < lineMax:
        p = state.bMarks[nextLine] + state.tShift[nextLine]
        e = state.eMarks[nextLine]
        if _LISTING_DELIM_RE.match(state.src[p:e]):
            break
        nextLine += 1
    contentEnd = nextLine
    resumeLine = min(nextLine + 1, lineMax)

    lines = [
        state.src[state.bMarks[i] + state.tShift[i] : state.eMarks[i]]
        for i in range(startLine + 1, contentEnd)
    ]
    content = ("\n".join(lines) + "\n") if lines else ""
    state.line = resumeLine

    token = state.push("code_block", "code", 0)
    token.content = content
    token.map = [startLine, resumeLine]
    return True


# ---------------------------------------------------------------------------
# 区切り線(thematic break): ``'''``(3つ以上のアポストロフィのみの行)を
# ``<hr>`` にする。CommonMarkの ``---``/``***``/``___`` は引用ブロック
# (``____``)等と衝突するため無効化してある(asciidoc()参照)ので、
# AsciiDoc自身の区切り線構文をここで提供する。
# ---------------------------------------------------------------------------

_HR_RE = re.compile(r"^'{3,}[ \t]*$")


def _hr_rule(state: StateBlock, startLine: int, endLine: int, silent: bool) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    if not _HR_RE.match(state.src[pos:maximum]):
        return False
    if silent:
        return True
    state.line = startLine + 1
    token = state.push("hr", "hr", 0)
    token.markup = "'''"
    token.map = [startLine, state.line]
    return True


# ---------------------------------------------------------------------------
# admonition(ブロック形): ``[NOTE]`` の次行を ``====``(4つ以上の=)で
# 開始し、対応する ``====`` で閉じる。段落形(``NOTE: text``)と違い、
# 中身は複数段落・リスト等を許す——閉じ行までの範囲をブロックとして
# 再帰的に解釈する(``state.md.block.tokenize``。blockquote等の既定ルール
# と同じ手法)。
# ---------------------------------------------------------------------------

_ADMONITION_BLOCK_ATTR_RE = re.compile(
    r"^\[(" + "|".join(_ADMONITION_LABELS) + r")\][ \t]*$"
)
_EXAMPLE_DELIM_RE = re.compile(r"^={4,}[ \t]*$")


def _admonition_block_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    m = _ADMONITION_BLOCK_ATTR_RE.match(state.src[pos:maximum])
    if not m or startLine + 1 >= endLine:
        return False
    p2 = state.bMarks[startLine + 1] + state.tShift[startLine + 1]
    e2 = state.eMarks[startLine + 1]
    if not _EXAMPLE_DELIM_RE.match(state.src[p2:e2]):
        return False
    if silent:
        return True

    label = m.group(1)
    lineMax = state.lineMax
    contentEnd = _find_closing_line(state, startLine + 2, lineMax, _EXAMPLE_DELIM_RE)
    resumeLine = min(contentEnd + 1, lineMax)

    token = state.push("admonition_open", "div", 1)
    token.attrs = {"class": f"admonition {label.lower()}"}
    token.map = [startLine, resumeLine]
    state.push("admonition_label_open", "p", 1).attrs = {"class": "admonition-label"}
    label_token = state.push("inline", "", 0)
    label_token.content = label
    label_token.children = []
    state.push("admonition_label_close", "p", -1)

    _tokenize_within(state, startLine + 2, contentEnd)

    state.push("admonition_close", "div", -1)
    state.line = resumeLine
    return True


# ---------------------------------------------------------------------------
# 引用(ブロック形・帰属つき): ``[quote, 著者, 出典]`` の次行を ``____``
# (4つ以上の_)で開始し、対応する ``____`` で閉じる。属性行を省いた裸の
# ``____``〜``____``も帰属なしの引用として受け付ける。中身は admonition
# ブロック形と同じく再帰的に解釈する。
# ---------------------------------------------------------------------------

_QUOTE_ATTR_RE = re.compile(r"^\[quote(?:[ \t]*,(.*))?\][ \t]*$", re.IGNORECASE)
_QUOTE_DELIM_RE = re.compile(r"^_{4,}[ \t]*$")


def _quote_block_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    line = state.src[pos:maximum]

    attr_m = _QUOTE_ATTR_RE.match(line)
    if attr_m:
        if startLine + 1 >= endLine:
            return False
        p2 = state.bMarks[startLine + 1] + state.tShift[startLine + 1]
        e2 = state.eMarks[startLine + 1]
        if not _QUOTE_DELIM_RE.match(state.src[p2:e2]):
            return False
        delimLine = startLine + 1
        attrs_raw: str | None = attr_m.group(1) or ""
    elif _QUOTE_DELIM_RE.match(line):
        delimLine = startLine
        attrs_raw = None
    else:
        return False

    if silent:
        return True

    author = source = ""
    if attrs_raw is not None:
        parts = [p.strip() for p in attrs_raw.split(",")]
        if len(parts) >= 1:
            author = parts[0]
        if len(parts) >= 2:
            source = parts[1]

    lineMax = state.lineMax
    contentEnd = _find_closing_line(state, delimLine + 1, lineMax, _QUOTE_DELIM_RE)
    resumeLine = min(contentEnd + 1, lineMax)

    token = state.push("quoteblock_open", "div", 1)
    token.attrs = {"class": "quoteblock"}
    token.map = [startLine, resumeLine]
    state.push("blockquote_open", "blockquote", 1)
    _tokenize_within(state, delimLine + 1, contentEnd)
    state.push("blockquote_close", "blockquote", -1)

    if author or source:
        state.push("attribution_open", "div", 1).attrs = {"class": "attribution"}
        # cite/text は state.push() ではなく Token() 直接生成で子として積む
        # ——state.push() はブロック文脈では block=True を強制し、レンダラが
        # 開閉タグの前後に改行を入れてしまう(<cite>\nSOURCE\n</cite> のように
        # 割れる)。"inline" 型の1トークンに包めば1行にまとまる
        # (footnote一覧と同じ手当て)。
        children = []
        if source:
            children.append(Token("cite_open", "cite", 1))
            children.append(Token("text", "", 0, content=source))
            children.append(Token("cite_close", "cite", -1))
        if author:
            children.append(
                Token(
                    "text", "", 0, content=(" " if source else "") + f"— {author}"
                )
            )
        attribution_inline = state.push("inline", "", 0)
        attribution_inline.children = children
        state.push("attribution_close", "div", -1)

    state.push("quoteblock_close", "div", -1)
    state.line = resumeLine
    return True


# ---------------------------------------------------------------------------
# ロール: ブロック形 ``[.name]``(次のパラグラフに ``<div class="name">``
# を被せる。admonition段落形と同じ「空行までを本文とする」方式)と、
# インライン形 ``[.name]#text#``(``<span class="name">``)。website の
# ``:::chain``(独自ブロック)やフロントマターの生HTML(``title_html``の
# ``<span class="accent">``)を、汎用のロール機構で置き換えるためのもの
# ——ロール名(class名)は本文側で自由に決める(pyasciidoc は意味を持たない)。
# ---------------------------------------------------------------------------

_ROLE_BLOCK_ATTR_RE = re.compile(r"^\[\.([A-Za-z][A-Za-z0-9_-]*)\][ \t]*$")
_ROLE_INLINE_RE = re.compile(r"^\[\.([A-Za-z][A-Za-z0-9_-]*)\]#(.+?)#")


def _role_block_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    m = _ROLE_BLOCK_ATTR_RE.match(state.src[pos:maximum])
    if not m:
        return False

    nextLine = startLine + 1
    lineMax = state.lineMax
    if nextLine >= lineMax or state.isEmpty(nextLine):
        return False  # 適用対象の段落が無ければロール行として扱わない
    if silent:
        return True

    role = m.group(1)
    lines = []
    while nextLine < lineMax and not state.isEmpty(nextLine):
        p = state.bMarks[nextLine] + state.tShift[nextLine]
        mx = state.eMarks[nextLine]
        lines.append(state.src[p:mx])
        nextLine += 1

    content = "\n".join(lines).strip()
    state.line = nextLine

    token = state.push("role_block_open", "div", 1)
    token.attrs = {"class": role}
    token.map = [startLine, state.line]
    state.push("paragraph_open", "p", 1)
    inline_token = state.push("inline", "", 0)
    inline_token.content = content
    inline_token.children = []
    inline_token.map = [startLine + 1, state.line]
    state.push("paragraph_close", "p", -1)
    state.push("role_block_close", "div", -1)
    return True


# ロール(オープンブロック形): ``[.name]`` の次行を ``--``(ちょうど2つの
# ハイフン)で開始し、対応する ``--`` で閉じる。段落形と違い中身に複数
# 段落・リスト等を許す——閉じ行までをブロックとして再帰的に解釈する。
# ``:::highlight`` のような複数段落の独自ブロックの置き換え先。
# リストブロック(``----``=4つ以上)とは桁数で区別される。

_OPEN_BLOCK_DELIM_RE = re.compile(r"^--[ \t]*$")


def _role_open_block_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    m = _ROLE_BLOCK_ATTR_RE.match(state.src[pos:maximum])
    if not m or startLine + 1 >= state.lineMax:
        return False
    p2 = state.bMarks[startLine + 1] + state.tShift[startLine + 1]
    e2 = state.eMarks[startLine + 1]
    if not _OPEN_BLOCK_DELIM_RE.match(state.src[p2:e2]):
        return False
    if silent:
        return True

    role = m.group(1)
    lineMax = state.lineMax
    contentEnd = _find_closing_line(state, startLine + 2, lineMax, _OPEN_BLOCK_DELIM_RE)
    resumeLine = min(contentEnd + 1, lineMax)

    token = state.push("role_block_open", "div", 1)
    token.attrs = {"class": role}
    token.map = [startLine, resumeLine]
    _tokenize_within(state, startLine + 2, contentEnd)
    state.push("role_block_close", "div", -1)
    state.line = resumeLine
    return True


def _role_inline_rule(state: StateInline, silent: bool) -> bool:
    src = state.src
    start = state.pos
    if src[start] != "[":
        return False
    m = _ROLE_INLINE_RE.match(src[start:])
    if not m:
        return False
    if silent:
        state.pos = start + m.end()
        return True

    role, text = m.group(1), m.group(2)
    token = state.push("role_inline_open", "span", 1)
    token.attrs = {"class": role}
    t = state.push("text", "", 0)
    t.content = text
    state.push("role_inline_close", "span", -1)
    state.pos = start + m.end()
    return True


def asciidoc(md: MarkdownIt) -> None:
    """``MarkdownIt().use(asciidoc)`` — AsciiDoc構文(v0: 見出し・コメント・
    admonition・リスト・制約あり強調・リンク・画像・表・引用・脚注・ロール・
    リストブロック)。

    CJK対応(見出し直後・強調の前後に全角文字があっても壊れない)のため、
    内部で ``mdit_py_cjk_friendly.cjk_friendly`` を有効にする(scanDelimsの
    CJK境界判定を使うため必須)。
    """
    cjk_friendly(md)
    md.inline.ruler.disable(["emphasis"])
    # CommonMark既定のlistルールはAsciiDoc流の番号付き(裸の".")を認識せず、
    # かつ*/-の判定・ネスト仕様がAsciiDocと異なる(実測で発覚: ad_listを
    # 登録し忘れていた間、既定listルールが*/-を横取りしていた)。丸ごと
    # 無効化してこちらのシンプルなv0ルールに一本化する。
    # lheading(setext見出し。直前行+`====`/`----`の下線)とhr(`***`/`---`/
    # `___`の罫線)もAsciiDocには無い構文で、しかもadmonitionブロック形
    # (`====`)・引用ブロック形(`____`)の区切り行を横取りしてしまう
    # (実測で発覚: `====`がlheadingに、`____`がhrに奪われ、直前行が
    # 見出しになる/罫線に化けるという壊れ方をした)。AsciiDoc自身の見出し
    # は`= Title`(ad_heading)、罫線は非対応(v0)なので丸ごと無効化する。
    md.block.ruler.disable(["list", "lheading", "hr"])
    # CommonMarkのlink([text](url))・image(![alt](src))・autolink
    # (<https://x>)もAsciiDocの構文ではない。無効化しない場合、
    # (a) 添字・引用番号のような `text[x](y)` 形の地の文が黙ってリンク化
    # する(Asciidoctorはリテラルのまま)、(b) link/imageの持つラベル走査
    # (parseLinkLabel→skipToken)が `[` の直後でad_urlish/ad_role_inline
    # を silent 呼び出しし、その際 state.pending がラベル走査中と実パース
    # 中で食い違うため <a> の入れ子(不正HTML)が生じる、という2つの実害が
    # あった。加えて、skipTokenはトークンを消費した前提でstate.posが
    # 進んだと信じる仕様のため、silentで呼ばれるルールがpos不変のまま
    # Trueを返すと無限ループになる経路そのものでもある(ad_urlish側は
    # 修正済みだが、経路自体を閉じておくのが安全)。無効化して両方潰す。
    # backticks(`` `code` ``)はAsciiDoc自身の制約つきモノスペース構文と
    # 一致するため意図して残す(素通しのAsciiDoc互換)。entity(`&amp;`等)
    # も実害がなく地の文の便宜として残す。html_inline は
    # render() が ``{"html": False}`` で呼ぶため既に無効(no-op)だが、
    # 明示しておく。
    md.inline.ruler.disable(["link", "image", "autolink", "html_inline"])
    # alt=["paragraph"]必須 ── これが無いと、すでに段落を消費中のparagraph
    # ルールはこれらを「段落を終わらせる構文」として認識せず、コメント行や
    # NOTE:行も地の文として飲み込んでしまう(実測で発覚。markdown-it-py本体の
    # heading等が同じoptionを持つのと同じ理由)。
    para_alt = {"alt": ["paragraph"]}
    md.block.ruler.before("paragraph", "ad_comment", _comment_rule, para_alt)
    md.block.ruler.before("paragraph", "ad_admonition", _admonition_rule, para_alt)
    md.block.ruler.before(
        "paragraph", "ad_admonition_block", _admonition_block_rule, para_alt
    )
    md.block.ruler.before("paragraph", "ad_quote_block", _quote_block_rule, para_alt)
    md.block.ruler.before("paragraph", "ad_listing", _listing_rule, para_alt)
    md.block.ruler.before("paragraph", "ad_table", _table_rule, para_alt)
    md.block.ruler.before("paragraph", "ad_image_block", _image_block_rule, para_alt)
    md.block.ruler.before("paragraph", "ad_role_block", _role_block_rule, para_alt)
    # オープンブロック形は段落形より先に判定する(``[.name]``+``--`` の
    # ``--`` 行を段落形が本文として飲み込まないように)
    md.block.ruler.before(
        "ad_role_block", "ad_role_open_block", _role_open_block_rule, para_alt
    )
    md.block.ruler.before("paragraph", "ad_list", _list_rule, para_alt)
    md.block.ruler.before("paragraph", "ad_hr", _hr_rule, para_alt)
    md.block.ruler.before("paragraph", "ad_heading", _heading_rule, para_alt)
    md.inline.ruler.before("newline", "ad_hardbreak", _hardbreak_rule)
    md.inline.ruler.before("escape", "ad_strong", _make_emphasis_rule("*", "strong"))
    md.inline.ruler.before("escape", "ad_em", _make_emphasis_rule("_", "em"))
    md.inline.ruler.before("escape", "ad_urlish", _urlish_rule)
    md.inline.ruler.before("escape", "ad_role_inline", _role_inline_rule)
    md.core.ruler.after("inline", "ad_footnotes", _footnotes_core_rule)


def render(text: str) -> str:
    """AsciiDoc文字列 -> HTML文字列(v0スコープはモジュールdocstring参照)。"""
    md = MarkdownIt("commonmark", {"html": False}).use(asciidoc)
    return md.render(text)
