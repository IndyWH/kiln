#!/usr/bin/python3
"""Tests for kiln-watch: a new NVIDIA driver among the waiting updates is flagged before install."""
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
PATH = os.path.join(HERE, "..", "..", "scripts", "kiln-watch")
loader = importlib.machinery.SourceFileLoader("kiln_watch", PATH)
spec = importlib.util.spec_from_loader("kiln_watch", loader)
w = importlib.util.module_from_spec(spec)
loader.exec_module(w)

KILN = ["7.3.4-1-cachyos-kiln", "7.3.4-1-cachyos"]
STOCK = ["7.3.4-1-cachyos", "6.18.60-2-cachyos-lts"]


class DriverWaiting(unittest.TestCase):
    def check(self, lines, modules=KILN):
        r = w.Report()
        with mock.patch.object(w.os, "listdir", return_value=modules):
            w.check_driver_waiting(r, lines)
        return r.attention

    def test_new_driver_flagged(self):
        found = self.check(["mesa 3:26.2.6-1 -> 3:26.3.1-4",
                            "nvidia-utils 620.70.06-2 -> 620.75.02-1"])
        self.assertEqual(len(found), 1)
        self.assertIn("620.75.02", found[0])
        self.assertIn("620.70.06", found[0])
        self.assertIn("kernel/rebuild.sh", found[0])

    def test_same_driver_new_release_not_flagged(self):
        self.assertEqual(self.check(["nvidia-utils 620.70.06-2 -> 620.70.06-3"]), [])

    def test_other_nvidia_packages_ignored(self):
        self.assertEqual(self.check(["nvidia-settings 620.70.06-1 -> 620.75.02-1",
                                     "lib32-nvidia-utils 620.70.06-1 -> 620.75.02-1"]), [])

    def test_no_kiln_kernel_no_warning(self):
        self.assertEqual(self.check(["nvidia-utils 620.70.06-2 -> 620.75.02-1"], STOCK), [])

    def test_no_updates(self):
        self.assertEqual(self.check([]), [])


class RescueEntrySameAsHook(unittest.TestCase):
    """kiln-watch keeps its own copy of the hook's rescue_entry; both must give the same answers."""

    def test_same_answers(self):
        import sys
        root = os.path.join(HERE, "..", "..")
        sys.path[:0] = [os.path.join(root, "guard"), os.path.join(root, "sidekick"),
                        os.path.join(root, "tests", "sidekick")]
        import kiln_rules
        import test_rules
        for name, args, _ in test_rules.RESCUE_CASES:
            with self.subTest(name):
                self.assertEqual(w.rescue_entry(*args), kiln_rules.rescue_entry(*args))


class FillingFast(unittest.TestCase):
    """A disk of 1000 GB, looked at again some hours after it had 500 GB free."""
    def check(self, free, hours, state=None):
        state = {"space": {"at": 1000.0, "free": 500e9}} if state is None else state
        r = w.Report()
        usage = mock.Mock(total=1000e9, free=free * 1e9)
        with mock.patch.object(w.shutil, "disk_usage", return_value=usage):
            w.check_space(r, state, now=1000.0 + hours * 3600)
        return r.attention, state

    def test_fast_is_flagged(self):
        found, state = self.check(350, 24)
        self.assertEqual(len(found), 1)
        self.assertIn("150 GB less free in 24 hours", found[0])
        self.assertIn("in about 24 hours", found[0])
        self.assertEqual(state["space"]["free"], 350e9)

    def test_already_under_the_line(self):
        self.assertIn("go now", self.check(190, 24)[0][0])

    def test_slow_or_far_off_is_quiet(self):
        self.assertEqual(self.check(485, 24)[0], [])
        self.assertEqual(self.check(450, 24)[0], [])

    def test_freed_space_is_quiet(self):
        self.assertEqual(self.check(600, 24)[0], [])

    def test_too_soon_keeps_the_old_reading(self):
        found, state = self.check(480, 0.5)
        self.assertEqual(found, [])
        self.assertEqual(state["space"]["free"], 500e9)

    def test_first_run(self):
        found, state = self.check(300, 0, state={})
        self.assertEqual(found, [])
        self.assertEqual(state["space"]["free"], 300e9)

    def test_nearly_full_still_flagged(self):
        self.assertIn("Only 5%", self.check(50, 0, state={})[0][0])


class EmptyCardSlots(unittest.TestCase):
    """The guard's status with made-up device names."""
    def count(self, unlocked, devices, tail="Result: NOT SAFE"):
        status = "\n".join(["DEVICE SERIAL MODEL STATE", "big ****0000 Some disk locked"]
                           + ["%s - Some slot NOT LOCKED" % name for name in unlocked] + [tail]) + "\n"
        with tempfile.TemporaryDirectory() as top:
            for name, (size, removable) in devices.items():
                os.mkdir(os.path.join(top, name))
                for what, value in (("size", size), ("removable", removable)):
                    with open(os.path.join(top, name, what), "w") as f:
                        f.write("%s\n" % value)
            return w.empty_slots(status, top)

    def test_only_empty_slots(self):
        self.assertEqual(self.count(["one", "two"], {"one": (0, 1), "two": (0, 1)}), 2)

    def test_an_unlocked_card_or_disk_is_never_hidden(self):
        self.assertEqual(self.count(["one", "two"], {"one": (0, 1), "two": (31116288, 1)}), 0)
        self.assertEqual(self.count(["one"], {"one": (0, 0)}), 0)

    def test_anything_unknown_is_never_hidden(self):
        self.assertEqual(self.count(["one"], {}), 0)
        self.assertEqual(self.count([], {}), 0)
        self.assertEqual(self.count(["one"], {"one": (0, 1)},
                                    "CRUCIAL NOT FOUND BY SERIAL.\nResult: NOT SAFE"), 0)


if __name__ == "__main__":
    unittest.main()
