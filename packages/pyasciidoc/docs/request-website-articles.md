# 依頼: website(aiseed.dev)の記事を運べるようにする拡張

aiseed-migration-kit / website 側のレビュー(2026-07)からの要件。
website の記事コーパス(385 .md)を将来 .adoc で書けるようにするための
機能拡張を、既存の流儀(golden-fixture 駆動・小さな増分・CJK 対応は
mdit-py-cjk-friendly の境界判定を再利用)のまま進めてほしい。

## 背景(需要の実測)

website/articles の実測。CommonMark で足りない構造は既に「::: カスタム
ブロック」という私製 Markdown 方言(約200ファイル)で埋められており、
これが AsciiDoc の標準語彙で置き換わる:

| 実測 | 件数(ファイル) | 対応する AsciiDoc 語彙 |
|---|---|---|
| パイプ表 | 217 | 標準の表 |
| :::compare(自前テーブルパーサ) | 61 | 標準の表 |
| :::quote(帰属なし引用) | 50 | `[quote, 出典]` + `____` |
| :::chain(因果連鎖図) | 49 | ロール付きブロック(`[.chain]`) |
| :::highlight(強調枠) | 42 | `[NOTE]`/`[IMPORTANT]` ブロック |
| Mermaid フェンス | 60 | 現状の ``` フェンスで既に素通しを確認済み(v0.3)。新規図は SVG 方針のため優先度低 |
| 脚注 | 0 | CommonMark に無いので回避されている。解禁したい |
| リンク・画像 | ほぼ全記事 | `https://x[text]` / `image::a.svg[]` |

## 優先順位(需要順)

1. **リンク・画像マクロ** — `url[テキスト]`・`image::file[alt]`(インライン
   `image:` も)。全記事の前提
2. **表** — `|===` ブロック。ヘッダー行・通常セルまで(セル結合は後回し可)
3. **ブロック admonition** — `[NOTE]`/`[TIP]`/`[IMPORTANT]`/`[WARNING]`/
   `[CAUTION]` + `====` 区切り(既存の `NOTE:` 段落形式は維持)
4. **帰属つき引用** — `[quote, 出典, 出典2]` + `____`
5. **脚注** — `footnote:[本文]`(番号採番+文末リスト)
6. **ロール** — ブロック `[.chain]`(div class に落とす)とインライン
   `[.accent]#テキスト#`(span class)。website の :::chain と
   frontmatter title_html の生 HTML を置き換えるため

## 制約(変えないこと)

- markdown-it-py 基盤・cjk_friendly の scanDelims 再利用は現状のまま
- 既存 v0 機能(見出し・制約あり強調・コメント・NOTE:段落・単一階層
  リスト)の後方互換を壊さない
- ``` フェンス(コードブロック)の素通しは維持(website の Mermaid 後
  処理と、コード引用の両方が依存)
- 各機能は golden fixture を先に置く(和文隣接・全角約物のケースを必ず含める)

## 非目標(今回はやらない)

- include / 相互参照 / 索引 / 条件付きテキスト
- `[mermaid]` ブロック(新規図は SVG 方針のため)
- セル結合・表の高度な書式
