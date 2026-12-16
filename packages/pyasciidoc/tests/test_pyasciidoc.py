import signal
from contextlib import contextmanager

from pyasciidoc import render


def test_document_title_becomes_h1():
    assert render("= 表題\n") == "<h1>表題</h1>\n"


def test_section_headings_by_level():
    out = render("== 見出し2\n")
    assert out == "<h2>見出し2</h2>\n"
    out = render("=== 見出し3\n")
    assert out == "<h3>見出し3</h3>\n"


def test_seven_equals_is_not_a_heading():
    # h7は無いので通常の段落として扱われる(======= = レベル7超え)
    out = render("======= 深すぎる\n")
    assert "<h" not in out
    assert "<p>" in out


def test_cjk_emphasis_the_case_that_broke_existing_asciidoc_libs():
    """既存asciidoc/asciidoc3ライブラリで確認した実際の不具合:
    和文に隣接する強調記法が変換されない(*太字*と_斜体_のテスト文です→
    生の記号のまま)。pyasciidocはCJK境界判定(scanDelims経由)で解決する。"""
    out = render("これは*太字*と_斜体_のテスト文です。\n")
    assert out == "<p>これは<strong>太字</strong>と<em>斜体</em>のテスト文です。</p>\n"


def test_emphasis_adjacent_to_digits():
    out = render("価格は*100円*です。\n")
    assert "<strong>100円</strong>" in out


def test_unclosed_marker_stays_literal():
    out = render("未閉じの*強調です。\n")
    assert out == "<p>未閉じの*強調です。</p>\n"


def test_double_marker_is_not_treated_as_v0_constrained_emphasis():
    """v0は制約なし形(**mid-word**)未対応。二重は素通りする。"""
    out = render("**not v0**\n")
    assert "<strong>" not in out


def test_paragraph_without_markup_is_plain():
    out = render("ただの文です。\n")
    assert out == "<p>ただの文です。</p>\n"


def test_emphasis_adjacent_to_fullwidth_brackets():
    """CJK-friendly本来の題材: 全角括弧に隣接する強調が成立すること。"""
    out = render("「*重要*」です。\n")
    assert out == "<p>「<strong>重要</strong>」です。</p>\n"


def test_triple_marker_is_left_untouched():
    out = render("***triple***\n")
    assert "<strong>" not in out and "<em>" not in out


def test_mixed_strong_and_em_in_one_sentence():
    out = render("普通の文と*強調*と_斜体_が混在する文。\n")
    assert "<strong>強調</strong>" in out
    assert "<em>斜体</em>" in out


def test_title_and_body_together():
    out = render("= 表題\n\nこれは*重要*です。\n")
    assert out == (
        "<h1>表題</h1>\n"
        "<p>これは<strong>重要</strong>です。</p>\n"
    )


# ---- コメント ----


def test_line_comment_is_dropped():
    out = render("本文の前。\n// これは行コメントで消える\n本文の後。\n")
    assert "//" not in out
    assert "コメント" not in out
    assert out == "<p>本文の前。</p>\n<p>本文の後。</p>\n"


def test_block_comment_is_dropped():
    out = render("////\nブロックコメント\n複数行\n////\n段落。\n")
    assert "コメント" not in out
    assert out == "<p>段落。</p>\n"


def test_double_slash_mid_line_is_not_a_comment():
    """行頭以外の// (URL等)はコメントではない。"""
    out = render("参照: https://example.com/ を見てください。\n")
    assert "https://example.com/" in out
    assert "<p>" in out


def test_unclosed_block_comment_consumes_to_end_of_document():
    out = render("////\n閉じない\nブロックコメント\n")
    assert out == ""


# ---- admonition(注記) ----


def test_note_admonition_structure_and_inline_parsing():
    out = render("NOTE: これは*重要な*注記です。\n")
    assert out == (
        '<div class="admonition note">\n'
        '<p class="admonition-label">NOTE</p>\n'
        "<p>これは<strong>重要な</strong>注記です。</p>\n"
        "</div>\n"
    )


