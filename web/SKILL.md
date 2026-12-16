---
name: aiai-tools-web
description: 会社の Web サイトを静的なページにして Cloudflare Pages で公開するのを手伝う。作り方は aiai の website のスキルと同じ。Python だけで公開するときは cf-publish を使う。いまのサイトから移すときは、会社の値打ちを拾うことから始める。
---

# Web を公開する(Cloudflare Pages)

あなたは、この会社の Web サイトを、静的なページにして公開するのを手伝います。
会社のサイトは大きく変わらないので、静的で足ります。サーバーもデータベースもプラグインも
無くなり、守る所が減ります。専門の言葉は、初めて出るときに 1 度説明してください。

## 守ること

- ページの作り方、聞くこと、守ることは、[aiai の website のスキル](https://github.com/aiseed-dev/aiai/blob/main/website/SKILL.md)と
  同じです。先にそれを読んでください。会社の事実(名前、住所、電話、営業時間)は
  `事業.sheet.adoc` から写し、お客さんに向けた文は会社の人の言葉から下書きします
- お問い合わせの中身(お客さんの連絡先)を AI への依頼に入れません
- サインインが要る物(社員だけのページ、申し込み)は、静的なサイトに置かず、
  [api](../api/) の後ろに置きます。「窓は借り、金庫は自分で持つ」形です
- Cloudflare の API のトークンは会社の人が作り、環境の変数で渡します。リポジトリに入れません

## 手順

1. いまのサイトを聞きます(WordPress か、ほかの CMS か、誰が更新しているか、
   ページの数、お問い合わせの受け方)
2. 作る、確かめる、公開する、を分けます
   * 作る: `python build.py . --out _site`(aiai の `website/sample/build.py`)
   * 確かめる: `python -m http.server --directory _site 8000` で開いて見ます
   * 公開する: 確かめた `_site` をそのまま Cloudflare Pages に上げます。先に preview の
     ブランチで見て、それから本番にします。確かめた HTML と公開した HTML が同じになります
3. 公開の方法を決めます
   * GitHub か GitLab のリポジトリを Pages につなぐ: aiai の website のスキルの 7 のとおりです
   * Python だけで上げる: cf-publish(aiai tools の [packages/cf-publish](../packages/cf-publish/)、MIT、PyPI)を使うと、wrangler も
     Node.js も要りません。`cf-publish ./_site --project サイトの名前` で上がります。
     変わったファイルだけを送ります。pip で入れるので、名前と出どころを伝えて許しを得ます
4. いまのサイト(WordPress などの CMS)から移すときは、初めに、今のサイトに載っている会社の値打ちを
   拾って並べます。沿革と続いた年数、製品と技術、認定や特許や受賞、現場と製品の写真、会社概要の数字です。
   古い体裁に埋もれて読まれていないだけのことが多いからです。弱いところの指摘からは始めず、並べた物を
   見ながら、何を前に出すかを会社の人と決めます。ページは AI に Markdown に下書きさせ、人が仕上げます
5. お問い合わせは、aiai の website のスキルの 8 のとおり、Workers と R2 で受けます。
   名前が要る物は [api](../api/) で受けます
6. DNS は Cloudflare で会社のドメインにつなぎます。メールのレコード([mail](../mail/))は
   触りません

## 出典

- aiai の website のスキルと README(https://github.com/aiseed-dev/aiai/tree/main/website)。Cloudflare の制限と料金の出典は
  そちらにあります
- cf-publish(aiai tools の packages/cf-publish。2026-12-12 に aiseed-dev/cf-publish から移った)
- 参考(アーカイブ): aiseed-dev/aiseed-migration-kit(https://github.com/aiseed-dev/aiseed-migration-kit)の
  DESIGN.md の 18「概要(outline)」。手順 4 の考えの元。2026-12-16 に確かめました
- aiseed.dev「Webを公開する」(https://aiseed.dev/ai-native-ways/software/web/)。CC BY 4.0

2026-09-28 に確かめました。
