"""Tests for scripts/hp: the cable helper and its client, on a pretend cable. Run: python3 tests/hp/test_hp.py"""

import os
import pty
import re
import select
import socket
import subprocess
import tempfile
import threading
import time
import tty
import unittest

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts/hp")
HELPER, CLIENT = os.path.join(HERE, "hp-lined"), os.path.join(HERE, "hp")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Cable(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.hp, self.port_fd = pty.openpty()     # self.hp is the HP's end
        tty.setraw(self.port_fd)
        self.port = os.ttyname(self.port_fd)
        self.sock = os.path.join(self.dir.name, "s")
        self.log = os.path.join(self.dir.name, "log")
        self.helper = self.start()
        end = time.monotonic() + 5
        while not os.path.exists(self.log) and time.monotonic() < end:
            time.sleep(0.01)

    def start(self):
        return subprocess.Popen([HELPER, self.port, self.sock, self.log], stderr=subprocess.PIPE)

    def tearDown(self):
        self.helper.kill()
        self.helper.wait()
        self.helper.stderr.close()
        for fd in (self.hp, self.port_fd):
            try:
                os.close(fd)
            except OSError:
                pass
        self.dir.cleanup()

    def client(self):
        c = socket.socket(socket.AF_UNIX)
        c.connect(self.sock)
        c.settimeout(3)
        self.addCleanup(c.close)
        return c

    def at_hp(self, seconds=0.3):
        """What reaches the HP within the time."""
        got = b""
        while select.select([self.hp], [], [], seconds)[0]:
            got += os.read(self.hp, 4096)
        return got

    def run_client(self, *words):
        env = dict(os.environ, KILN_HP_SOCKET=self.sock)
        return subprocess.run([CLIENT, *words], env=env, capture_output=True, text=True, timeout=30)

    def test_each_order_goes_out_to_the_letter(self):
        for order in (b"germos count", b"germos molt undo", b"germos restart"):
            self.client().sendall(order + b"\n")
            self.assertEqual(self.at_hp(), order + b"\n")

    def test_everything_else_is_refused_and_nothing_goes_out(self):
        for line in (b"", b"reboot", b"germos molt", b"germos molt take disk", b"germos molt disk", b"germos tco hold", b"Germos count",
                     b"germos count ", b" germos count", b"germos count\r", b"germos count;reboot", b"germos restart\x00",
                     b"germos\tcount", b"\x03", b"a" * 5000):
            c = self.client()
            c.sendall(line + b"\n")
            self.assertTrue(c.recv(200).startswith(b"\x01refused"), line)
            self.assertEqual(self.at_hp(0.1), b"", line)
            c.close()

    def test_two_lines_at_once_send_nothing(self):
        for lines in (b"germos count\nreboot\n", b"germos count\ngermos count\n", b"germos count\nr"):
            c = self.client()
            c.sendall(lines)
            self.assertTrue(c.recv(200).startswith(b"\x01refused"))
            self.assertEqual(self.at_hp(0.1), b"")

    def test_a_line_that_comes_in_pieces(self):
        c = self.client()
        c.sendall(b"germos ")
        self.assertEqual(self.at_hp(0.2), b"")
        c.sendall(b"count\n")
        self.assertEqual(self.at_hp(), b"germos count\n")

    def test_a_ninth_client_is_turned_away_and_the_others_go_on(self):
        eight = [self.client() for _ in range(8)]
        time.sleep(0.2)
        self.assertEqual(self.client().recv(10), b"")
        eight[7].sendall(b"germos count\n")
        self.assertEqual(self.at_hp(), b"germos count\n")

    def test_the_hp_is_heard_by_all_and_logged_without_escape_codes(self):
        a, b = self.client(), self.client()
        time.sleep(0.2)
        os.write(self.hp, b"\x1b[2JS7: alive\xff\r\n")
        for c in (a, b):
            self.assertEqual(c.recv(200), b"\\x1b[2JS7: alive\\xff\n")
        text = read(self.log)
        self.assertIn("\\x1b[2JS7: alive\\xff\n", text)
        self.assertNotIn("\x1b", text)

    def test_a_prompt_without_a_line_end_is_shown(self):
        c = self.client()
        time.sleep(0.2)
        os.write(self.hp, b"login: ")
        self.assertEqual(c.recv(200), b"login: \n")

    def test_a_client_that_never_reads_does_not_stop_the_line(self):
        self.client()
        reader = self.client()
        got = []

        def take():
            try:
                while b"the end" not in b"".join(got[-2:]):
                    got.append(reader.recv(65536))
            except OSError:
                pass
        t = threading.Thread(target=take)
        t.start()
        for _ in range(600):
            os.write(self.hp, b"x" * 1000 + b"\n")
        os.write(self.hp, b"the end\n")
        t.join(10)
        self.assertIn(b"the end", b"".join(got[-2:]))

    def test_the_cable_is_held_by_one(self):
        second = self.start()
        self.assertEqual(second.wait(5), 1)
        self.assertIn(b"cannot be opened", second.stderr.read())
        second.stderr.close()
        self.client().sendall(b"germos count\n")
        self.assertEqual(self.at_hp(), b"germos count\n")

    def test_it_ends_with_an_error_when_the_cable_goes(self):
        os.close(self.hp)
        self.assertEqual(self.helper.wait(5), 1)
        self.assertIn("the cable has gone", read(self.log))

    def answer(self, *replies):
        """A pretend GermOS: answers each order that arrives with the next reply."""
        def run():
            for reply in replies:
                if not select.select([self.hp], [], [], 5)[0]:
                    return
                os.read(self.hp, 100)
                os.write(self.hp, reply)
        t = threading.Thread(target=run)
        t.start()
        self.addCleanup(t.join)

    def test_client_count(self):
        self.answer(b"threeorder: count 0 4 0\r\n")
        done = self.run_client("count")
        self.assertEqual((done.returncode, done.stdout), (0, "threeorder: count 0 4 0\n"))

    def test_client_says_so_when_germos_is_busy(self):
        self.answer(b"order: busy\r\n")
        self.assertEqual(self.run_client("restart").returncode, 1)

    def test_client_undo_wants_the_proof_and_is_not_fooled_by_the_echo(self):
        self.answer(b"! molt undo\r\nmolt: disk undo shadow\r\norder: done\r\n")
        self.assertEqual(self.run_client("undo").returncode, 0)
        self.answer(b"! molt undo\r\norder: done\r\n")
        done = self.run_client("undo")
        self.assertEqual(done.returncode, 1)
        self.assertIn("reported no undo", done.stdout)

    def test_client_restart_waits_for_the_keyboard(self):
        self.answer(b"order: restart\r\nS7: alive\r\nS7: keyboard ready\r\n")
        done = self.run_client("restart")
        self.assertEqual(done.returncode, 0)
        self.assertTrue(done.stdout.endswith("S7: keyboard ready\n"))

    def test_client_without_the_helper_or_with_a_wrong_word(self):
        self.helper.kill()
        self.helper.wait()
        self.assertIn("hp up", self.run_client("count").stderr)
        for words in ((), ("take",), ("count", "5"), ("log", "x")):
            self.assertEqual(self.run_client(*words).returncode, 2, words)

    def test_both_programs_name_the_same_orders(self):
        helper, client = read(HELPER), read(CLIENT)
        mine = re.findall(r'b"(germos [a-z ]+)"', helper.split("ORDERS = ")[1].split(")")[0])
        theirs = re.findall(r'"(germos [a-z ]+)"', client.split("ORDERS = ")[1].split("}")[0])
        self.assertEqual(sorted(mine), sorted(theirs))
        self.assertEqual(len(mine), 3)


if __name__ == "__main__":
    unittest.main()
