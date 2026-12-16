# パッケージ

aiai tools のスキルで作った物のうち、ほかのアプリでも使える部品を、パッケージとして置きます。
Flet のパッケージは [flet-tools](https://github.com/aiseed-dev/flet-tools) に置き、それ以外をここに置きます。
どれも MIT で、パッケージごとに PyPI に出します(タグ `<名前>-v<版>` を push すると、
`.github/workflows/publish-<名前>.yml` が出します)。

| パッケージ | 中身 |
|---|---|
| [aiai-kakunin](aiai-kakunin/) | 文書の出典(URL)と確かめた日を集め、確かめ直す物を出す(`kakunin` のコマンド) |
| [cf-publish](cf-publish/) | Cloudflare の Pages、R2、Workers に、Python から出す(wrangler も Node.js も要らない)。aiseed-dev/cf-publish から移した(2026-12-12) |
| [mdit-py-cjk-friendly](mdit-py-cjk-friendly/) | markdown-it-py で、日本語、中国語、韓国語の改行に余計な空白を入れず、全角の約物の隣でも強調が効くようにする。aiseed-dev/mdit-py-cjk-friendly から移した(2026-12-12) |
| [pyasciidoc](pyasciidoc/) | AsciiDoc を HTML にする(日本語、中国語、韓国語の隣でも強調が効く。markdown-it-py の上に作った)。aiseed-dev/pyasciidoc から移した(2026-12-17) |
| [pywashi](pywashi/) | Markdown と AsciiDoc から、日本語の組版の HTML と PDF を作る(`washi` のコマンド)。前の名前は washi-md。aiseed-dev/pywashi から移した(2026-12-17) |
| [nc4rs](nc4rs/) | NetCDF-4 と classic を C を使わずに読み書きする(netCDF4 に近い使い方と xarray)。Rust の netcdf-rust を使う |

flet-gpumap は flet-tools に移し、flet-tools から PyPI に出ました(0.1.0、2026-11-08)。

試験は、リポジトリの一番上で `python checks/check.py` を動かすと、ほかの物とまとめて動きます。pywashi は mdit-py-cjk-friendly と
pyasciidoc を、pyasciidoc は mdit-py-cjk-friendly を使うので、PyPI の版ではなく、このリポジトリの今の物どうしで試します。
