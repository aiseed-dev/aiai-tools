# SPDX-License-Identifier: MIT
"""Lists the sources the documents rest on, and which ones need checking again.

    kakunin [PATH ...] [--days 180] [--fetch] [--out 確認の結果.md] [--ignore REGEX ...]

Every fact comes with its source (a URL) and the day it was checked, written
"2026-09-25 に確かめました" or "確認日 2026-09-25". This reads .md and .adoc files and
gives each URL a check date: the date on the URL's own line if it has one,
else the latest date of its section (the text between two headings), else
the file's latest date. It lists:

    old       checked more than --days days ago
    no date   no check date on the line, in the section or in the file
    broken    with --fetch: the page did not open (an error, or 4xx/5xx)
    moved     with --fetch: the page now answers from another address

The files read are the PATHs given (files, or folders read through), or with
none, the .md and .adoc files git tracks; outside a git repository, those
under the current folder.

Not counted as sources: addresses written as code (inside `backticks`, or in
a ---- or ``` block), which name how something works; addresses in examples
(localhost, 127.0.0.1, example.*); and addresses matching --ignore or a line
of .kakunin-ignore in the current folder (your own sites, which are guides,
not sources).

The report holds only URLs and file names, so it can be pasted into an issue
as it is. It exits with 1 when something needs checking, so a scheduled job
can tell. Only the standard library is used.
"""
import argparse
import collections
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from aiai_kakunin import __version__

URL = re.compile(r"https?://[^\s)(<>\"'`、。,|\]]+")
# "2026-09-25 に確かめました" or "確認日 2026-09-25" (also "確認日: 2026-09-25")
CHECKED = re.compile(r"(\d{4}-\d{2}-\d{2}) に確かめ|確認日[ \t:：]*(\d{4}-\d{2}-\d{2})")
HEADING = re.compile(r"^(#{1,6} |={1,6} |\.[^\s.])")
# Addresses in examples and settings, and hosts that are not plain ASCII: not sources
SKIP = re.compile(r"://(127\.0\.0\.1|localhost|[^/]*\.example(\.|/|$)|[^/]*example\.(jp|com)"
                  r"|[^/]*[^\x00-\x7f])")
# Code: fenced blocks (---- or ```) and `inline` spans
CODE = re.compile(r"^(-{4,}|`{3,}).*?^\1[ \t]*$|`[^`\n]*`", re.S | re.M)
DOCS = (".md", ".adoc")


def dates_in(text):
    return [a or b for a, b in CHECKED.findall(text)]


def git_docs():
    out = subprocess.run(["git", "ls-files", "-z", "*.md", "*.adoc"], capture_output=True, check=True)
    return [p for p in out.stdout.decode().split("\0") if p]


def walk_docs(paths):
    """The .md and .adoc files among the paths, reading folders through (not .git)."""
    found = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d != ".git")
                found += [os.path.normpath(os.path.join(root, f)) for f in sorted(files) if f.endswith(DOCS)]
        elif os.path.isfile(p):
            found.append(p)
        else:
            raise FileNotFoundError(p)
    return found


def docs(paths):
    if paths:
        return walk_docs(paths)
    try:
        return git_docs()
    except (OSError, subprocess.CalledProcessError):  # not in a git repository, or no git
        return walk_docs(["."])


def sources(path, skip=SKIP):
    """[(url, section heading, check date or None)] of one file."""
    with open(path, encoding="utf-8") as f:
        text_all = f.read()
    lines = CODE.sub(lambda m: "\n" * m.group(0).count("\n"), text_all).split("\n")
    sections, head, body = [], path, []
    for line in lines:
        if HEADING.match(line) and body:
            sections.append((head, body))
            head, body = line.strip(), []
        elif HEADING.match(line):
            head = line.strip()
        else:
            body.append(line)
    sections.append((head, body))
    file_dates = dates_in(text_all)
    file_date = max(file_dates) if file_dates else None
    out = []
    for head, body in sections:
        dates = dates_in("\n".join(body))
        section_date = max(dates) if dates else file_date
        for line in body:
            own = dates_in(line)
            for u in URL.findall(line):
                u = u.rstrip(".")
                if not skip.search(u):
                    out.append((u, head, max(own) if own else section_date))
    return out