def test_all_five_admonition_labels():
    for label in ("NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION"):
        out = render(f"{label}: 本文。\n")
        assert f'class="admonition {label.lower()}"' in out
        assert f'<p class="admonition-label">{label}</p>' in out


def test_admonition_continuation_lines_join_until_blank_line():
    out = render("WARNING: 危険\n続きの行。\n\n次の段落。\n")
    assert "<p>危険続きの行。</p>" in out
    assert out.endswith("<p>次の段落。</p>\n")


def test_admonition_can_interrupt_an_ongoing_paragraph():
    """paragraph_alt登録が無いと、既存段落に地の文として飲み込まれてしまう
    (実装時に実際に踏んだ不具合)。"""
    out = render("地の文の途中に\nNOTE: 注記が割り込む\nケース。\n")
    assert "<p>地の文の途中に</p>" in out
    assert '<div class="admonition note">' in out
    assert "<p>注記が割り込むケース。</p>" in out


def test_label_without_colon_is_not_an_admonition():
    out = render("NOTEこれは注記ではない\n")
    assert "admonition" not in out


# ---- リスト(単一階層) ----


def test_unordered_list_with_asterisk():
    out = render("* 項目1\n* 項目2\n* 項目3\n")
    assert out == "<ul>\n<li>項目1</li>\n<li>項目2</li>\n<li>項目3</li>\n</ul>\n"


def test_unordered_list_with_dash():
    out = render("- 一つ目\n- 二つ目\n")
    assert out == "<ul>\n<li>一つ目</li>\n<li>二つ目</li>\n</ul>\n"


def test_ordered_list_with_dot():
    """AsciiDocの番号付きリストは裸の"."（CommonMarkの"1."等とは違う）。"""
    out = render(". 一つ目\n. 二つ目\n")
    assert out == "<ol>\n<li>一つ目</li>\n<li>二つ目</li>\n</ol>\n"


def test_emphasis_at_line_start_is_not_confused_with_a_list():
    """マーカー直後に空白が無ければ強調(*text*)であってリストではない。"""
    out = render("*これは強調*であって箇条書きではない\n")
    assert "<ul>" not in out
    assert "<strong>これは強調</strong>" in out


def test_list_item_content_is_inline_parsed():
    out = render("* これは*重要*です\n* 二つ目\n")
    assert "<li>これは<strong>重要</strong>です</li>" in out


def test_list_can_interrupt_an_ongoing_paragraph():
    out = render("本文。\n* 項目\n")
    assert out == "<p>本文。</p>\n<ul>\n<li>項目</li>\n</ul>\n"


def test_commonmark_list_rule_is_disabled_in_favor_of_ad_list():
    """既定listルールを無効化していないと、ad_listの登録漏れなどで
    CommonMark流の解釈に横取りされたまま気づけない（実装時に実際に
    踏んだ不具合: ad_listの登録を忘れていたのに*/-のリストだけは
    既定ルールのおかげで動いてしまい、裸の"."番号付きだけが失敗して
    発覚した）。番号付きが正しく<ol>になることでこれを検証する。"""
    out = render(". a\n. b\n")
    assert "<ol>" in out


# ---- リンク ----


def test_bracketed_autolink():
    out = render("詳しくは https://example.com/foo[こちら] をご覧ください。\n")
    assert out == (
        '<p>詳しくは <a href="https://example.com/foo">こちら</a> '
        "をご覧ください。</p>\n"
    )


def test_bracketed_autolink_empty_brackets_uses_url_as_text():
    out = render("https://example.com/[]\n")
    assert '<a href="https://example.com/">https://example.com/</a>' in out


def test_bare_autolink():
    out = render("参照: https://example.com/ を見てください。\n")
    assert out == (
        '<p>参照: <a href="https://example.com/">https://example.com/</a> '
        "を見てください。</p>\n"
    )


