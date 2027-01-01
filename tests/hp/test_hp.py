"""Tests for scripts/hp: the cable helper and its client, on a pretend cable. Run: python3 tests/hp/test_hp.py"""

import fcntl
import json
import os
import pty
import select
import socket
import subprocess
import tempfile
import termios
import threading
import time
import tty
import unittest
import zlib

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts/hp")
HELPER, CLIENT, SERVER = (os.path.join(HERE, name) for name in ("hp-lined", "hp", "hp-mcp"))


def seal(text):
    return b"%s %08x\r\n" % (text, zlib.crc32(text))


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
        return subprocess.Popen([HELPER, self.port, self.sock, self.log, self.dir.name], stderr=subprocess.PIPE)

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

    def test_count_goes_out_to_the_letter_and_the_others_ask_first(self):
        for order, first in ((b"germos count", b"germos count\n"), (b"germos molt undo", seal(b"germos facts").replace(b"\r", b"")),
                             (b"germos restart", seal(b"germos facts").replace(b"\r", b""))):
            self.tearDown()
            self.setUp()
            self.client().sendall(order + b"\n")
            self.assertEqual(self.at_hp(), first)

    def test_one_order_at_a_time_and_last(self):
        a, b = self.client(), self.client()
        a.sendall(b"germos count\n")
        self.assertEqual(self.at_hp(), b"germos count\n")
        b.sendall(b"hand look\n")
        self.assertIn(b"still running", b.recv(300))
        b.sendall(b"hand last\n")
        self.assertIn(b"germos count: still running", b.recv(300))
        a.close()                                            # whoever asked is gone; the order goes on
        os.write(self.hp, b"order: count 1 2 3\r\n")
        self.assertEqual(b.recv(300), b"order: count 1 2 3\n")
        b.sendall(b"hand last\n")
        self.assertEqual(json.loads(b.recv(300)[1:]), {"ok": True, "say": "germos count: GermOS answered: count 1 2 3"})

    def test_the_hps_bytes_stay_spelled_out_in_an_answer(self):
        self.answer(b"order: count \x1b[2J\xff\r\n")
        self.assertEqual(self.run_client("count").stdout, "GermOS answered: count \\x1b[2J\\xff\n")
        self.assertNotIn("\x1b", read(self.log))

    def test_the_log_says_who_said_it(self):
        os.write(self.hp, b"! the owner said: yes\r\n")
        time.sleep(0.3)
        self.assertIn(" < ! the owner said: yes\n", read(self.log))

    def test_the_owners_stop_outlives_the_helper(self):
        os.write(self.hp, seal(b"hand: keys 02 01 owner"))
        time.sleep(0.3)
        self.helper.kill()
        self.helper.wait()
        self.helper.stderr.close()
        os.unlink(self.sock)
        fcntl.ioctl(self.port_fd, termios.TIOCNXCL)     # the test holds the port open, so its mark would stay
        self.helper = self.start()
        end = time.monotonic() + 5
        while not os.path.exists(self.sock) and time.monotonic() < end:
            time.sleep(0.01)
        time.sleep(0.1)
        self.assertIn("Ask the owner", self.tool("type", text="a")[1])
        self.assertEqual(self.at_hp(0.1), b"")
        done = self.run_client("resume", "go", "on")
        self.assertEqual(done.returncode, 0, done)
        self.answer(self.FACTS, seal(b"hand: keys 00 01 all"))
        self.assertTrue(self.tool("type", text="a")[0])

    def test_install_knows_its_words(self):
        text = read(os.path.join(HERE, "install.sh"))
        self.assertLess(text.index("Not a word I know"), text.index('echo "1. Tests"'))

    def test_resume_is_logged(self):
        c = self.client()
        c.sendall(b"hand resume Yes, go on\n")
        self.assertTrue(json.loads(c.recv(300)[1:])["ok"])
        self.assertIn("! the owner said: Yes, go on", read(self.log))

    def test_everything_else_is_refused_and_nothing_goes_out(self):
        for line in (b"", b"reboot", b"germos molt", b"germos molt take disk", b"germos molt disk", b"germos tco hold", b"Germos count",
                     b"germos count ", b" germos count", b"germos count\r", b"germos count;reboot", b"germos restart\x00",
                     b"germos\tcount", b"germos look", seal(b"germos look")[:-2], seal(b"germos keys 01 41")[:-2], b"hand resume ", b"\x03", b"a" * 5000):
            c = self.client()
            c.sendall(line + b"\n")
            self.assertIn("refused", json.loads(c.recv(300)[1:])["say"], line)
            self.assertEqual(self.at_hp(0.1), b"", line)
            c.close()

    def test_two_lines_at_once_send_nothing(self):
        for lines in (b"germos count\nreboot\n", b"germos count\ngermos count\n", b"germos count\nr"):
            c = self.client()
            c.sendall(lines)
            self.assertIn("refused", json.loads(c.recv(300)[1:])["say"])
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
        """A pretend GermOS: answers each line that arrives with the next reply."""
        def run():
            for reply in replies:
                if not select.select([self.hp], [], [], 5)[0]:
                    return
                os.read(self.hp, 2000)
                os.write(self.hp, reply)
        t = threading.Thread(target=run)
        t.start()
        self.addCleanup(t.join)

    OLD = (b"order: ?\r\n",) * 3           # how seed 4 answers a line of the hands
    FACTS = seal(b"facts: seed 5 place none try no sha - seq - good - state - screen 078 043 focus prompt app - hands on line none"
                 b" human no health yes last --")
    LOOK = (seal(b"look: screen 004 002 cursor 002 001 pointer - focus prompt app -") + seal(b"look: row 000 prompt")
            + seal(b"look: row 001 > \\5c") + seal(b"look: end 002"))

    def test_client_count(self):
        self.answer(b"threeorder: count 0 4 0\r\n")
        done = self.run_client("count")
        self.assertEqual((done.returncode, done.stdout), (0, "GermOS answered: count 0 4 0\n"))

    def test_client_says_so_when_germos_is_busy(self):
        self.answer(*self.OLD, b"order: busy\r\n")
        self.assertEqual(self.run_client("restart").returncode, 1)

    def test_client_undo_wants_the_proof_and_is_not_fooled_by_the_echo(self):
        self.answer(self.FACTS, b"! molt undo\r\nmolt: disk undo shadow\r\norder: done\r\n")
        self.assertEqual(self.run_client("undo").returncode, 0)
        self.answer(self.FACTS, b"! molt undo\r\norder: done\r\n")
        done = self.run_client("undo")
        self.assertEqual(done.returncode, 1)
        self.assertIn("reported no undo", done.stdout)

    def test_client_restart_waits_for_the_keyboard(self):
        self.answer(*self.OLD, b"order: restart\r\nS7: alive\r\nS7: keyboard ready\r\n")
        done = self.run_client("restart")
        self.assertEqual(done.returncode, 0)
        self.assertTrue(done.stdout.endswith("S7: keyboard ready\nGermOS is ready.\n"))

    def test_client_look_and_facts(self):
        self.answer(self.LOOK, self.FACTS)
        self.assertEqual(self.run_client("look").stdout, "prompt\n> \\\n")
        self.assertIn("health  yes\n", self.run_client("facts").stdout)

    def test_client_without_the_helper_or_with_a_wrong_word(self):
        self.helper.kill()
        self.helper.wait()
        self.assertIn("hp up", self.run_client("count").stderr)
        for words in ((), ("take",), ("count", "5"), ("log", "x")):
            self.assertEqual(self.run_client(*words).returncode, 2, words)

    def serve(self, *messages):
        """What the server answers to these messages."""
        text = "".join(m if isinstance(m, str) else json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)
        done = subprocess.run([SERVER], input=text, env=dict(os.environ, KILN_HP_SOCKET=self.sock), capture_output=True, text=True,
                              timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return [json.loads(line) for line in done.stdout.splitlines()]

    def tool(self, name, /, **fields):
        result = self.serve({"id": 1, "method": "tools/call", "params": {"name": name, "arguments": fields}})[0]["result"]
        return not result["isError"], result["content"][0]["text"]

    def test_server_says_what_it_is(self):
        said = self.serve({"id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                          {"method": "notifications/initialized"}, "not json\n", {"id": "a", "method": "ping"},
                          {"id": 2, "method": "tools/list"}, {"id": 3, "method": "resources/list"},
                          {"id": 4, "method": "tools/call", "params": {"name": "reboot"}},
                          {"id": 5, "method": "tools/call", "params": {"name": "look", "arguments": [1]}},
                          {"id": 6, "method": "tools/call", "params": [1]})
        self.assertEqual([m["id"] for m in said], [0, "a", 2, 3, 4, 5, 6])
        self.assertEqual(said[0]["result"]["protocolVersion"], "2025-06-18")
        names = [t["name"] for t in said[2]["result"]["tools"]]
        self.assertEqual(names, ["look", "facts", "type", "press", "open_app", "close_app", "click", "restart", "give_seed", "last",
                                 "hands_resume"])
        self.assertIn("error", said[3])
        self.assertEqual([m["error"]["code"] for m in said[3:]], [-32601, -32602, -32602, -32602])

    def test_server_looks_and_types(self):
        self.answer(self.LOOK, self.FACTS, seal(b"hand: keys 00 02 all"))
        ok, text = self.tool("look")
        self.assertTrue(ok)
        self.assertIn("4 columns, 2 rows; cursor column 2 row 1 pointer - focus prompt", text)
        self.assertIn(" 1|> \\", text)
        self.assertEqual(self.tool("type", text="hi"), (True, "All 2 keys went in."))

    def test_server_passes_the_owners_stop_on(self):
        self.answer(self.FACTS, seal(b"hand: keys 00 01 owner"))
        ok, text = self.tool("press", keys=["tab", "enter"])
        self.assertFalse(ok)
        self.assertIn("Ask the owner", text)
        self.assertFalse(self.tool("press", keys=["enter"])[0])
        self.assertEqual(self.at_hp(0.1), b"")
        self.assertTrue(self.tool("hands_resume", owner_words="yes,\n  go on")[0])
        self.assertIn("the owner said: yes, go on", read(self.log))

    def test_server_refuses_wrong_fields_before_the_cable(self):
        for name, fields in (("type", {}), ("type", {"text": "a\n"}), ("type", {"text": 5}), ("type", {"text": "a", "b": "c"}),
                             ("type", {"text": "x" * 513}), ("press", {"keys": []}), ("press", {"keys": ["f1"]}), ("press", {"keys": [["tab"]]}),
                             ("open_app", {"name": " a"}), ("click", {"column": -1, "row": 0}), ("click", {"column": True, "row": 0}),
                             ("give_seed", {"sha256": "../x"}), ("hands_resume", {"owner_words": " "}), ("look", {"x": 1})):
            self.assertFalse(self.tool(name, **fields)[0], (name, fields))
        self.assertEqual(self.at_hp(0.1), b"")
        self.assertNotIn("the owner said", read(self.log))

    def test_server_without_the_helper(self):
        self.helper.kill()
        self.helper.wait()
        self.assertEqual(self.tool("look"), (False, "The cable helper is not running. Start it with: hp up"))


if __name__ == "__main__":
    unittest.main()
