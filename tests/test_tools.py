"""Tests of tools/fact_extract.py and tools/fact_card.py on invented data."""
import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "code")]
import fact_card as card  # noqa: E402
import fact_extract as ext  # noqa: E402
from fact_history import Store  # noqa: E402

UTC = datetime.timezone.utc


def quiet(fn, *args, **kw):
    """Call fn, return (result, printed text)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        return fn(*args, **kw), out.getvalue()


class Base(unittest.TestCase):
    """A temporary fact log per test."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.store = Store(self.tmp / "log")


class Extract(Base):
    """The checks behind the prompt."""

    TALK = "Anna: Last week I moved to Porto. I used to live in Bergen. Now I live in Lisbon."
    DAY = datetime.date(2026, 3, 10)

    def verdict(self, **kw):
        """Verdict for one fact of the talk."""
        fact = dict({"subject": "Anna", "field": "residence", "value": "Porto", "valid_from": "2026-03-03",
                     "kind": "event", "confidence": "high", "quote": "Last week I moved to Porto"}, **kw)
        return ext.judge(fact, self.TALK, self.DAY, self.store)[0]

    def test_verdicts(self):
        for want, change in (
                ("ADD", {}),
                ("REFUSED", {"quote": "Last week I moved to Paris"}),
                ("REFUSED", {"quote": "I"}),
                ("REFUSED", {"field": "salary"}),
                ("REFUSED", {"valid_from": "last week"}),
                ("REFUSED", {"valid_from": "2026-02-31"}),
                ("REFUSED", {"value": None}),
                ("REVIEW", {"value": "Bergen", "quote": "I used to live in Bergen", "valid_from": None}),
                ("REVIEW", {"valid_to": "2026-03-03"}),
                ("REVIEW", {"valid_from": None, "valid_to": "2026-03-05"}),
                ("REVIEW", {"valid_from": "2027-01-01"}),
                ("REVIEW", {"confidence": "medium"}),
                ("REVIEW", {"kind": "plan"}),
                ("REVIEW", {"subject": "Ben"}),
                ("REVIEW", {"value": "Paris"}),
                ("ADD", {"subject": "Anna Silva"})):
            with self.subTest(change):
                self.assertEqual(self.verdict(**change), want)

    def test_repeat_and_change(self):
        self.store.assert_fact("Anna", "residence", "porto ", "2026-01-01", "test")
        self.assertEqual(self.verdict(), "NOOP")
        self.assertEqual(self.verdict(value="Lisbon", quote="Now I live in Lisbon"), "UPDATE")
        self.assertEqual(self.verdict(valid_to="2026-04-01"), "UPDATE")

    def test_said_end_is_stored_even_when_it_follows_from_the_next_fact(self):
        self.store.assert_fact("Anna", "residence", "Porto", "2026-03-01", "test")
        self.store.assert_fact("Anna", "residence", "Faro", "2026-04-01", "test")
        self.assertEqual(self.verdict(valid_to="2026-04-01"), "UPDATE")
        self.store.assert_fact("Anna", "residence", "Porto", "2026-03-03", "test", until="2026-04-01")
        self.assertEqual(self.verdict(valid_to="2026-04-01"), "NOOP")

    def test_no_longer(self):
        talk = "Anna: I no longer live in Porto."
        fact = {"subject": "Anna", "field": "residence", "value": "Porto", "kind": "state", "confidence": "high",
                "quote": "I no longer live in Porto"}
        self.assertEqual(ext.judge(fact, talk, self.DAY, self.store)[0], "REVIEW")

    def test_plan_equals_the_real_run(self):
        talk, answer = self.tmp / "t.txt", self.tmp / "a.json"
        talk.write_text(self.TALK, encoding="utf-8")
        fact = {"subject": "Anna", "field": "residence", "value": "Porto", "kind": "event", "confidence": "high",
                "quote": "Last week I moved to Porto"}
        answer.write_text(json.dumps([fact, fact]), encoding="utf-8")
        args = [str(talk), "--date", "2026-03-10", "--root", str(self.tmp / "log"), "--answer", str(answer)]
        plan, real = quiet(ext.main, args)[1], quiet(ext.main, args + ["--apply"])[1]
        self.assertEqual(plan.splitlines()[:2], real.splitlines()[:2])
        self.assertIn("NOOP", plan)

    def test_error_object_is_not_an_empty_answer(self):
        with self.assertRaises(ValueError):
            ext.parse('{"result": [], "error": "timeout"}')

    def test_example_files(self):
        args = [str(ROOT / "examples/talk.txt"), "--date", "2026-03-10", "--root", str(self.tmp / "log"),
                "--answer", str(ROOT / "examples/answer.json")]
        self.assertIn("nothing written", quiet(ext.main, args)[1])
        self.assertEqual(self.store.facts(), {})
        self.assertIn("written: 2", quiet(ext.main, args + ["--apply"])[1])
        self.assertIn("written: 0", quiet(ext.main, args + ["--apply"])[1])
        self.assertEqual({f["value"] for f in self.store.facts().values()}, {"Porto", "head baker"})

    def test_model_failure_writes_nothing(self):
        talk = self.tmp / "t.txt"
        talk.write_text(self.TALK, encoding="utf-8")
        old = os.environ.get("FACT_EXTRACT_ASK")
        os.environ["FACT_EXTRACT_ASK"] = '"%s" -c "print(\'sorry\')"' % sys.executable
        self.addCleanup(lambda: os.environ.pop("FACT_EXTRACT_ASK") if old is None else os.environ.update(FACT_EXTRACT_ASK=old))
        rc, _ = quiet(ext.main, [str(talk), "--date", "2026-03-10", "--root", str(self.tmp / "log"), "--apply"])
        self.assertEqual((rc, self.store.facts()), (1, {}))