def test_bare_autolink_adjacent_to_cjk_without_space():
    """URLは事実上ASCIIなので、直後に空白なしで和文が続いてもそこで
    止める(和文まで書き込まない)。"""
    out = render("これはhttps://example.com/aaaです。\n")
    assert '<a href="https://example.com/aaa">https://example.com/aaa</a>です' in out


def test_bare_autolink_trims_trailing_japanese_punctuation():
    out = render("サイトはhttps://example.com/です。\n")
    assert '<a href="https://example.com/">https://example.com/</a>です' in out


def test_bare_autolink_trims_trailing_period():
    out = render("参照: https://example.com/foo.\n")
    assert out == '<p>参照: <a href="https://example.com/foo">https://example.com/foo</a>.</p>\n'


def test_link_macro():
    out = render("link:other.html[別ページ]\n")
    assert out == '<p><a href="other.html">別ページ</a></p>\n'


def test_link_macro_without_scheme_is_not_confused_with_prose():
    """`link:`で始まらない普通の文中の`link`という単語は反応しない。"""
    out = render("これはlinkという単語です。\n")
    assert "<a" not in out


def test_word_ending_in_image_before_unrelated_colon_stays_literal():
    """`image:`直後が`target[alt]`の形でなければ、ただの地の文として
    残る(誤爆しない)。"""
    out = render("この image: 綺麗ですね\n")
    assert "<img" not in out
    assert "image:" in out


# ---- 画像 ----


def test_inline_image():
    out = render("本文中の image:icon.svg[アイコン] です。\n")
    assert out == (
        '<p>本文中の <img src="icon.svg" alt="アイコン" /> です。</p>\n'
    )


def test_image_block():
    out = render("image::flow.svg[流れ図]\n")
    assert out == (
        '<div class="imageblock">\n'
        '<div class="content">\n'
        '<img src="flow.svg" alt="流れ図" />\n'
        "</div>\n"
        "</div>\n"
    )


def test_image_block_extra_attrs_after_comma_are_ignored_for_alt():
    out = render("image::flow.svg[流れ図, width=600]\n")
    assert 'alt="流れ図"' in out


def test_image_block_can_interrupt_a_paragraph():
    out = render("本文。\nimage::a.svg[説明]\n")
    assert out.startswith("<p>本文。</p>\n")
    assert '<div class="imageblock">' in out


# ---- 表 ----


def test_table_header_and_body():
    out = render("|===\n| 見出し1 | 見出し2\n\n| A1 | A2\n| B1 | B2\n|===\n")
    assert out == (
        "<table>\n"
        "<thead>\n"
        "<tr>\n<th>見出し1</th>\n<th>見出し2</th>\n</tr>\n"
        "</thead>\n"
        "<tbody>\n"
        "<tr>\n<td>A1</td>\n<td>A2</td>\n</tr>\n"
        "<tr>\n<td>B1</td>\n<td>B2</td>\n</tr>\n"
        "</tbody>\n"
        "</table>\n"
    )


def test_table_cell_escaped_pipe_is_literal():
    """セル内の `\\|` はリテラルなパイプで、セルを分割しない。"""
    out = render("|===\n| 見出し | 数量\n\n| a\\|b | 1\n|===\n")
    assert "<td>a|b</td>" in out       # \\| が1セルに収まる
    assert "<td>1</td>" in out
    assert out.count("<td>") == 2      # 本文行は2セル（3セルに割れていない）


def test_table_header_only_no_tbody():
    out = render("|===\n| 見出し1 | 見出し2\n|===\n")
    assert "<thead>" in out
    assert "<tbody>" not in out


def test_table_cell_content_is_inline_parsed():
    out = render("|===\n| 見出し\n\n| *強調* です\n|===\n")
    assert "<strong>強調</strong>" in out


def test_table_ignores_blank_lines_between_rows():
    out = render("|===\n| H\n\n\n| A\n|===\n")
    assert out.count("<tr>") == 2


