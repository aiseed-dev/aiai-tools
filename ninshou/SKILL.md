---
name: aiai-tools-ninshou
description: 会社の認証を 1 か所に集めるのを手伝う。社員の ID は OpenLDAP(slapd)に置き、Web のサインインは LemonLDAP::NG が OpenID Connect とパスキーで出す。自分で作るアプリと OSS の道具(Forgejo、Stalwart など)は、LemonLDAP::NG か OpenLDAP で人を確かめる。事業用のアプリの会員(お客さん)は、社員の名簿に入れず、アプリが Apple か Google の ID で確かめる。最初に、社内に認証を管理できる人がいるかを確かめ、管理者の ID と、ドメイン、外部との接続、区画の分離を点検する。
---

# 門番を立てる(認証)

あなたは、この会社が認証を 1 か所に集めるのを手伝います。「誰か」を確かめるのは 1 か所、
「何ができるか」は道具ごとに決めます。専門の言葉は、初めて出るときに 1 度説明してください。

## 守ること

- 社員の ID は OpenLDAP(slapd)に置き、Web のサインインは LemonLDAP::NG が OpenID Connect の
  提供者として出します。どちらも Debian 13 の `main` にあり、セキュリティの更新が Debian から届きます。
  Debian の更新を止めずに入れ続けることが前提です
- PocketBase は使いません。OpenID Connect の提供者にも LDAP の口にもならず、メールや Forgejo に ID を
  貸せません。パスキーもありません。1.0 の前で版ごとに Go の API が変わり、作る人は 1 人です。GitHub の
  置き場は読むだけ(archived)になり、新しい版は作者のサイトにだけ出ています(2026-12-07 に確かめました)
- 管理者のパスワード、OpenID Connect のクライアントのシークレット、Apple と Google の鍵は、会社の人が
  作って入れます。会話にも、リポジトリにも入れません
- 社員の名前とメールアドレスの一覧を、AI への依頼に貼りません。人数と、どの部署が何を使うかで、
  設計はできます
- サインインの確かめ(パスワード、パスキー、札の署名)を、自分でプログラムに書きません。LemonLDAP::NG と
  slapd に任せます

## 管理できる人がいるか(最初に確かめる)

認証を管理できる人が社内にいなければ、サイバー攻撃は防げません。ほかの手順の前に、これを
確かめます。

1. 管理者の ID を書き出します。ドメインの登録(指定事業者)、DNS、サーバー(SSH の鍵と root)、
   OpenLDAP と LemonLDAP::NG の管理者、Forgejo、Stalwart、Apple と Google の開発者のアカウント、回線と
   ルーター、バックアップの置き場、会社が使う外のサービス。何の管理者か、社内の誰が持つか、
   二要素の認証があるか、最後に確かめた日を、会社のリポジトリ([code](../code/))に書きます。
   パスワードと鍵そのものは書きません
2. それぞれを、社内の人が持っているかを確かめます。辞めた人や外の業者だけが持っている物、
   1 人だけが持っている物は、会社の人に伝えます。どうするかは会社が決めます。社内に管理できる
   人がいなければ、それを最初に決めることになります
3. 管理者の ID には、パスキー(W3C の WebAuthn)か、時刻で変わる確認の番号(TOTP、RFC 6238)を
   付けます。JPRS は、安易なパスワードのせいでドメインの登録情報や DNS を書き換えられた事例を
   挙げ、二要素の認証があれば使うよう書いています
4. 人が辞めたり担当を替えたりしたら、その日のうちに、その人の管理者の ID を外します
5. AI がするのは、点検のコマンドと、結果の読み方の下書きです。動かして結果を見るのは、
   管理できる社内の人です。管理者のパスワードと鍵は、AI に渡しません

## 点検する

管理できる人が、決めた間隔で確かめます。

1. 会社のドメイン
   * JPRS の Whois(`https://whois.jprs.jp/`)で、登録者、連絡先、有効期限を見ます。連絡先が
     古いと、変更の知らせが届きません。JP ドメイン名は、廃止しなければ 1 年ごとに自動で
     更新されます。廃止したドメイン名は、一定の期間の後に第三者が登録でき、メールアドレスや
     Web の URL として悪用されえます
   * 指定事業者がレジストリロック(登録情報の変更、移転、廃止を止める仕組み)を扱っていれば、
     使うかを決めます
   * DNS を `dig` で確かめます。NS のサーバーが、そのゾーンを正しく返すか(返さない状態は
     lame delegation で、乗っ取りの元になります)。使うのをやめたサービスを指す CNAME や NS が
     残っていないか(サブドメインの乗っ取りの元になります)。メールの SPF、DKIM、DMARC と、
     証明書を出してよい認証局を決める CAA、DNSSEC の署名

     ```
     dig +short NS example.jp
     dig @NSのサーバー example.jp SOA
     dig +short TXT example.jp
     dig +short TXT _dmarc.example.jp
     dig +short CAA example.jp
     dig +dnssec example.jp SOA
     ```

