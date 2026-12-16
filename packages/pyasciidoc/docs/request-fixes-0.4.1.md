# 依頼: 0.4.1 バグ修正 —— 0.4.0 のコードレビュー結果(確認済み・再現つき)

0.4.0 リリース後のマルチエージェントレビューで確認された問題。すべて
実際に再現済みで、再現文字列を併記する。修正は従来どおり golden-fixture
駆動(まず再現テストを落ちる状態で置く)。①は DoS なので最優先。

## ① 【最優先・DoS】silent 分岐が state.pos を進めず無限ループ

`_urlish_rule` の silent 分岐(link / image / https角括弧 / https裸 /
footnote の5箇所)が `state.pos` を進めずに `True` を返す。markdown-it-py
のインラインルールは silent=True で True を返すとき **必ず pos を進める**
規約(skipToken が進捗ゼロを検出しない)。CommonMark の `link` ルール
(現在有効)が `[` で parseLinkLabel → skipToken を呼び、そこでこのルールが
発火すると無限ループする。

```python
render("https[x https://e.com]")   # 永久にハング(timeout でのみ停止を確認)
render("link[see link:a[b]]")      # 同様
render("image[a image:x[y]]")      # 同様
render("footnote[a footnote:[y]]") # 同様
```

修正: 5箇所の silent 分岐で、非silent と同じ量だけ `state.pos` を進めて
から True を返す(`_make_emphasis_rule` と `_role_inline_rule` は既に
正しくやっている——同じ手当て)。テストには「1秒以内に返る」ことを
確認する回帰テストを置く(pytest-timeout か signal で)。

## ② フェンス内の ====/____ でブロックが早期クローズ

`_admonition_block_rule`・`_quote_block_rule` の閉じデリミタ走査が行単位
のみで、``` フェンスの中を知らない。コード例に区切り行を含む技術文書で
本文が壊れる。

```python
render("[NOTE]\n====\n```\n====\n```\n====\n\nafter\n")
# フェンス内の ==== で admonition が閉じ、フェンス内容と after が両方壊れる
render("____\n```\n____\n```\n____\n\nafter\n")  # 引用も同様
```

修正: デリミタ走査中に ``` フェンスの開閉を行単位で追跡し、フェンス内の
行をデリミタ判定から除外する。

## ③ コメント内の ==== で早期クローズ → 後続本文がサイレント消失

同じ走査が `////` ブロックコメントも無視する。早期クローズ後、不対に
なった `////` が文書末尾まで飲み込み、**後続の本文が出力から消える**
(整形崩れではなく内容欠落)。

```python
render("[NOTE]\n====\nbody\n////\n====\n////\n====\n\nafter\n")
# 出力に 'after' が存在しない(確認済み)
```

修正: ②と同様に `////` コメント区間もデリミタ走査から除外する。

## ④ CommonMark リンクのラベル内で `<a>` の入れ子(不正HTML)

ラベル走査(silent)と実パースで `state.pending` の内容が食い違うため、
ラベル内の AsciiDoc URL マクロが実パース時だけマッチし、リンクの中に
リンクが生成される。

```python
render("[a https://e.com/x[y] b](u)")
# → <a href="u">a <a href="https://e.com/x">y</a> b</a>(入れ子・不正HTML)
```

⑤で CommonMark の link/image を無効化すれば入口ごと消える。残す判断を
する場合は、silent 時にも同じ判定になるよう pending 依存を見直すこと。

## ⑤ CommonMark インライン記法の漏れ(①④の攻撃面でもある)

ブロック側は list/lheading/hr を意図的に無効化したのに、インライン側は
`link`・`image`・`autolink`・`html_inline`・`entity`・`backticks` が
有効のまま。`[foo](bar)` や `![alt](src)` が AsciiDoc 文書内でリンク/
画像になる(Asciidoctor はリテラル)。添字・引用番号など `text[x](y)`
形の散文が黙ってリンク化する。

修正方針の判断が必要:
- **推奨**: `link`・`image` を無効化(①④の入口も同時に閉じる)。
  `backticks`(インラインコード)と ``` フェンスは実用上残してよいが、
  残すものは README に「意図したハイブリッド」として明記する
- `autolink`(`<https://x>`)・`html_inline`・`entity` も方針を決めて
  明記する

## ⑥ 表: `|` で始まらない行が偽の行/ヘッダーになる

行単位で全行を `_split_table_row` に通すため、折返し・継続のつもりの
行が独立した行になり、先頭にあれば1セルのヘッダーに化ける。

```python
render("|===\ncontinuation text\n| real | header\n|===\n")
# → <thead> が <th>continuation text</th> になり、本来のヘッダーが <tbody> 行に
render("|===\n| H1 | H2\n\n| A1\nwrapped text\n|===\n")
# → 'wrapped text' が独立した <tr><td> に
```

修正: `|` で始まらない行は**直前セルへの継続として連結**する
(Asciidoctor の挙動に近い)か、少なくとも音を立ててエラーにする。
黙って崩れるのが最悪。`|===` 直後の `|===`(空表)は `<table></table>`
になる——空なら表自体を出さない方が良い。

## 枠外(同時に直せると良いもの・優先度順)

7. **image の alt が引用符を知らないカンマ分割**:
   `image::a.svg["x, y"]` → alt が `"x` に化ける。引用符対応の属性分割に
8. **裸URLの `)` トリムが対応括弧を壊す**:
   `https://en.wikipedia.org/wiki/Iron_(mineral)` → href が `…Iron_(mineral`
   に切れる。markdown-it の linkify と同様に括弧の対応を数えて残す
9. **URL+未閉じ `[` で無リンク化**:
   `https://e.com/x[unclosed` → URL 部分すらリンクにならない。角括弧が
   不正なら裸URL扱いにフォールバックする
10. **`----` リストブロック(listing)が未実装かつ README の未実装一覧にも
    無い**: `----\nrm -rf *important*\n----` が地の文としてインライン解析
    され、コード内の `*`/`_` が強調に化ける。技術記事の必須構文なので
    実装が望ましい(`<pre>` 素通し・インライン解析なし)。実装しない
    場合も README の Not yet implemented に必ず載せる
11. **強調内でインライン構文が効かない**(`*https://e.com/a[b]*` が
    リテラル): `_make_emphasis_rule` が中身を生テキストで積んでいる既知の
    v0 制限だが、0.4.0 の新構文で目立つようになった。中身を再帰インライン
    解析する修正を検討(スコープ外なら README に明記)

## リファクタリング(挙動同一・ドリフト防止)

- 閉じデリミタ走査の while ループが4箇所に複製されている(ブロック
  コメント・表・admonition・引用)。②③の修正で走査が複雑になるので、
  先に `_find_closing_line(state, fromLine, delim_re)` に一本化してから
  修正を1箇所に入れるのが安全
- `lineMax` を絞って tokenize→復元する処理が admonition と quote に複製。
  try/finally 付きのヘルパーに(例外時に lineMax が壊れたままになる穴も
  同時に塞がる)
- `_urlish_rule` の link 分岐と image 分岐は push 関数以外同一——統合。
  インラインで2回コンパイルしている `^\[(.*?)\]` はモジュール定数に

## 進め方

1. まず①(+回帰テスト)だけで 0.4.1 を出す判断もあり(DoS なので)。
   ②〜⑥を含めるなら全部 0.4.1 でよい
2. 各修正は golden fixture を先に置く(上記の再現文字列がそのまま使える。
   和文隣接ケースも必ず含める)
3. 既存68テストの後方互換を壊さない
4. ⑤で無効化した記法は CHANGELOG に挙動変更として明記する