def test_unclosed_table_consumes_to_end_of_document():
    out = render("|===\n| a | b\n")
    assert "<table>" in out
    assert out.rstrip().endswith("</table>")


# ---- admonitionブロック形 ----


def test_admonition_block_single_paragraph():
    out = render("[NOTE]\n====\n本文です。\n====\n")
    assert out == (
        '<div class="admonition note">\n'
        '<p class="admonition-label">NOTE</p>\n'
        "<p>本文です。</p>\n"
        "</div>\n"
    )


def test_admonition_block_multiple_paragraphs():
    out = render("[WARNING]\n====\n一段落目。\n\n二段落目。\n====\n")
    assert out == (
        '<div class="admonition warning">\n'
        '<p class="admonition-label">WARNING</p>\n'
        "<p>一段落目。</p>\n"
        "<p>二段落目。</p>\n"
        "</div>\n"
    )


def test_admonition_block_does_not_swallow_following_content():
    """再帰tokenize中にlineMaxを絞らないと、段落継続の先読みが閉じ
    ``====``を越えて後続段落まで飲み込んでしまう(実装時に実際に
    踏んだ不具合)。"""
    out = render("[NOTE]\n====\n中身。\n====\n\n続きの段落。\n")
    assert out.endswith("</div>\n<p>続きの段落。</p>\n")
    assert "====" not in out


def test_all_five_admonition_block_labels():
    for label in ("NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION"):
        out = render(f"[{label}]\n====\n本文。\n====\n")
        assert f'class="admonition {label.lower()}"' in out


def test_admonition_block_unclosed_consumes_to_end_of_document():
    out = render("[NOTE]\n====\n閉じない\n")
    assert '<div class="admonition note">' in out
    assert "<p>閉じない</p>" in out


def test_bracket_label_without_delimiter_is_not_a_block_admonition():
    """次行が``====``でなければ普通の段落として扱う(取りこぼさない)。"""
    out = render("[NOTE]\nこれはただの段落。\n")
    assert "admonition" not in out


# ---- 引用ブロック(帰属つき) ----


def test_quote_block_with_author_and_source():
    out = render("[quote, 福岡正信, 自然農法わら一本の革命]\n____\n自然に委ねよ。\n____\n")
    assert out == (
        '<div class="quoteblock">\n'
        "<blockquote>\n"
        "<p>自然に委ねよ。</p>\n"
        "</blockquote>\n"
        '<div class="attribution"><cite>自然農法わら一本の革命</cite> — 福岡正信</div>\n'
        "</div>\n"
    )


def test_quote_block_author_only():
    out = render("[quote, 誰か]\n____\n引用文。\n____\n")
    assert "— 誰か" in out
    assert "<cite>" not in out


def test_quote_block_source_only():
    out = render("[quote, , 出典のみ]\n____\n引用文。\n____\n")
    assert "<cite>出典のみ</cite>" in out
    assert "—" not in out


def test_bare_quote_block_has_no_attribution():
    out = render("____\n無名の引用。\n____\n")
    assert out == (
        '<div class="quoteblock">\n'
        "<blockquote>\n"
        "<p>無名の引用。</p>\n"
        "</blockquote>\n"
        "</div>\n"
    )
    assert "attribution" not in out


def test_quote_block_multiple_paragraphs_and_trailing_content():
    out = render("[quote, 誰か]\n____\n一段落目。\n\n二段落目。\n____\n\n本文の続き。\n")
    assert "<p>一段落目。</p>\n<p>二段落目。</p>" in out
    assert out.endswith("</div>\n<p>本文の続き。</p>\n")


def test_quote_block_content_is_inline_parsed():
    out = render("____\n*重要*な引用。\n____\n")
    assert "<strong>重要</strong>" in out


# ---- 脚注 ----


def test_footnote_reference_and_list():
    out = render("本文です footnote:[これは脚注です]。\n")
    assert (
        '<sup class="footnote"><a id="fnref-1" href="#fn-1">1</a></sup>' in out
    )
    assert '<div class="footnotes">' in out
    assert '<li id="fn-1">これは脚注です <a href="#fnref-1" class="footnote-backref">↩</a></li>' in out


