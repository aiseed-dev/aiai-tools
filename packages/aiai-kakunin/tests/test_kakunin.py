# SPDX-License-Identifier: MIT
"""python -m unittest discover -s tests   (standard library only, no network)"""
import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiai_kakunin import cli  # noqa: E402

TODAY = datetime.date(2026, 10, 31)


class Kakunin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.old_cwd = os.getcwd()
        os.chdir(self.dir)  # not a git repository

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def dates(self, path, **kw):
        return {u: d for u, _, d in cli.sources(path, **kw)}

    def test_a_date_on_the_same_line_is_used_for_that_source(self):
        p = self.write("a.md", "# 出典\n\n- https://a.example.org/x(2026-01-10 に確かめました)\n"
                               "- https://b.example.org/y\n\n2026-10-01 に確かめました。\n")
        self.assertEqual(self.dates(p, skip=cli.re.compile(r"$^")),
                         {"https://a.example.org/x": "2026-01-10", "https://b.example.org/y": "2026-10-01"})

    def test_kakunin_bi_is_read_as_a_check_date(self):
        p = self.write("a.adoc", "== 出典\n\n* https://www.rfc-editor.org/rfc/rfc5424 確認日 2026-09-01\n"
                                 "* https://www.rfc-editor.org/rfc/rfc5425(確認日: 2026-10-02)\n")
        self.assertEqual(self.dates(p), {"https://www.rfc-editor.org/rfc/rfc5424": "2026-09-01",
                                         "https://www.rfc-editor.org/rfc/rfc5425": "2026-10-02"})

    def test_the_section_then_the_file_give_the_date(self):
        p = self.write("a.md", "# A\n\nhttps://www.cisa.gov/a\n\n2026-05-01 に確かめました。\n\n"
                               "# B\n\nhttps://www.cisa.gov/b\n\n# C\n\n2026-07-01 に確かめました。\n")
        self.assertEqual(self.dates(p), {"https://www.cisa.gov/a": "2026-05-01", "https://www.cisa.gov/b": "2026-07-01"})

    def test_code_examples_and_ignored_sites_are_not_sources(self):
        p = self.write("a.md", "# A\n\n`curl https://api.github.com/x`\n\n```\nhttps://in.code/\n# not a heading\n```\n\n"
                               "https://localhost:8000/ https://www.example.jp/ https://aiai.aiseed.dev/kiji/\n"
                               "https://www.rfc-editor.org/rfc/rfc5905\n")
        self.assertEqual(list(self.dates(p)), ["https://aiai.aiseed.dev/kiji/", "https://www.rfc-editor.org/rfc/rfc5905"])
        self.assertEqual(list(self.dates(p, skip=cli.skip_pattern([r"aiai\.aiseed\.dev(/|$)"]))),
                         ["https://www.rfc-editor.org/rfc/rfc5905"])

    def test_the_ignore_file_in_the_current_folder(self):
        self.write(".kakunin-ignore", "# own sites\naiai\\.aiseed\\.dev(/|$)\n")
        p = self.write("a.md", "https://aiai.aiseed.dev/ https://www.rfc-editor.org/rfc/rfc5905\n")
        self.assertEqual(list(self.dates(p, skip=cli.skip_pattern(None))), ["https://www.rfc-editor.org/rfc/rfc5905"])

    def test_folders_files_and_no_git(self):
        self.write("docs/a.md", "https://www.cisa.gov/a 確認日 2026-10-30\n")
        self.write("docs/sub/b.adoc", "https://www.cisa.gov/b\n")
        self.write("docs/.git/c.md", "https://www.cisa.gov/c\n")
        self.write("docs/d.txt", "https://www.cisa.gov/d\n")
        self.assertEqual(sorted(cli.docs(["docs"])), [os.path.join("docs", "a.md"), os.path.join("docs", "sub", "b.adoc")])
        self.assertEqual(len(cli.docs([])), 2)  # outside git: the files under the current folder
        with self.assertRaises(FileNotFoundError):
            cli.docs(["nothing.md"])

    def test_old_undated_broken_and_moved(self):
        self.write("a.md", "https://www.cisa.gov/old 確認日 2026-01-01\nhttps://www.cisa.gov/new 確認日 2026-10-30\n")
        self.write("b.md", "# B\n\nhttps://www.cisa.gov/none\n")  # no date anywhere in the file
        replies = {"https://www.cisa.gov/old": (200, "https://www.cisa.gov/old"),
                   "https://www.cisa.gov/new": (200, "https://www.cisa.gov/elsewhere"),
                   "https://www.cisa.gov/none": (404, "https://www.cisa.gov/none")}
        text, need = cli.report([], 180, True, cli.SKIP, today=TODAY, fetcher=replies.get)
        marks = {u: m for u, _, m, _ in need}
        self.assertEqual(marks, {"https://www.cisa.gov/old": ["古い"],
                                 "https://www.cisa.gov/new": ["移った(https://www.cisa.gov/elsewhere)"],
                                 "https://www.cisa.gov/none": ["日付なし", "開けない(404)"]})
        self.assertIn("出典の URL は 3 件で、確かめ直す物は 3 件です", text)

    def test_the_oldest_date_of_a_url_written_in_two_places_counts(self):
        self.write("a.md", "https://www.cisa.gov/x 確認日 2026-10-30\n")
        self.write("b.md", "https://www.cisa.gov/x 確認日 2025-01-01\n")
        _, need = cli.report([], 180, False, cli.SKIP, today=TODAY)
        self.assertEqual([(u, d) for u, d, _, _ in need], [("https://www.cisa.gov/x", "2025-01-01")])

    def test_exit_code_and_out_file(self):
        self.write("a.md", "https://www.cisa.gov/x 確認日 2000-01-01\n")
        self.assertEqual(cli.main(["--out", "kekka.md"]), 1)
        with open("kekka.md", encoding="utf-8") as f:
            self.assertIn("| https://www.cisa.gov/x | 2000-01-01 | 古い | a.md |", f.read())
        self.write("a.md", "https://www.cisa.gov/x 確認日 2099-01-01\n")
        self.assertEqual(cli.main(["a.md"]), 0)


if __name__ == "__main__":
    unittest.main()
