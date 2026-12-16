# リリース手順（PyPIへの公開）

公開は**タグの push だけ**で完了する。GitHub Actions
（aiai-tools の `.github/workflows/publish-pyasciidoc.yml`）が Trusted Publishing（OIDC）で
PyPI にアップロードするため、手元での build / twine は不要。

## 手順

```bash
# 1. バージョンを上げる ── 定義箇所はここだけ
#    （pyproject.toml は dynamic version。実体は __init__.py の __version__）
vi packages/pyasciidoc/src/pyasciidoc/__init__.py      # __version__ = "X.Y.Z"

# 2. CHANGELOG.md に節を書く
#    ## X.Y.Z (日付) — 変更点

# 3. テスト(aiai-tools の一番上で。ほかのパッケージと一緒に試す)
python checks/check.py python

# 4. コミットして push
git commit -m "pyasciidoc: X.Y.Z" -- packages/pyasciidoc
git push origin main

# 5. タグを打って push（pyasciidoc-v つき ── これが公開トリガー）
git tag pyasciidoc-vX.Y.Z
git push origin pyasciidoc-vX.Y.Z
```

## 確認

- <https://github.com/aiseed-dev/aiai-tools/actions> ── publish が緑になるまで1〜2分
- <https://pypi.org/project/pyasciidoc/> ── 新バージョンが見えれば完了

## 注意

- **バージョンの実体は `packages/pyasciidoc/src/pyasciidoc/__init__.py` の `__version__`**。
  pyproject.toml を書き換えても効かない（`[tool.hatch.version]` 参照）。
- 同じバージョン番号は PyPI に二度上げられない。タグを打つ前に
  `python -c "import pyasciidoc; print(pyasciidoc.__version__)"` で確認。
- PyPI公開はユーザー自身が行う（Claudeはpushしない）。

## 置き場所(2026-12-17 から)

2026-12-17 に、aiseed-dev/pyasciidoc から aiseed-dev/aiai-tools の `packages/pyasciidoc` に移った(履歴は写して
いない。元のリポジトリはアーカイブにする)。前のタグは `v<版>` だった。PyPI の Trusted Publishing は、
GitHub owner=`aiseed-dev`、repository=`aiai-tools`、workflow=`publish-pyasciidoc.yml`、environment=`pypi`
に登録し直す(発注者)。