def test_multiple_footnotes_are_numbered_in_order():
    out = render("一つ目 footnote:[最初の注]。二つ目 footnote:[次の注]。\n")
    assert out.index("fn-1") < out.index("fn-2")
    assert "最初の注" in out and "次の注" in out


def test_footnote_text_is_inline_parsed():
    out = render("本文 footnote:[*強調*入りの注]。\n")
    assert "<strong>強調</strong>" in out


def test_no_footnotes_means_no_footnote_list():
    out = render("脚注の無い普通の文。\n")
    assert "footnotes" not in out


def test_empty_footnote_brackets_do_not_match():
    out = render("footnote:[]\n")
    assert "footnote" not in out or "<sup" not in out


# ---- ロール ----


def test_role_block_wraps_following_paragraph():
    out = render("[.chain]\n石油 → 硫黄 → 硫酸\n")
    assert out == '<div class="chain">\n<p>石油 → 硫黄 → 硫酸</p>\n</div>\n'


def test_role_block_paragraph_is_inline_parsed():
    out = render("[.note-like]\n*強調*を含む。\n")
    assert "<strong>強調</strong>" in out


def test_role_block_without_following_paragraph_is_literal():
    out = render("[.orphan]\n")
    assert out == "<p>[.orphan]</p>\n"


def test_role_inline_span():
    out = render("事務処理は[.accent]#Office#です。\n")
    assert out == '<p>事務処理は<span class="accent">Office</span>です。</p>\n'


def test_role_inline_adjacent_to_fullwidth_brackets():
    out = render("「[.accent]#重要#」です。\n")
    assert out == '<p>「<span class="accent">重要</span>」です。</p>\n'


# ---- 0.4.1: レビューで確認された不具合の回帰テスト ----
# 依頼書 docs/request-fixes-0.4.1.md の①〜⑩に対応。


@contextmanager
def _time_limit(seconds):
    """render() が指定秒数を超えて返らなければ失敗させる(シグナルのみ・
    追加依存なし)。①のDoS回帰(silent分岐がstate.posを進めず無限ループ)
    を検出するためのテスト専用ヘルパー。"""
    def _handler(signum, frame):
        raise AssertionError(f"{seconds}秒以内に返らなかった(無限ループの疑い)")
    old = signal.signal(signal.SIGALRM, _handler)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


# ① silent分岐がpos不変のままTrueを返し無限ループする不具合


def test_urlish_keyword_before_bracket_does_not_hang():
    with _time_limit(5):
        render("https[x https://e.com]")


def test_link_keyword_before_bracket_does_not_hang():
    with _time_limit(5):
        render("link[see link:a[b]]")


def test_image_keyword_before_bracket_does_not_hang():
    with _time_limit(5):
        render("image[a image:x[y]]")


def test_footnote_keyword_before_bracket_does_not_hang():
    with _time_limit(5):
        render("footnote[a footnote:[y]]")


# ② admonition/引用ブロックの閉じデリミタ探索がフェンスの中を知らず、
# コード例中の ====/____ で早期に閉じてしまう不具合


def test_admonition_block_closing_delim_ignores_fence_interior():
    out = render("[NOTE]\n====\n```\n====\n```\n====\n\nafter\n")
    assert out.count('<div class="admonition note">') == 1
    assert out.rstrip().endswith("<p>after</p>")
    assert "====" in out  # フェンス内の==== はそのままコード内容として残る


def test_quote_block_closing_delim_ignores_fence_interior():
    out = render("____\n```\n____\n```\n____\n\nafter\n")
    assert out.count('<div class="quoteblock">') == 1
    assert out.rstrip().endswith("<p>after</p>")


# ③ 同じ探索が////ブロックコメントも無視し、早期に閉じたブロックの
# 後続本文がサイレントに消える不具合