def fetch(url):
    """(status, final url) of opening a page; status is a number or an error.

    A DOI always leads on to the publisher, and many publishers turn scripts
    away, so a DOI is asked of the DOI system itself: does the number exist."""
    if url.startswith(("https://doi.org/", "http://doi.org/")):
        doi = url.split("doi.org/", 1)[1]
        try:
            with urllib.request.urlopen(f"https://doi.org/api/handles/{doi}", timeout=20) as r:
                code = json.load(r).get("responseCode")
        except urllib.error.HTTPError as e:
            return e.code, url
        except Exception as e:
            return type(e).__name__, url
        return (200 if code == 1 else f"DOI が見つからない({code})"), url
    req = urllib.request.Request(url, headers={"User-Agent": f"aiai-kakunin/{__version__} (checking sources)"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, url
    except Exception as e:  # network errors: the reason is the report
        return type(e).__name__, url


def moved(url, final):
    """Whether the page answered from another place (a query added on the way is not a move)."""
    a, b = urllib.parse.urlsplit(url), urllib.parse.urlsplit(final)
    return (a.netloc.lower(), a.path.rstrip("/")) != (b.netloc.lower(), b.path.rstrip("/"))


def skip_pattern(extra):
    """SKIP, and the --ignore patterns and the lines of .kakunin-ignore (# starts a comment)."""
    pats = list(extra or [])
    if os.path.isfile(".kakunin-ignore"):
        with open(".kakunin-ignore", encoding="utf-8") as f:
            pats += [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]
    if not pats:
        return SKIP
    return re.compile(SKIP.pattern + "|" + "|".join(f"(?:{p})" for p in pats))


def report(paths, days, do_fetch, skip, today=None, fetcher=fetch):
    today = today or datetime.date.today()
    found = collections.defaultdict(list)  # url -> [(file, heading, date)]
    for path in docs(paths):
        for url, head, date in sources(path, skip):
            found[url].append((path, head, date))
    rows = []
    for url, places in sorted(found.items()):
        dates = [d for _, _, d in places if d]
        date = min(dates) if dates else None
        marks = []
        if date is None:
            marks.append("日付なし")
        elif (today - datetime.date.fromisoformat(date)).days > days:
            marks.append("古い")
        if do_fetch:
            status, final = fetcher(url)
            if not isinstance(status, int) or status >= 400:
                marks.append(f"開けない({status})")
            elif moved(url, final):
                marks.append(f"移った({final})")
        rows.append((url, date, marks, sorted({p for p, _, _ in places})))
    need = [r for r in rows if r[2]]
    lines = [f"# 出典の確認({today})", "",
             f"出典の URL は {len(rows)} 件で、確かめ直す物は {len(need)} 件です"
             f"(古い: {days} 日より前に確かめた物{'、開けるかも見ました' if do_fetch else ''})。", ""]
    if need:
        lines += ["| 出典 | 確かめた日 | 見る所 | 書いてあるファイル |", "|---|---|---|---|"]
        lines += [f"| {u} | {d or '-'} | {'、'.join(m)} | {'、'.join(ps)} |" for u, d, m, ps in need]
    return "\n".join(lines) + "\n", need


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kakunin", description="出典の URL と確かめた日を集め、確かめ直す物を出します")
    ap.add_argument("paths", nargs="*", help="読むファイルかフォルダー(無ければ git の追跡するファイル)")
    ap.add_argument("--days", type=int, default=180, help="これより前に確かめた物を「古い」とします(既定 180 日)")
    ap.add_argument("--fetch", action="store_true", help="それぞれの URL を開いて、開けるかを見ます")
    ap.add_argument("--out", help="結果を Markdown で書くファイル(Issue に貼れます)")
    ap.add_argument("--ignore", action="append", metavar="REGEX",
                    help="出典に数えない URL(自分のサイトなど)。何度でも書けます")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    a = ap.parse_args(argv)
    text, need = report(a.paths, a.days, a.fetch, skip_pattern(a.ignore))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"{a.out} に書きました")
    print(text, end="")
    return 1 if need else 0


if __name__ == "__main__":
    sys.exit(main())
