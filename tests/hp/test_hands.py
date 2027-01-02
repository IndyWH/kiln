"""Tests for the hands and eyes in scripts/hp/hp-lined, with a pretend GermOS and a pretend clock. Run: python3 tests/hp/test_hands.py

The pretend GermOS follows stage9/HANDS.md of the GermOS repository; WORKED are examples from its section 10.
"""

import hashlib
import importlib.machinery
import importlib.util
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
LOADER = importlib.machinery.SourceFileLoader("hp_lined", os.path.join(HERE, "../../scripts/hp/hp-lined"))
SPEC = importlib.util.spec_from_loader("hp_lined", LOADER)
lined = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(lined)

WORKED = ("germos keys 01 322b333d fa2a4169", "germos keys 2a 212063616c63756c61746f720d b5dbbb06", "germos look 8beac423",
          "germos facts d7cdccd5", "germos seed end a6312d7d", "germos seed try 3ea4d5be", "germos seed keep 00000003 fcfec588",
          "germos point 07 04b 028 8a769ce0", "germos click 08 f651b8fc", "hand: keys 2a 09 owner 678c90d4", "hand: busy 5ac41e3b",
          "seed: begin a 0090 50c2a0fc", "seed: not kept ca34b3a8", "look: row 007  b1473fae", r"look: row 006 a\5cb\01\b0 be9ac9c1")
CRC = " [0-9a-f]{8}"
FORMS = [re.compile(form) for form in (
    "germos keys [0-9a-f]{2} (?:0d|08|09|1b|[2-6][0-9a-f]|7[0-9a-e]){1,24}" + CRC, "germos (?:look|facts)" + CRC,
    "germos seed begin [0-9a-f]{8} [0-9a-f]{64}" + CRC, "germos seed put [0-9a-f]{4} [0-9a-f]{1024}" + CRC,
    "germos seed (?:end|try)" + CRC, "germos seed keep [0-9a-f]{8}" + CRC, "germos point [0-9a-f]{2} [0-9a-f]{3} [0-9a-f]{3}" + CRC,
    "germos click [0-9a-f]{2}" + CRC, "germos count", "germos molt undo", "germos restart")]
ROWS = ["prompt             q", "", r"a\5cb", r"> 2+3=5 \a0\e7\01\02"]
SCREEN = ["prompt             q", "", "a\\b", "> 2+3=5  g\u2588?"]


NAMED = b"facts: seed %s\0"      # how a seed's file carries its name