def test_admonition_block_closing_delim_ignores_comment_interior():
    out = render("[NOTE]\n====\nbody\n////\n====\n////\n====\n\nafter\n")
    assert "<p>body</p>" in out
    assert out.rstrip().endswith("<p>after</p>")


def test_quote_block_closing_delim_ignores_comment_interior():
    out = render("____\nbody\n////\n____\n////\n____\n\nafter\n")
    assert "<p>body</p>" in out
    assert out.rstrip().endswith("<p>after</p>")


# ④ CommonMarkのlinkラベル走査とad_urlishの実パースでstate.pendingが
# 食い違い、リンクの入れ子(不正HTML)が生じていた不具合
# (⑤でlink/imageを無効化したことで経路ごと閉じる)


def test_no_nested_link_from_url_inside_markdown_link_label():
    out = render("[a https://e.com/x[y] b](u)\n")
    assert out.count("<a ") == 1
    assert '<a href="https://e.com/x">y</a>' in out


# ⑤ CommonMarkのlink/image/autolinkはAsciiDocの構文ではないため無効化
# する(添字等の`text[x](y)`が黙ってリンク化しない/DoSの入口を閉じる)。
# backticks(AsciiDoc自身のモノスペース構文と一致)・entity は意図して残す。


def test_commonmark_link_syntax_is_literal():
    assert render("[foo](bar)\n") == "<p>[foo](bar)</p>\n"


def test_commonmark_image_syntax_is_literal():
    assert render("![alt](src.png)\n") == "<p>![alt](src.png)</p>\n"


def test_commonmark_autolink_syntax_is_literal_but_bare_url_still_links():
    out = render("<https://example.com>\n")
    assert "&lt;" in out and "&gt;" in out  # 山括弧はエスケープされ地の文
    assert '<a href="https://example.com">https://example.com</a>' in out


def test_backticks_still_work_as_intentional_hybrid():
    """AsciiDoc自身のモノスペース構文(制約つき`text`)と一致するため
    意図して残してある。"""
    out = render("これは `code` です。\n")
    assert "<code>code</code>" in out


def test_html_entity_is_still_decoded():
    # 数値実体参照が実際に文字へデコードされることで、再エスケープ後の
    # 見た目が同じになるだけの偶然ではないことを確認する。
    out = render("A&#65;B\n")
    assert out == "<p>AAB</p>\n"


# ⑥ 表: `|` で始まらない行が偽の行/偽のヘッダーになる不具合


def test_table_continuation_line_merges_into_previous_cell():
    out = render("|===\n| H1 | H2\n\n| A1\nwrapped text\n|===\n")
    assert "<td>A1\nwrapped text</td>" in out
    assert out.count("<tr>") == 2  # ヘッダー1行+本文1行(継続行は別行にならない)


def test_table_orphan_continuation_before_any_row_is_dropped():
    """継続先が無い(表の最初の行が`|`で始まらない)場合は、偽のヘッダーに
    せず単純に捨てる。"""
    out = render("|===\ncontinuation text\n| real | header\n|===\n")
    assert "<th>real</th>" in out
    assert "continuation text" not in out


def test_empty_table_produces_no_output():
    assert render("|===\n|===\n") == ""


# ⑦ 画像altの引用符を知らないカンマ分割で"x, y"が"x に化ける不具合


def test_image_block_alt_with_quoted_comma():
    out = render('image::a.svg["x, y"]\n')
    assert 'alt="x, y"' in out


# ⑧ 裸URLの文末括弧トリムがWikipedia形式の対応括弧を壊す不具合


def test_bare_url_keeps_balanced_trailing_paren():
    out = render("see https://en.wikipedia.org/wiki/Iron_(mineral) here\n")
    assert '<a href="https://en.wikipedia.org/wiki/Iron_(mineral)">' in out


def test_bare_url_still_trims_unbalanced_trailing_paren():
    out = render("(see https://example.com/foo)\n")
    assert '<a href="https://example.com/foo">' in out


