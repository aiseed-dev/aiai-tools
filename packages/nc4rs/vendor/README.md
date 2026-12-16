# vendor

netcdf-rust(https://github.com/roteiro-gis/netcdf-rust)の hdf5-writer と hdf5-reader の 0.13.0 に、
速くする直しを加えた物です。ライセンスは元のとおり MIT OR Apache-2.0 です
([LICENSE-MIT](LICENSE-MIT)、[LICENSE-APACHE](LICENSE-APACHE))。

- hdf5-writer: データセットごと、チャンクごとの圧縮を rayon で並列にしました(`rayon` の feature。既定で入る)
- hdf5-reader: unshuffle を、範囲の検査をしないバイトの面ごとの写しにし、2 バイトと 4 バイトの要素を特化しました
- hdf5-reader: データセットのフィルター(deflate、shuffle など)を読む `Dataset::filters()` を足しました。nc4rs が、
  読んだファイルのチャンクと圧縮の設定を xarray に渡すのに使います(upstream.patch には入れていません)

deflate を zlib-rs にするのは、nc4rs の Cargo.toml の flate2 の feature で決めています(ここは元のまま)。
0.9.1 のときは、読み終えた変数を丸ごと取っておく置き場(32MB まで)も切っていましたが、0.13.0 では元のままに
しました。Python からの読みの速さは変わりませんでした(2026-12-17)。

crates.io の 0.13.0 を `cargo package` で作った形から、試験とベンチマーク(`[[test]]` と `[dev-dependencies]`)を
外しています。直しは上流に提案する予定です。上流に入ったら、ここは消して crates.io の物を使います。

2026-12-17 に、Rust だけで測った速さ(24 コアの PC、ECMWF Open Data 0.25° の 1 ステップ、int16、shuffle、
deflate 4。どちらも zlib-rs):

| | 元の 0.13.0 | 直した 0.13.0 |
|---|---|---|
| 書き、地上(36 変数、36MB) | 0.76 s | 0.17 s |
| 書き、気圧面(148MB) | 3.21 s | 0.60 s |
| 読み、変数を 1 つずつ、気圧面 | 0.69 s | 0.60 s |

読んだ値の合計は、どちらも同じでした。Python から xarray で圧縮して書くと、元の 0.13.0 では netCDF4 と同じ速さ
(気圧面 4.9 秒)、直した 0.13.0 では 2.1 秒でした。

`upstream.patch` は、上流の v0.13.0 に当てる形の同じ直しです(`git am` で当てられます。上流の試験、`--no-default-features`、
clippy と rustfmt を通しました)。
