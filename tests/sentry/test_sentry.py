#!/usr/bin/python3
"""Tests of kiln-sentry's accepting and of what it says about old data. No root, no network."""
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts/kiln-sentry")


def load():
    loader = importlib.machinery.SourceFileLoader("kiln_sentry", PATH)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("kiln_sentry", loader))
    loader.exec_module(m)
    return m


FOUND = [["TO LOOK AT", "dexide", "New software: local-bin/dexide."],
         ["POSSIBLE THREAT", "ssh", "A new ssh key for root."],
         ["TO LOOK AT", "sixide", "New software: local-bin/sixide."]]


class Accept(unittest.TestCase):
    def setUp(self):
        self.s = load()

    def test_only_what_is_named_goes(self):
        gone, kept = self.s.accept(FOUND, ["dexide", "sixide"])
        self.assertEqual([f[1] for f in gone], ["dexide", "sixide"])
        self.assertEqual([f[1] for f in kept], ["ssh"])

    def test_no_word_accepts_nothing(self):
        self.assertEqual(self.s.accept(FOUND, []), ([], FOUND))

    def test_unknown_word_accepts_nothing(self):
        self.assertEqual(self.s.accept(FOUND, ["nosuch"])[0], [])

    def test_blank_words_accept_nothing(self):
        for words in ([""], [" "], ["", " "]):
            self.assertEqual(self.s.accept(FOUND, words), ([], FOUND))

    def test_the_text_is_not_matched(self):
        self.assertEqual(self.s.accept(FOUND, ["software"])[0], [])

    def test_all(self):
        self.assertEqual(self.s.accept(FOUND, ["all"]), (FOUND, []))


class Updated(unittest.TestCase):
    def live(self, log):
        s = load()
        with tempfile.NamedTemporaryFile("w", suffix=".log") as f:
            f.write(log)
            f.flush()
            s.PACMAN_LOG = f.name
            r = s.Report({})
            s.check_updated(r)
        return r.live

    def run_of(self, days, cmd="-Syu", done=True):
        t = time.strftime("[%Y-%m-%dT%H:%M:%S+0000]", time.gmtime(time.time() - days * 86400))
        return "%s [PACMAN] Running 'pacman %s'\n%s [PACMAN] starting full system upgrade\n%s" % (
            t, cmd, t, "%s [ALPM] transaction completed\n" % t if done else "")

    def test_recent(self):
        self.assertEqual(self.live(self.run_of(20) + self.run_of(2)), [])

    def test_old(self):
        self.assertIn("last full system update", self.live(self.run_of(9))[0][2])

    def test_download_only_does_not_count(self):
        self.assertEqual(len(self.live(self.run_of(9) + self.run_of(1, "-Syuw", done=False))), 1)

    def test_a_later_install_does_not_complete_a_download(self):
        other = "[2026-12-30T00:00:00+0000] [PACMAN] Running 'pacman -S x'\n[2026-12-30T00:00:00+0000] [ALPM] transaction completed\n"
        self.assertEqual(len(self.live(self.run_of(1, "-Syuw", done=False) + other)), 1)

    def test_never(self):
        self.assertIn("never seen", self.live("")[0][2])


class Age(unittest.TestCase):
    def age(self, answer, code=0):
        s = load()
        s.run = lambda *a, **k: (code, answer)
        return s.advisory_age()

    def test_counts_and_newest(self):
        new = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400))
        text = self.age('[{"date": "2020-01-01"}, {"date": "%s"}]' % new)
        self.assertIn("1 advisories in 12 months, the newest of " + new, text)

    def test_hostile_or_broken_answers(self):
        for bad in ('[{"date": "\\ud800"}]', '[{"date": 5}]', "[1]", "{}", "no", "", '[{"x": 1}]', "null"):
            text = self.age(bad)
            text.encode()
            self.assertIn("could not be read", text, bad)
        self.assertIn("could not be read", self.age('[{"date": "2026-01-01"}]', code=28))

    def test_nothing_of_a_failing_answer_gets_out(self):
        s = load()

        def fail(*a, **k):
            raise UnicodeDecodeError("utf-8", b"SECRET WORDS", 0, 1, "bad")
        s.run = fail
        self.assertEqual(s.advisory_age(), "the age of Arch's list could not be read")
        self.assertIn("could not be read", self.age("[" * 200000))

    def test_run_survives_bad_bytes(self):
        self.assertEqual(load().run("printf", "a\\377b"), (0, "a\ufffdb"))

    def test_audit_keeps_its_old_findings(self):
        s = load()
        s.run = lambda *a, **k: (0, "curl is affected by CVE-1. High risk!\n")
        r = s.Report({})
        s.check_audit(r)
        self.assertIn("curl", r.live[0][2])
        self.assertIn("1 packages, high risk: curl", r.facts[0])


if __name__ == "__main__":
    unittest.main()