# ⑨ URL+未閉じ`[`で裸URLすらリンクにならない不具合


def test_url_with_unclosed_bracket_falls_back_to_bare_link():
    out = render("https://e.com/x[unclosed bracket\n")
    assert '<a href="https://e.com/x">https://e.com/x</a>' in out
    assert "[unclosed bracket" in out


# ⑩ リスト(コード)ブロック ``----``: 中身を一切解釈しない検証用ブロック


def test_listing_block_is_verbatim():
    out = render("----\nrm -rf *important*\nfoo_bar:baz\n----\n")
    assert out == "<pre><code>rm -rf *important*\nfoo_bar:baz\n</code></pre>\n"


def test_listing_block_can_interrupt_a_paragraph():
    out = render("本文。\n----\ncode\n----\n\n続き。\n")
    assert out.startswith("<p>本文。</p>\n")
    assert "<pre><code>code\n</code></pre>" in out
    assert out.rstrip().endswith("<p>続き。</p>")


def test_unclosed_listing_block_consumes_to_end_of_document():
    out = render("----\n閉じない\n")
    assert out == "<pre><code>閉じない\n</code></pre>\n"


# ---- 危険スキームの遮断(XSS) ----


def test_link_macro_blocks_javascript_scheme():
    """`javascript:` はリンク化せず本文のまま(href に入れない)。"""
    out = render("link:javascript:alert(1)[クリック]\n")
    assert "<a" not in out
    assert "javascript:" in out  # 本文としては残る(エスケープ済み)


def test_link_macro_blocks_javascript_scheme_case_insensitive():
    out = render("link:JaVaScRiPt:alert(1)[x]\n")
    assert "<a" not in out


def test_inline_image_blocks_javascript_scheme():
    out = render("image:javascript:alert(1)[x]\n")
    assert "<img" not in out


def test_image_block_blocks_javascript_scheme():
    out = render("image::javascript:alert(1)[x]\n")
    assert "<img" not in out


def test_link_macro_blocks_vbscript_file_and_data_schemes():
    for target in ("vbscript:x", "file:///etc/passwd", "data:text/html;base64,AA"):
        out = render(f"link:{target}[x]\n")
        assert "<a" not in out, target


def test_image_allows_data_image_scheme():
    """data:image/* は markdown-it 本体の validateLink と同様に許可。"""
    out = render("image:data:image/png;base64,AA[dot]\n")
    assert '<img src="data:image/png;base64,AA"' in out


def test_link_macro_still_allows_relative_and_mailto():
    assert '<a href="docs/a.html">' in render("link:docs/a.html[a]\n")
    assert '<a href="mailto:a@b.example">' in render("link:mailto:a@b.example[m]\n")


# ---- 0.5.0: 区切り線・入れ子リスト・ロールのオープンブロック形 ----


def test_hr_from_three_apostrophes():
    out = render("前の段落。\n\n'''\n\n次の段落。\n")
    assert "<hr" in out
    assert "'''" not in out


def test_hr_accepts_four_or_more_apostrophes():
    assert "<hr" in render("''''\n")


def test_apostrophes_inside_text_are_not_hr():
    out = render("It's a test with ''' inside.\n")
    assert "<hr" not in out


def test_nested_unordered_list():
    out = render("* 親1\n** 子a\n** 子b\n* 親2\n")
    assert out.count("<ul>") == 2
    # 子リストは親1のli内に入り、親2は同じ外側ulの兄弟項目になる
    assert "<li>親1<ul>" in out
    assert out.index("子a") < out.index("親2")
    assert out.count("<li>") == 4


def test_nested_ordered_list():
    out = render(". 手順1\n.. 詳細a\n. 手順2\n")
    assert out.count("<ol>") == 2
    assert out.count("<li>") == 3


def test_mixed_nested_list_ul_with_ol_children():
    out = render("* 項目\n.. 番号付き子\n")
    assert "<ul>" in out and "<ol>" in out


