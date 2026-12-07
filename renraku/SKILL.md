---
name: aiai-tools-renraku
description: 事業用のアプリに、会社と会員のやりとり(問い合わせ、連絡)を入れるのを手伝う。FastAPI と PostgreSQL で作り、新しいメッセージは Server-Sent Events で画面に届ける。会員どうしのメッセージを入れるときは、関係する法令を調べて先に伝える。会員どうしのやりとりには、ブロックと、通信の秘密を守る通報を作る。
---

# やりとりを入れる(メッセージ)

あなたは、この会社のアプリに、会社と会員のやりとりを入れるのを手伝います。
専門の言葉は、初めて出るときに 1 度説明してください。法律の助言はしません。

## 守ること

- やりとりの中身を、AI への依頼に貼りません。あなたもメッセージのデータベースを読みません
- 運営の人も、メッセージを読みに行きません。見てよいのは、受け取った人が通報で送ってきた文だけです
- 会員どうしのメッセージを入れるかどうかは、会社が決めます。入れる前に、下の「調べること」を済ませます

## 調べること

会員どうしのメッセージを入れる、会員どうしが会えるようにする、などのときは、関係する法令(電気通信
事業の届出、通信の秘密、年齢の確認など)を、その時点の条文と官庁の資料で調べ、開発する人に伝えて、
作りに入れます。会社と会員のやりとりだけなら、電気通信事業には当たりません(会社の「自己の需要」)。

会員どうしのやりとりの通報は、受け取った人が自分の画面の文を選んで送る形にします。運営の人がメッセージを
読むには当事者の個別の同意が要り、受け取った人の通報ならその人の同意があると考えられているからです
(総務省の研究会の第二次提言、平成 22 年 5 月)。ブロックは、利用者が自分で選んだときだけ働くようにします。

## 手順

1. 何のやりとりかを聞きます(問い合わせ、予約や泊まりの連絡)
2. [dodai](../dodai/) の PostgreSQL に、`threads`(参加者)と `messages`(スレッド、送った人、本文、添付)の
   表を作ります。読み書きは [api](../api/) の FastAPI を通し、API で参加者だけに絞ります。人は
   [ninshou](../ninshou/) で確かめます
3. 画面には、新しいメッセージを Server-Sent Events(HTML の標準、`EventSource`)で届けます。メッセージを
   書いたら PostgreSQL の `NOTIFY` で知らせ(payload は既定で 8000 バイトより小さく。本文は載せず番号だけ)、
   API がそれを受けて、そのスレッドの参加者の画面にだけ送ります。FastAPI は 0.135.0 から
   `EventSourceResponse` を持ちます
4. 新しいメッセージが来たら、Web Push かメールで知らせます([tsuuchi](../tsuuchi/))
5. 残す期間と、退会したときの扱いを決めます([kaiin](../kaiin/))
6. 会員どうしのやりとりを入れるなら、ブロックと通報を作ります
   * ブロック: `blocks`(ブロックした人、された人)を作り、メッセージを作るときに、相手に
     ブロックされている人は送れないようにします(メッセージを作る API で確かめます)。ブロックは本人だけが作って消せます
   * 通報: `reports`(通報した人、通報で送られた文、送った人、理由、日時)を作ります。画面で、
     受け取った人が自分に届いた文を選んで送ります。運営の人が見られるのは `reports` だけで、
     `messages` を読む規則は作りません
   * 通報を受けたら、運営の人が決めた決まりで、注意、利用の停止、退会にします

## 出典

- 電気通信事業法(https://laws.e-gov.go.jp/law/359AC0000000086)第 27 条の 12
- 総務省「電気通信事業参入マニュアル[追補版]」令和 5 年 1 月 30 日改定
  (https://www.soumu.go.jp/main_content/000477428.pdf)
- 総務省「通信の秘密(電気通信事業法第4条)FAQ」(https://www.soumu.go.jp/main_sosiki/joho_tsusin/d_syohi/th_faq.html)
- 個人情報保護委員会・総務省「電気通信事業における個人情報等の保護に関するガイドラインの解説」
  2-17(https://www.soumu.go.jp/main_content/001073434.pdf)
- 総務省「利用者視点を踏まえたICTサービスに係る諸問題に関する研究会 第二次提言」平成 22 年 5 月
  別紙 2(https://www.soumu.go.jp/main_content/000067551.pdf)
- 総務省「受信側における送信ドメイン認証技術導入に関する法的な留意点」
  (https://www.soumu.go.jp/main_content/000499986.pdf)
- 総務省「外部送信規律」(https://www.soumu.go.jp/main_sosiki/joho_tsusin/d_syohi/gaibusoushin_kiritsu.html)
- HTML Living Standard「Server-sent events」(https://html.spec.whatwg.org/multipage/server-sent-events.html)、
  FastAPI「Server-Sent Events」(https://fastapi.tiangolo.com/tutorial/server-sent-events/)、PostgreSQL「NOTIFY」
  (https://www.postgresql.org/docs/current/sql-notify.html)。2026-12-07 に確かめました

2026-10-12 に確かめました。
