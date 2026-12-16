"""aiai-tools の確かめ。手元でも GitHub Actions(.github/workflows/check.yml)でも、同じこれを動かす。

    python checks/check.py                  # 全部
    python checks/check.py python kakunin   # Python の試験と文法、出典の日付
    python checks/check.py rust             # Rust の拡張を組み、試験を動かす(maturin、numpy、netCDF4、xarray が要る)

packages/ の試験には、それぞれの部品と pytest が要る(.github/workflows/check.yml の一覧)。

呼び方と出し方は flet-tools の checks/check.py と揃える(2026-12-12 に両方の管理者が決めた)。
what は並べた順ではなく、python、rust、kakunin の順に動かす。失敗しても最後まで続け、最後の行は
「全部通った」か「通らなかった: …」。終わりのコードは 0 か 1。

調べる物は、リポジトリから探す:
- python: test_*.py のあるフォルダーで unittest を動かし、ほかの .py は py_compile で文法だけ見る。
  packages/<名前>/ で Cargo.toml の無い物は、src を道に入れて(ほかのパッケージの src も)tests/ を動かす(pyproject.toml に
  pytest があれば pytest、無ければ unittest)
- rust: packages/<名前>/ で Cargo.toml と pyproject.toml がある物。maturin で wheel を組み、
  仮の場所に入れて tests/ を動かす
- kakunin: 文書(.md と .adoc)の出典に、確かめた日が付いているか。古さは見ない(古さは、作業を
  始めるときの tools/kakunin.py --fetch で見る)。写した他人の物(vendor/)は見ない

途中で出る物(__pycache__、Rust の target/、wheel)は、仮のフォルダーに出し、リポジトリに残さない。
maturin は --maturin、環境変数 MATURIN、PATH の順に探す。標準ライブラリだけで書く。
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHATS = ["python", "rust", "kakunin"]
SKIP_PARTS = {".git", ".venv", "vendor", "node_modules", "__pycache__"}


def tracked(*names: str) -> list[Path]:
    """名前が names のどれかに合うファイル。git が追う物と、まだ追っていないが無視もしない物。
    git が無ければ、フォルダーを歩く。"""
    try:
        out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             cwd=ROOT, check=True, capture_output=True).stdout
        files = [ROOT / p for p in out.decode().split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        files = list(ROOT.rglob("*"))
    return sorted({p for p in files if any(fnmatch.fnmatch(p.name, n) for n in names)
                   and p.is_file() and not SKIP_PARTS & set(p.relative_to(ROOT).parts)})


def packages(rust: bool) -> list[Path]:
    return sorted(p.parent for p in ROOT.glob("packages/*/pyproject.toml")
                  if (p.parent / "Cargo.toml").is_file() == rust)


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


def run(cmd: list[str], cwd: Path, env: dict | None = None) -> bool:
    print(f"\n$ {' '.join(cmd)}   ({rel(cwd) if cwd != ROOT else '.'})", flush=True)
    return subprocess.run(cmd, cwd=cwd, env=env).returncode == 0


def check_python(env: dict) -> list[str]:
    failed = []
    under_packages = [ROOT / "packages"]
    # どのパッケージも、ほかのパッケージの src を道に入れて試す(pywashi は mdit-py-cjk-friendly と
    # pyasciidoc を使う)。PyPI の版でなく、このリポジトリの今の物どうしで合うかを見る
    srcs = os.pathsep.join(str(p / "src") for p in packages(rust=False))
    for pkg in packages(rust=False):
        e = dict(env, PYTHONPATH=str(pkg / "src") + os.pathsep + srcs)
        if "pytest" in (pkg / "pyproject.toml").read_text(encoding="utf-8"):
            # .pytest_cache をパッケージの中に作らせない
            cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
        else:
            cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
        if not run(cmd, pkg, e):
            failed.append(f"python {rel(pkg)}")
    test_dirs = sorted({p.parent for p in tracked("test_*.py")
                        if not any(p.is_relative_to(d) for d in under_packages)})
    for d in test_dirs:
        if not run([sys.executable, "-m", "unittest", "discover", "-p", "test_*.py"], d, env):
            failed.append(f"python {rel(d)}")
    # 試験の無い物も、文法だけは見る(部品が入っていなくても見られる)
    files = tracked("*.py")
    if files and not run([sys.executable, "-m", "py_compile", *[rel(f) for f in files]], ROOT, env):
        failed.append("python py_compile")
    return failed


def find_maturin(arg: str | None) -> str | None:
    if arg:
        return arg
    if os.environ.get("MATURIN"):
        return os.environ["MATURIN"]
    return shutil.which("maturin") or (str(Path(sys.executable).parent / "maturin")
                                       if (Path(sys.executable).parent / "maturin").is_file() else None)


def check_rust(env: dict, maturin: str | None) -> list[str]:
    pkgs = packages(rust=True)
    if pkgs and not maturin:
        print("\nmaturin が見つかりません。--maturin で渡すか、入れてください", flush=True)
        return [f"rust {rel(p)}" for p in pkgs]
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        for pkg in pkgs:
            work = Path(tmp) / pkg.name
            e = dict(env, CARGO_TARGET_DIR=str(work / "target"))
            ok = run([maturin, "build", "--release", "--interpreter", sys.executable,
                      "--out", str(work / "dist")], pkg, e)
            if ok:
                wheels = sorted((work / "dist").glob("*.whl"))
                ok = bool(wheels) and run([sys.executable, "-m", "pip", "install", "--quiet", "--no-deps",
                                           "--target", str(work / "site"), str(wheels[-1])], pkg, e)
            if ok:
                # 組んだ物を使う: パッケージの中の python/ は道に入れない。tests/ だけを写して動かす
                shutil.copytree(pkg / "tests", work / "tests", ignore=shutil.ignore_patterns("__pycache__"))
                e = dict(e, PYTHONPATH=str(work / "site"))
                ok = run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], work, e)
            if not ok:
                failed.append(f"rust {rel(pkg)}")
    return failed


def check_kakunin(env: dict) -> list[str]:
    docs = [rel(p) for p in tracked("*.md", "*.adoc")]
    e = dict(env, PYTHONPATH=str(ROOT / "packages" / "aiai-kakunin" / "src"))
    # 日付の無い物だけを見る: --days を大きくして、古さでは落とさない
    if not run([sys.executable, "-m", "aiai_kakunin.cli", "--days", "100000", *docs], ROOT, e):
        return ["kakunin 出典に確かめた日が無い"]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="aiai-tools の確かめ")
    parser.add_argument("what", nargs="*", choices=WHATS, help="何を確かめるか(無ければ全部)")
    parser.add_argument("--maturin", help="使う maturin の道(既定は環境変数 MATURIN、PATH)")
    args = parser.parse_args(argv)
    what = args.what or WHATS
    failed: list[str] = []
    with tempfile.TemporaryDirectory() as cache:
        env = dict(os.environ, PYTHONPYCACHEPREFIX=cache, PYTHONDONTWRITEBYTECODE="1")
        if "python" in what:
            failed += check_python(env)
        if "rust" in what:
            failed += check_rust(env, find_maturin(args.maturin))
        if "kakunin" in what:
            failed += check_kakunin(env)
    print("\n" + ("通らなかった: " + ", ".join(failed) if failed else "全部通った"), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
