# パッケージ

aiai tools のスキルで作った物のうち、ほかのアプリでも使える部品を、パッケージとして置きます。
Flet のパッケージは [flet-tools](https://github.com/aiseed-dev/flet-tools) に置き、それ以外をここに置きます。
どれも MIT で、パッケージごとに PyPI に出します(タグ `<名前>-v<版>` を push すると、
`.github/workflows/publish-<名前>.yml` が出します)。

| パッケージ | 中身 |
|---|---|
| [aiai-kakunin](aiai-kakunin/) | 文書の出典(URL)と確かめた日を集め、確かめ直す物を出す(`kakunin` のコマンド) |
| [nc4rs](nc4rs/) | NetCDF-4 と classic を C を使わずに読み書きする(netCDF4 に近い使い方と xarray)。Rust の netcdf-rust を使う |

flet-gpumap は flet-tools に移し、flet-tools から PyPI に出ました(0.1.0、2026-11-08)。

試験は、リポジトリの一番上で `python checks/check.py` を動かすと、ほかの物とまとめて動きます。