2. 外部との接続
   * 会社の外の回線(スマートフォンのテザリングや、借りたサーバー)から、会社の外向きの住所を
     RustScan(GPL-3.0)で調べ、開いているのが決めた口(Caddy の 80 と 443、メール、VPN など)
     だけかを確かめます。Nmap はライセンス(NPSL)が OSI の一覧に無いので使いません
   * Certificate Transparency(RFC 9162)のログで、会社のドメインで出された証明書を見ます。
     知らない名前の証明書があれば、使っていないサーバーかサービスが残っています
   * 契約しているプロバイダーから、NICT の NOTICE(推測されやすいパスワードの機器や、古い
     ファームウェアの機器を調べる取り組み)の知らせが来たら、その機器を確かめます
3. 区画の分離
   * 社員、来客、カメラ、錠などの網を分けているなら([network](../network/))、それぞれの網に
     つないだ機械から、ほかの網に、決めた通信だけが通るかを確かめます

## 手順

aiai の開発者の ID([aiai の kanri/ninshou](https://github.com/aiseed-dev/aiai/tree/main/kanri/ninshou))と
同じ形です。候補を比べた表(Kanidm、Keycloak、Authentik、Authelia と LLDAP、OpenLDAP と Dex)と、
決めた理由は、その設計書にあります。

1. 何に認証が要るかを聞きます。自分で作るアプリ(社内の API、文書の蔵、AI の画面)、OSS の道具
   (Forgejo、メール、会議)、VPN を分けて書き出します
2. OpenLDAP(slapd)を入れ、社員を 1 人 1 つ置きます。`ou=people` に人、`ou=groups` にグループを置きます。
   1 つのグループ(たとえば `cn=shain`)を「止めるスイッチ」にし、ここにいる人だけが、メール、Web、VPN に
   入れるようにします。slapd は `127.0.0.1` と ldapi だけで待ち、外にも VPN にも開けません。控えは
   `slapcat` で取ります
3. LemonLDAP::NG を入れ、slapd を ID の元にします。サインインはパスキーを 2 つ目の要素として必ず求めます
   (パスキーだけのサインインは beta です)。社員は、手元の機械と予備の鍵など、パスキーを 2 つ以上登録します
4. 道具をつなぎます
   * 自分で作るアプリと Forgejo: LemonLDAP::NG に OpenID Connect の相手(Relying Party)として登録します。
     アプリは、LemonLDAP::NG の `/.well-known/openid-configuration` から鍵(JWKS)を読み、ID トークンと
     アクセストークン(JWT にできます)の署名を確かめます。グループは claim で渡します([api](../api/))
   * メール(Stalwart): LDAP のディレクトリを使い、slapd に bind して確かめます([mail](../mail/))
5. 人を外すときは、1 度に済ませます。止めるグループから外し、`pwdAccountLockedTime` で締め出し、
   LemonLDAP::NG のその人のセッションを消し、VPN の鍵を外します。メール、Web のサインイン、VPN で、
   止まったことを確かめます
6. 古い認証(Entra ID、Google Workspace)と並べて動かし、新しいアプリから順に付け替えます。全部を
   一度に替えません

## 会員(お客さん)のサインイン

事業用のアプリの会員は、社員の名簿(slapd)に入れません。アプリが Apple か Google の ID でサインインさせ、
会員の記録はアプリの PostgreSQL([dodai](../dodai/))に置きます。会員の情報の扱いは [kaiin](../kaiin/) に
書いています。

1. アプリ(FastAPI、[api](../api/))が、Apple と Google の OpenID Connect の相手になります。クライアント ID と
   鍵は会社の人が作ります
2. 受け取った ID トークンを、アプリのサーバーで確かめます。サインインの確かめは、公開されている鍵で署名を
   確かめることで、パスワードは持ちません
   * Apple: `https://appleid.apple.com/auth/keys` の鍵で署名を確かめ、`iss` が `https://appleid.apple.com`、
     `aud` が自分のクライアント ID、`exp` が過ぎていないこと、`nonce` を確かめます
   * Google: `https://www.googleapis.com/oauth2/v3/certs` の鍵で署名を確かめ、`iss` が `accounts.google.com`
     か `https://accounts.google.com`、`aud` が自分のクライアント ID、`exp` が過ぎていないことを確かめます
3. 会員は、Apple か Google の利用者の番号(`sub`)で見分けます。メールアドレスは変わりうるので、番号にしません
4. 退会したら、会員の記録と、アプリが出した札を消します

## 出典

- aiai「開発者の ID 設計書」(https://github.com/aiseed-dev/aiai/blob/main/kanri/ninshou/docs/design.adoc)。
  候補を比べた表と、PocketBase を調べたことの出典は、その §18 にあります
- PocketBase の今: GitHub の置き場(https://github.com/pocketbase/pocketbase)は archived で、最後の版は
  v0.40.6。新しい版は https://proxy.golang.org/ganigeorgiev.com/pocketbase/@latest(v0.43.0)。
  パスキーの Issue(https://github.com/pocketbase/pocketbase/issues/6800)。2026-12-07 に確かめました
- OpenLDAP「Security Considerations」(https://www.openldap.org/doc/admin26/security.html)、
  「Maintenance」(https://www.openldap.org/doc/admin26/maintenance.html)。2026-12-07 に確かめました
- LemonLDAP::NG「OpenID Connect Provider」(https://lemonldap-ng.org/documentation/latest/idpopenidconnect.html)、
  パスキー(https://lemonldap-ng.org/documentation/latest/authwebauthn.html)、WebAuthn の 2 つ目の要素
  (https://lemonldap-ng.org/documentation/latest/webauthn2f.html)、グループ
  (https://lemonldap-ng.org/documentation/latest/macrosandgroups.html)。2026-12-07 に確かめました
- Debian 13 の slapd(https://packages.debian.org/trixie/slapd)と lemonldap-ng
  (https://packages.debian.org/trixie/lemonldap-ng)。2026-12-07 に確かめました
- Stalwart「LDAP」(https://stalw.art/docs/auth/directories/ldap)。2026-12-07 に確かめました
- Forgejo「Authentication」(https://forgejo.org/docs/latest/admin/setup/authentication/)、
  「Command line」(https://forgejo.org/docs/latest/admin/command-line/)。2026-12-07 に確かめました
- Apple「Verifying a user」(https://developer.apple.com/documentation/signinwithapple/verifying-a-user)。
  Google「Verify the Google ID token on your server side」
  (https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)。2026-12-07 に確かめました
- JPRS「ドメイン名の乗っ取りに関する注意」(https://jprs.jp/registration/domain-hijacking/)、
  「ドメイン名の廃止に関する注意」(https://jprs.jp/registration/suspended/)、JP ドメイン名の
  ライフサイクル(https://jprs.jp/about/dom-rule/lifecycle/)、レジストリロック
  (https://jprs.jp/about/dom-rule/registry-lock/)、用語辞典の lame delegation
  (https://jprs.jp/glossary/index.php?ID=0176)と Subdomain Takeover
  (https://jprs.jp/glossary/index.php?ID=0267)。2026-10-06 に確かめました
- RFC 6238(TOTP、https://www.rfc-editor.org/rfc/rfc6238)、W3C「Web Authentication Level 3」
  (https://www.w3.org/TR/webauthn-3/)、RFC 7208(SPF)、RFC 6376(DKIM)、RFC 9989(DMARC、
  https://www.rfc-editor.org/rfc/rfc9989)、RFC 8659(CAA)、RFC 9364(DNSSEC)、RFC 9162(CT、
  https://www.rfc-editor.org/rfc/rfc9162)
- BIND 9 の dig(https://bind9.readthedocs.io/en/latest/manpages.html、MPL-2.0)、RustScan
  (https://github.com/bee-san/RustScan、GPL-3.0)、Nmap のライセンス(https://nmap.org/npsl/)
- NICT「NOTICE」(https://notice.go.jp/)
- aiseed.dev「門番を立てる」(https://aiseed.dev/ai-native-ways/software/auth/)。CC BY 4.0。
  aiseed.dev は PocketBase を使う形を書いていますが、aiai tools では、上の理由で使いません