def test_dash_marker_is_single_level_only():
    # -- は開き/閉じデリミタ(オープンブロック)であってリストの深化ではない
    out = render("- 項目1\n- 項目2\n")
    assert out.count("<ul>") == 1
    assert out.count("<li>") == 2


def test_deep_nesting_three_levels():
    out = render("* a\n** b\n*** c\n")
    assert out.count("<ul>") == 3


def test_role_open_block_multi_paragraph():
    out = render("[.highlight-box]\n--\n最初の段落。\n\n次の段落。\n--\n")
    assert '<div class="highlight-box">' in out
    assert out.count("<p>") == 2
    assert "--" not in out


def test_role_open_block_with_list_inside():
    out = render("[.highlight-box]\n--\n説明文。\n\n* 項目1\n* 項目2\n--\n")
    assert '<div class="highlight-box">' in out
    assert "<ul>" in out


def test_role_paragraph_form_still_works():
    out = render("[.chain-diagram]\n工程A → 工程B\n")
    assert '<div class="chain-diagram">' in out


def test_unclosed_open_block_consumes_to_end():
    out = render("[.box]\n--\n中身。\n")
    assert '<div class="box">' in out
    assert "中身。" in out


def test_open_block_delim_inside_fence_does_not_close():
    out = render("[.box]\n--\n```\n--\n```\n\n本文。\n--\n")
    assert '<div class="box">' in out
    assert "本文。" in out


def test_list_item_wrapped_principal_text():
    """項目本文の折返し: インデントされた次行は同じ項目に連結される
    (Asciidoctorのprincipal text複数行と同じ)。"""
    out = render("* 項目の前半\n  項目の後半\n* 次\n")
    assert out.count("<li>") == 2
    assert "項目の前半" in out and "項目の後半" in out


def test_wrapped_cjk_list_item_joins_without_space():
    out = render("* 長い説明が\n  続いています\n")
    assert "長い説明が続いています" in out.replace("\n", "")


def test_unindented_line_after_list_is_a_paragraph():
    out = render("* 項目\n\n段落です。\n")
    assert "<p>段落です。</p>" in out
    assert out.count("<li>") == 1


def test_code_span_inside_strong_is_parsed():
    out = render("実は Blender は *Python(`bpy`)で全機能を呼び出せる*。\n")
    assert "<strong>Python(<code>bpy</code>)で全機能を呼び出せる</strong>" in out


def test_link_inside_strong_is_parsed():
    out = render("*詳しくは https://example.com/[こちら] を*\n")
    assert "<strong>" in out
    assert '<a href="https://example.com/">こちら</a>' in out


def test_em_inside_strong_is_parsed():
    out = render("*外側と_内側_の入れ子*です。\n")
    assert "<strong>外側と<em>内側</em>の入れ子</strong>" in out


def test_code_span_inside_link_text_is_parsed():
    out = render("リポジトリは https://github.com/x/y[`x/y`] です。\n")
    assert '<a href="https://github.com/x/y"><code>x/y</code></a>' in out


def test_strong_inside_link_text_is_parsed():
    out = render("link:/blog/foo/[*ソフトウェア開発編 3-07*]を見よ。\n")
    assert "<a href=\"/blog/foo/\"><strong>ソフトウェア開発編 3-07</strong></a>" in out


def test_bare_url_text_is_not_reparsed():
    out = render("https://example.com/\n")
    assert out.count("<a ") == 1


def test_hardbreak_with_trailing_plus():
    out = render("一行目 +\n二行目\n")
    assert "<br" in out
    assert "一行目" in out and "二行目" in out
    assert "+" not in out


def test_plus_without_newline_is_literal():
    out = render("1 + 1 は 2\n")
    assert "<br" not in out
    assert "1 + 1 は 2" in out


def test_hardbreak_inside_role_block():
    out = render("[.chain-diagram]\n--\n工程A → 工程B +\n工程C\n--\n")
    assert '<div class="chain-diagram">' in out
    assert "<br" in out