class GermOS:
    """Answers each line with a list of (seconds later, line)."""

    def __init__(self):
        self.facts = dict(seed="5", place="file", sha="-", seq="00000001", good="file", state="settled", screen="078 043",
                          focus="prompt", app="-", hands="on", line="none", human="no", health="yes", last="--")
        self.facts["try"] = "no"
        self.typed, self.seen, self.instead, self.sectors = b"", [], {}, {}
        self.keeps = True       # a tried seed starts
        self.new = "6"          # the name it gives itself

    def hear(self, line):
        """instead[word]: answers to give in place of its own, one for each time the word comes; None for its own."""
        text = line[:-9] if re.search(CRC + "$", line) else line
        word = " ".join(w for w in text.split()[1:3] if not re.search("[0-9]", w)) if "seed" in text else text.split()[1]
        self.seen.append(word)
        queue = self.instead.get(word)
        if queue:
            other = queue.pop(0)
            if other is not None:
                return other
        return getattr(self, word.replace(" ", "_"))(text.split()[2:])

    def facts_text(self):
        order = "seed place try sha seq good state screen focus app hands line human health last".split()
        return "facts: " + " ".join("%s %s" % (name, self.facts[name]) for name in order)

    def say(self, *texts):
        return [(0.01 * (i + 1), lined.seal(text)) for i, text in enumerate(texts)]

    def look(self, _):
        return self.say("look: screen 004 004 cursor 002 001 pointer - focus prompt app -",
                        *("look: row %03x %s" % item for item in enumerate(ROWS)), "look: end 004")

    def keys(self, fields):
        number, keys = fields[0], bytes.fromhex(fields[1])
        self.typed += keys
        self.facts["last"] = number
        return self.say("hand: keys %s %02x all" % (number, len(keys)))

    def point(self, fields):
        return self.say("hand: point " + " ".join(fields))

    def click(self, fields):
        return self.say("hand: click " + fields[0])

    def count(self, _):
        return [(0.01, "abcorder: count 0 0 0")]

    def molt(self, _):
        return [(0.01, "molt: disk undo shadow"), (0.02, "order: done")]

    def restart(self, _):
        return [(0.01, "order: restart"), (15, lined.READY)]

    def seed_begin(self, fields):
        self.length, self.sha = int(fields[1], 16), fields[2]
        return self.say("seed: begin a %04x" % ((self.length + 511) // 512))

    def seed_put(self, fields):
        self.sectors[int(fields[1], 16)] = bytes.fromhex(fields[2])
        return self.say("seed: put " + fields[1])

    def seed_end(self, _):
        whole = b"".join(self.sectors[i] for i in sorted(self.sectors))[:self.length]
        found = hashlib.sha256(whole).hexdigest()
        return self.say("seed: end a " + found[:16] if found == self.sha else "seed: wrong " + found[:16])

    def start_try(self):
        if self.keeps:
            self.facts.update(seed=self.new, place="a", sha=self.sha[:16], seq="00000003", state="trying", last="--")
            self.facts["try"] = "yes"
        else:
            self.facts.update(seq="00000003", state="failed", last="--")

    def seed_try(self, _):
        self.start_try()
        return self.say("seed: try a 00000002", "order: restart") + [
            (12, "chooser: start a try yes seq 00000003 why try"), (15, lined.READY)]

    def seed_keep(self, fields):
        self.facts.update(state="settled", good="a", seq="00000004")
        return self.say("seed: kept a 00000004")


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.now, self.events, self.sent, self.notes, self.pokes = 1000.0, [], [], [], 0
        self.germos = GermOS()
        self.stop_path = os.path.join(self.dir.name, "stop")
        self.start_helper()

    def start_helper(self):
        self.hands = lined.Hands(self.write, self.notes.append, self.dir.name, self.stop_path)
        self.hands.clock = lambda: self.now

    def write(self, data):
        text = data.decode("latin-1")
        self.assertTrue(text.endswith("\n"))
        if text == "\n":
            self.pokes += 1
            return True
        line = text[:-1]
        self.assertTrue(any(form.fullmatch(line) for form in FORMS), line)
        if re.search(CRC + "$", line) and line.split()[1] not in ("count", "molt", "restart"):
            self.assertEqual(lined.seal(line[:-9]), line)
        self.assertEqual(self.events, [], "a line went out while an answer was still coming: " + line)
        self.sent.append(line)
        if line.startswith("germos facts"):
            self.germos.seen.append("facts")
            queue = self.germos.instead.get("facts")
            answers = (queue.pop(0) if queue else None)
            answers = self.germos.say(self.germos.facts_text()) if answers is None else answers
        else:
            answers = self.germos.hear(line)
        self.events = [(self.now + later, said) for later, said in answers]
        return True

    def order(self, line):
        """Runs a client's order to its end. Returns its answer, a Failed as {"ok": False}."""
        run = self.hands.parse(line)
        self.assertIsNotNone(run, line)
        said = None
        try:
            while True:
                wake = run.send(said)
                self.assertLess(self.now, 1000 + 4000, "the order never ends")
                if self.events and self.events[0][0] <= wake:
                    self.now, said = self.events.pop(0)
                    self.hands.heard(said, True)
                else:
                    self.now, said = max(self.now, wake), None
        except StopIteration as end:
            return end.value
        except lined.Failed as why:
            return {"ok": False, "say": str(why)}

    def fails(self, line, words):
        answer = self.order(line)
        self.assertFalse(answer["ok"], answer)
        self.assertIn(words, answer["say"])
        return answer

    def works(self, line):
        answer = self.order(line)
        self.assertTrue(answer["ok"], answer)
        return answer


class Words(Case):
    def test_worked_examples(self):
        for line in WORKED:
            self.assertEqual(lined.seal(line[:-9]), line)

    def test_an_answer_after_an_echo_and_a_broken_one(self):
        self.assertEqual(lined.sealed("! calc" + lined.seal("hand: ?")), "hand: ?")
        self.assertEqual(lined.sealed("hand: look: " + lined.seal("look: end 004")), "look: end 004")
        self.assertIsNone(lined.sealed("hand: busy 5ac41e3c"))
        self.assertIsNone(lined.sealed("hand: "))

    def test_what_is_not_an_order(self):
        for line in ("hand", "hand keys", "hand keys 0", "hand keys 00", "hand keys 7f", "hand keys 0a", "hand keys 2A", "hand keys " + "41" * 513,
                     "hand open", "hand open  a", "hand open a ", "hand open a\x01", "hand open " + "a" * 41, "hand click 1 2", "hand click 001 002 ",
                     "hand seed abc", "hand seed " + "A" * 64, "hand seed ../../etc/passwd", "hand look ", "germos look", "germos facts",
                     "germos keys 01 41 00000000", "germos seed try", "germos molt take disk", "germos molt"):
            self.assertIsNone(self.hands.parse(line), line)


class Eyes(Case):
    def test_look(self):
        self.assertEqual(self.works("hand look")["rows"], SCREEN)

    def test_a_damaged_row_is_asked_again(self):
        bad = self.germos.look(None)
        bad[2] = (bad[2][0], bad[2][1].replace("row", "rpw"))
        self.germos.instead["look"] = [bad]
        self.assertEqual(self.works("hand look")["rows"], SCREEN)
        self.assertEqual(len(self.sent), 2)

    def test_a_row_lost_whole_is_asked_again(self):
        bad = self.germos.look(None)
        del bad[3]
        self.germos.instead["look"] = [bad]
        self.assertEqual(self.works("hand look")["rows"], SCREEN)

    def test_a_damaged_first_line_waits_for_the_rest(self):
        bad = self.germos.look(None)
        bad[0] = (bad[0][0], "look: screen 004 004 cur")
        self.germos.instead["look"] = [bad]
        self.assertEqual(self.works("hand look")["rows"], SCREEN)      # write() fails the test if it did not wait

    def test_a_machine_line_between_rows_is_no_damage(self):
        rows = self.germos.look(None)
        rows.insert(2, (rows[1][0], "S7: mouse"))
        self.germos.instead["look"] = [rows]
        self.assertEqual(self.works("hand look")["rows"], SCREEN)
        self.assertEqual(len(self.sent), 1)

    def test_always_damaged_ends(self):
        self.germos.instead["look"] = [[(0.01, "look: screen 004")]] * 3
        self.fails("hand look", "damaged")

    def test_one_question_mark_is_not_the_end(self):
        self.germos.instead["look"] = [[(0.01, "order: ?")]]
        self.assertEqual(self.works("hand look")["rows"], SCREEN)

    def test_a_malformed_row_with_a_right_check_sum(self):
        for text in ("look: row xyz abc", "look: row 01", "look: end 0g0", "look: row 001 a\xe9", "look: row 001 \x1b[2J"):
            self.setUp()
            bad = self.germos.look(None)
            bad[2] = (bad[2][0], lined.plain(lined.seal(text).encode()))
            self.germos.instead["look"] = [bad]
            self.assertEqual(self.works("hand look")["rows"], SCREEN)
            self.assertEqual(len(self.sent), 2)

    def test_other_lines_give_a_lost_look_no_more_time(self):
        self.germos.instead["look"] = [self.germos.look(None)[:3] + [(60 * i, "> a note") for i in range(1, 30)]]
        start = self.now
        self.order("hand look")
        self.assertLess(self.now - start, 100)

    def test_a_restart_during_a_look_ends_it(self):
        self.germos.instead["look"] = [self.germos.look(None)[:3] + [(20, lined.READY)]]
        self.fails("hand look", "did not answer")

    def test_a_look_lost_half_way(self):
        self.germos.instead["look"] = [self.germos.look(None)[:3]]
        self.fails("hand look", "half-way")

    def test_the_ready_line_shown_on_the_screen_is_no_restart(self):
        for shown in ("look: row 010 S7: keyboard ready f82dcae5", "> S7: keyboard ready"):
            self.hands.heard(shown, True)
            self.assertIsNone(self.hands.ready_at, shown)
        for real in ("S7: keyboard ready", "S7: keyboard ready "):
            self.hands.ready_at = None
            self.hands.heard(real, False)
            self.assertEqual(self.hands.ready_at, self.now, real)

    def test_look_and_facts_go_on_after_the_owners_stop(self):
        self.hands.stopped = "someone is using the HP"
        self.works("hand look")
        self.assertEqual(self.works("hand facts")["stopped"], "someone is using the HP")

    def test_a_sitting_stops_the_look_and_the_hands(self):
        self.germos.instead["look"] = [self.germos.say("hand: busy")]
        self.fails("hand look", "Ask the owner")
        self.fails("hand keys 41", "Ask the owner")

    def test_a_germos_without_hands(self):
        self.germos.instead["look"] = [[(0.01, "order: ?")]] * 3
        self.germos.instead["facts"] = [[(0.01, "order: ?")]] * 3
        self.fails("hand look", "no hands and eyes yet")
        self.fails("hand keys 41", "no hands and eyes yet")


class Typing(Case):
    def test_long_text_goes_in_pieces_with_numbers_that_follow(self):
        self.germos.facts["last"] = "fe"
        self.works("hand keys " + (b"x" * 60).hex())
        self.assertEqual(self.germos.typed, b"x" * 60)
        self.assertEqual([line.split()[2] for line in self.sent if " keys " in line], ["ff", "00", "01"])

    def test_the_first_number_is_00(self):
        self.works("hand keys 41")
        self.assertIn(" keys 00 41 ", self.sent[1])

    def test_a_damaged_answer_is_asked_again_with_the_same_number(self):
        for bad in ("hand: keys 00 01 al", "hand: ?", lined.seal("hand: keys 05 01 all")):
            self.setUp()
            self.germos.instead["keys"] = [[(0.01, lined.seal(bad) if bad == "hand: ?" else bad)]]
            self.works("hand keys 41")
            sent = [line for line in self.sent if " keys " in line]
            self.assertEqual((len(sent), sent[0]), (2, sent[1]), bad)

    def test_three_in_a_row_is_a_damaged_line(self):
        self.germos.instead["keys"] = [self.germos.say("hand: ?")] * 3
        self.fails("hand keys 41", "damaged")

    def test_the_owners_hand_stops_it_until_the_owners_word(self):
        for answer in ("hand: keys 00 01 owner", "hand: busy", "hand: off"):
            self.setUp()
            self.germos.instead["keys"] = [self.germos.say(answer)]
            self.fails("hand keys " + "41" * 30, "Ask the owner")
            self.assertEqual(self.germos.seen.count("keys"), 1)
            before = len(self.sent)
            self.now += 600
            for again in (False, True):
                if again:
                    self.start_helper()                 # the helper is started again: the stop is still there
                for line in ("hand keys 41", "hand open calc", "hand close", "hand click 001 001", "germos restart", "germos molt undo"):
                    self.fails(line, "Ask the owner")
            self.assertEqual(len(self.sent), before, "something went out after the stop")
            self.assertTrue(self.hands.resume("go on"))
            self.assertIn("! the owner said: go on", self.notes)
            self.works("hand keys 41")
            self.start_helper()
            self.works("hand keys 41")

    def test_a_stop_that_comes_too_late_for_its_order(self):
        for answer in ("hand: keys 02 01 owner", "hand: busy", "hand: off"):
            self.setUp()
            self.hands.heard(lined.seal(answer), False)
            self.fails("hand keys 41", "Ask the owner")
        self.setUp()
        self.hands.heard(lined.seal("look: row 001 hand: busy"), False)     # text on the screen is no answer
        self.works("hand keys 41")

    def test_a_stop_file_that_cannot_be_read_is_a_stop(self):
        os.mkdir(self.stop_path)
        self.start_helper()
        self.fails("hand keys 41", "Ask the owner")
        self.assertFalse(self.hands.resume("go on"))
        self.fails("hand keys 41", "Ask the owner")

    def test_facts_that_say_the_owner_is_there_stop_it_before_a_key(self):
        for name, value in (("human", "yes"), ("hands", "off")):
            self.setUp()
            self.germos.facts[name] = value
            self.fails("hand keys 41", "Ask the owner")
            self.assertEqual(self.germos.seen, ["facts"])
            self.assertIsNotNone(self.hands.stopped)

    def test_the_owners_line_is_left_alone(self):
        self.germos.facts["line"] = "owner"
        for line in ("hand keys 41", "hand open calc", "germos restart", "germos molt undo"):
            self.fails(line, "line")
        self.assertEqual(set(self.germos.seen), {"facts"})
        self.assertIsNone(self.hands.stopped)

    def test_full_and_refused(self):
        self.germos.instead["keys"] = [self.germos.say("hand: keys 00 03 full"), self.germos.say("hand: keys 00 18 refused")]
        self.fails("hand keys " + "41" * 30, "3 of 30")
        self.fails("hand keys " + "41" * 30, "does not take that word")

    def test_open_and_close(self):
        self.works("hand open calc")
        self.assertEqual(self.germos.typed, b"! calc\r")
        self.fails("hand close", "No app")
        self.germos.facts.update(focus="app", app="calc")
        self.fails("hand open calc", "Not opened")
        self.works("hand close")
        self.assertEqual(self.germos.typed, b"! calc\r\x1b")
        self.germos.facts.update(focus="prompt", app="-", line="hands")
        self.fails("hand open calc", "Not opened")

    def test_click(self):
        self.works("hand click 04b 028")
        self.assertEqual([line[:-9] for line in self.sent[1:]], ["germos point 00 04b 028", "germos click 01"])
        for cell in ("078 000", "000 043"):
            self.fails("hand click " + cell, "120 columns and 67 rows")

    def test_no_answer(self):
        self.germos.instead["keys"] = [[]]
        start = self.now
        self.fails("hand keys 41", "did not answer")
        self.assertEqual((round(self.now - start), self.pokes), (90, 29))

    def test_a_grow_gets_ten_minutes(self):
        self.germos.instead["keys"] = [[(1, "> ! clock")] + [(500, lined.seal("hand: keys 00 01 all"))]]
        self.works("hand keys 41")

    def test_an_enter_after_the_text_gets_ten_minutes(self):
        self.works("hand keys " + b"? why".hex())
        self.germos.instead["keys"] = [[(500, lined.seal("hand: keys 01 01 all"))]]
        self.works("hand keys 0d")

    def test_a_question_seen_before_gives_150_seconds(self):
        self.hands.heard("> ? why", False)
        self.germos.instead["facts"] = [[]]
        start = self.now
        self.fails("hand facts", "did not answer")
        self.assertEqual(round(self.now - start), 150)

    def test_a_restart_in_the_middle_ends_it_at_once(self):
        self.germos.instead["keys"] = [[(20, lined.READY)]]
        start = self.now
        self.fails("hand keys 41", "did not answer")
        self.assertLess(self.now - start, 21)


class OldOrders(Case):
    def test_count_restart_undo(self):
        self.assertEqual(self.works("germos count")["say"], "GermOS answered: count 0 0 0")
        self.assertEqual(self.works("germos restart")["say"], "GermOS is ready.")
        self.assertEqual(self.works("germos molt undo")["say"], "GermOS answered: done")

    def test_busy_is_the_owners_stop_too(self):
        for line, word in (("germos restart", "restart"), ("germos molt undo", "molt")):
            self.setUp()
            self.germos.instead[word] = [[(0.01, "order: busy")]]
            self.fails(line, "Ask the owner")
            self.now += 60
            self.fails(line, "Ask the owner")
            self.assertEqual(self.germos.seen.count(word), 1)

    def test_seed_4_may_restart_but_never_undo(self):
        self.germos.instead["facts"] = [[(0.01, "order: ?")]] * 6
        self.works("germos restart")
        self.fails("germos molt undo", "Not sent")
        self.assertNotIn("molt", self.germos.seen)

    def test_refused_by_germos(self):
        self.germos.instead["restart"] = [[(0.01, "order: not healthy yet")]]
        self.fails("germos restart", "not healthy yet")
        self.germos.instead["molt"] = [[(0.01, "order: done")]]
        self.fails("germos molt undo", "reported no undo")

    def test_it_does_not_come_back(self):
        self.germos.instead["restart"] = [[(0.01, "order: restart")]]
        self.fails("germos restart", "did not come back")


class Seeds(Case):
    def setUp(self):
        super().setUp()
        self.seed = bytes(range(256)) * 4 + NAMED % b"6" + b"the end"
        self.sha = hashlib.sha256(self.seed).hexdigest()
        self.put(self.sha, self.seed)
        self.order_line = "hand seed " + self.sha

    def put(self, name, data):
        with open(os.path.join(self.dir.name, name + ".efi"), "wb") as f:
            f.write(data)

    def test_given_tried_and_kept(self):
        self.works(self.order_line)
        self.assertEqual(self.germos.seen, ["facts", "seed begin"] + ["seed put"] * 3 + ["seed end", "seed try", "facts", "look",
                                                                                        "seed begin", "seed keep"])
        self.assertIn("germos seed keep 00000003", self.sent[-1])

    def test_only_from_the_list_and_only_whole(self):
        self.fails("hand seed " + "0" * 64, "list")
        self.put("1" * 64, self.seed)
        self.fails("hand seed " + "1" * 64, "not what its name says")
        self.assertEqual(self.sent, [])

    def test_a_refusal_ends_it(self):
        for word, answer in (("seed begin", "seed: not now"), ("seed put", "seed: disk"), ("seed end", "seed: wrong " + "0" * 16),
                             ("seed end", "seed: end a " + "0" * 16), ("seed try", "seed: not healthy yet"), ("seed begin", "seed: none")):
            self.setUp()
            self.germos.instead[word] = [self.germos.say(answer)]
            self.fails(self.order_line, answer)
            self.assertEqual(self.germos.seen[-1], word)

    def test_the_owner_stops_it_between_sectors(self):
        self.germos.instead["seed put"] = [None, self.germos.say("hand: busy")]
        self.fails(self.order_line, "Ask the owner")
        self.assertNotIn("seed try", self.germos.seen)

    def test_the_try_is_not_sent_twice_when_its_answer_is_lost(self):
        self.germos.instead["seed try"] = [[(0.01, "seed: try a 000"), (15, lined.READY)]]
        original = self.germos.hear

        def hear(line):
            if "seed try" in line:
                self.germos.start_try()
            return original(line)
        self.germos.hear = hear
        self.works(self.order_line)
        self.assertEqual(self.germos.seen.count("seed try"), 1)

    def test_the_try_is_sent_again_after_a_sealed_question_mark(self):
        self.germos.instead["seed try"] = [self.germos.say("hand: ?")]
        self.works(self.order_line)
        self.assertEqual(self.germos.seen.count("seed try"), 2)

    def test_the_chooser_went_back(self):
        self.germos.keeps = False
        self.fails(self.order_line, "not kept")
        self.assertNotIn("seed keep", self.germos.seen)

    def test_it_never_starts(self):
        self.germos.instead["seed try"] = [self.germos.say("seed: try a 00000002", "order: restart")]
        self.fails(self.order_line, "did not come back in 300")

    def test_health(self):
        for health, seconds in (("none", 60), ("no", 280)):
            self.setUp()
            original = self.germos.start_try

            def start_try():
                original()
                self.germos.facts["health"] = health
            self.germos.start_try = start_try
            answer = self.order(self.order_line)
            self.assertEqual(answer["ok"], health == "none")
            self.assertGreaterEqual(self.now - self.hands.ready_at, seconds)
            self.assertLess(self.now - self.hands.ready_at, seconds + 5)

    def test_busy_during_the_keep_waits_and_then_the_hands_are_stopped(self):
        self.germos.instead["seed begin"] = [None] + [self.germos.say("hand: busy")] * 3
        self.assertIn("The hands are stopped", self.works(self.order_line)["say"])
        self.fails("hand keys 41", "Ask the owner")

    def test_busy_all_the_time_is_not_kept(self):
        self.germos.instead["seed begin"] = [None] + [self.germos.say("hand: busy")] * 200
        self.fails(self.order_line, "The time was up")
        self.assertNotIn("seed keep", self.germos.seen)
        self.assertLess(self.now - self.hands.ready_at, 285)

    def test_hands_off_during_the_keep_is_not_kept(self):
        self.germos.instead["look"] = [self.germos.say("hand: off")]
        self.fails(self.order_line, "not kept")
        self.assertNotIn("seed keep", self.germos.seen)
        self.fails("hand keys 41", "Ask the owner")

    def test_a_record_that_cannot_be_read_is_not_kept(self):
        original = self.germos.start_try

        def start_try():
            original()
            self.germos.facts["seq"] = "-"
        self.germos.start_try = start_try
        self.fails(self.order_line, "not kept")
        self.assertNotIn("seed keep", self.germos.seen)

    def test_germos_gives_it_up_in_the_middle_of_the_keep(self):
        self.germos.instead["look"] = [self.germos.say("seed: not kept")]
        self.fails(self.order_line, "given the new version up")

    def test_a_lost_keep_answer_is_decided_by_the_facts(self):
        for settled in (True, False):
            self.setUp()
            self.germos.instead["seed keep"] = [[(0.01, "seed: kept a 0000")]]
            original = self.germos.hear

            def hear(line, original=original, germos=self.germos, settled=settled):
                if "seed keep" in line and settled:
                    germos.facts.update(state="settled", good="a")
                return original(line)
            self.germos.hear = hear
            self.assertEqual(self.order(self.order_line)["ok"], settled)
            self.assertEqual(self.germos.seen.count("seed keep"), 1)

    def test_another_seed_than_the_one_sent_is_not_kept(self):
        self.germos.new = "5"
        self.fails(self.order_line, "Seed 5 answers, and the file holds 6")
        self.assertNotIn("seed keep", self.germos.seen)

    def test_a_seed_without_one_name_is_not_kept(self):
        for data, words in ((b"no name", "no name"), (NAMED % b"6" + NAMED % b"7", "6 and 7")):
            self.setUp()
            sha = hashlib.sha256(data).hexdigest()
            self.put(sha, data)
            self.fails("hand seed " + sha, words)
            self.assertNotIn("seed keep", self.germos.seen)

    def test_the_largest_seed(self):
        for size, fits in ((lined.SEED_MAX, True), (lined.SEED_MAX + 1, False), (0, False)):
            self.setUp()
            data = (NAMED % b"6")[:size].ljust(size, b"x")
            sha = hashlib.sha256(data).hexdigest()
            self.put(sha, data)
            if fits:
                self.works("hand seed " + sha)
                self.assertEqual(self.germos.seen.count("seed put"), 2047)
            else:
                self.fails("hand seed " + sha, "not what its name says")
                self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