class Card(Base):
    """Expiry kinds and protection of the note."""

    NOW = datetime.datetime(2026, 3, 10, 12, tzinfo=UTC)

    def run_card(self, *extra, now=None):
        """Run the tool for Anna.location."""
        return quiet(card.main, ["--root", str(self.tmp / "log"), "--subject", "Anna", "--attribute", "location",
                                 "--out", str(self.tmp / "n.md")] + list(extra), now=now or self.NOW)

    def fact(self, value, day, **kw):
        """Add a location fact."""
        return self.store.assert_fact("Anna", "location", value, day, "test", **kw)

    def test_kinds(self):
        self.fact("Porto", "2026-03-08")
        self.assertIn("valid_to: 2026-03-11\nvalid_to_kind: rolling", self.run_card()[1])
        self.assertIn("NOT confirmed since 2026-03-08", self.run_card(now=self.NOW + datetime.timedelta(days=20))[1])
        self.fact("Faro", "2026-03-09", until="2026-03-12")
        self.assertIn("valid_to: 2026-03-12\nvalid_to_kind: known", self.run_card()[1])

    def test_repeat_confirms_but_keeps_the_start(self):
        self.fact("Porto", "2026-01-01")
        self.assertIn("kind: stale", self.run_card()[1])
        self.fact("Porto", "2026-03-09")
        out = self.run_card()[1]
        self.assertIn("valid_from: 2026-01-01", out)
        self.assertIn("kind: rolling", out)

    def test_two_separate_stays_are_not_joined(self):
        self.fact("Porto", "2026-03-01", until="2026-03-03")
        self.fact("Porto", "2026-03-09")
        self.assertIn("valid_from: 2026-03-09", self.run_card()[1])

    def test_a_neighbour_tmp_file_survives(self):
        self.fact("Porto", "2026-03-08")
        draft = self.tmp / "n.md.tmp"
        draft.write_text("draft", encoding="utf-8")
        self.run_card("--apply")
        self.assertEqual(draft.read_text(encoding="utf-8"), "draft")

    def test_future_and_retracted_facts_are_not_now(self):
        self.fact("Faro", "2026-04-01")
        self.assertEqual(self.run_card("--apply")[0], 1)
        wrong, _ = self.fact("Paris", "2026-03-01")
        self.store.retract(wrong["id"], "typo")
        self.assertEqual(self.run_card("--apply")[0], 1)
        self.assertFalse((self.tmp / "n.md").exists())

    def test_note_written_by_hand_is_never_touched(self):
        self.fact("Porto", "2026-03-08")
        note = self.tmp / "n.md"
        note.write_text("mine\n", encoding="utf-8")
        self.assertEqual(self.run_card("--apply")[0], 1)
        self.assertEqual(note.read_text(encoding="utf-8"), "mine\n")
        note.unlink()
        self.assertEqual(self.run_card("--apply")[0], 0)
        self.assertIn("unchanged", self.run_card("--apply")[1])
        note.write_text(note.read_text(encoding="utf-8").replace("Porto", "Paris"), encoding="utf-8")
        self.assertEqual(self.run_card("--apply")[0], 1)

    def test_backup_of_the_previous_version(self):
        self.fact("Porto", "2026-03-08")
        self.run_card("--apply")
        self.fact("Faro", "2026-03-09")
        self.run_card("--apply")
        self.assertIn("Faro", (self.tmp / "n.md").read_text(encoding="utf-8"))
        self.assertIn("Porto", (self.tmp / "n.md.bak").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
