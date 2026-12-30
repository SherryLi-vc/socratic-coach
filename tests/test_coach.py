import re
import unittest
from dataclasses import replace
from pathlib import Path
from scripts.coach import Draft, Session, check_quote, counterexample, lint_zh

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "docs/examples"


def replies(text):
    return re.findall(r"```text\n(.*?)```", text, re.S)


def example(number):
    return replies(next(EXAMPLES.glob(f"0{number}-*.md")).read_text(encoding="utf-8"))


class Workflow(unittest.TestCase):
    def setUp(self):
        fields = example(1)[1].strip().splitlines()[1:-1]
        self.draft = Draft(*(field.split("：", 1)[1] for field in fields))
        self.session = Session().step("1", "show", draft=self.draft)

    def test_exact_delivery(self):
        self.assertEqual(self.session.render(), example(1)[1].strip())
        done = self.session.step("2", "confirm", version=1)
        self.assertEqual(done.render(), example(3)[0].strip())
        self.assertEqual(done.shown, self.draft)
        self.assertIs(done.step("2", "confirm", version=1), done)
        with self.assertRaises(ValueError):
            done.step("3", "show", draft=self.draft)

    def test_no_bypass(self):
        for state, version in [(Session(), 0), (self.session, True), (self.session, None),
                               (self.session.step("2", "invalidate"), 1)]:
            with self.assertRaises(ValueError):
                state.step("3", "confirm", version=version)
        with self.assertRaises(ValueError):
            self.session.step("2", "confirm", version=1, draft=self.draft)

    def test_revision(self):
        changed = replace(self.draft, goal="三年前", question="怎样找回三年前的灵感？")
        v2 = self.session.step("2", "show", draft=changed)
        with self.assertRaises(ValueError):
            v2.step("3", "confirm", version=1)
        self.assertEqual(v2.step("4", "confirm", version=2).shown, changed)

    def test_exit(self):
        waiting = self.session.step("2", "request_exit")
        with self.assertRaises(ValueError):
            waiting.step("3", "confirm", version=1)
        self.assertEqual(waiting.step("3", "resume").shown, self.draft)
        closed = waiting.step("3", "leave")
        self.assertIsNone(closed.shown)
        with self.assertRaises(ValueError):
            closed.render()

    def test_english(self):
        d = Draft("Notes", "Find them", "Unspecified", "Missing", "How to find them?", "en")
        s = Session().step("a", "show", draft=d)
        self.assertIn("Progress:", s.render())
        self.assertIn("Round complete", s.step("b", "confirm", version=1).render())

    def test_malformed(self):
        for bad in ("", " ", "bad\nmore", "end\n", None):
            with self.assertRaises(ValueError):
                replace(self.draft, goal=bad)

    def test_provenance(self):
        turns = [("coach", "三个月前"), ("user", "找三个月前")]
        self.assertTrue(check_quote(turns, 1, 1, "三个月前"))
        for args in [(0, 0, "三个月前"), (1, 1, "三个月内"), (-1, 1, "三个月前"), (1, -3, "个月前")]:
            self.assertFalse(check_quote(turns, *args))

    def test_boundaries(self):
        self.assertEqual(counterexample(("<=", 500), ("<", 500)), 500)
        self.assertIsNone(counterexample(("<=", 500), ("<", 501)))
        self.assertEqual(counterexample((">", 90), (">=", 90)), 90)
        with self.assertRaises(ValueError):
            counterexample(("<", 500.2), ("<", 500))


class Repository(unittest.TestCase):
    def test_examples(self):
        ask, draft = example(1)
        for text, kind in ((ask, "ask"), (draft, "draft"), (example(2)[0], "ask"), (example(3)[0], "final")):
            self.assertEqual(lint_zh(text, kind), [])

    def test_known_regressions(self):
        ask, draft = example(1)
        for text, kind in ((ask, "ask"), (draft, "draft"), (example(2)[0], "ask")):
            self.assertIn("progress", lint_zh(text.strip().rsplit("\n", 1)[0], kind))
        self.assertIn("labels", lint_zh(ask.replace("手段", "手段 Y"), "ask"))
        self.assertNotIn("labels", lint_zh(ask.replace("软件", "Goal.txt"), "ask"))
        self.assertIn("questions", lint_zh(ask.replace("【进度】", "2. 二？\n3. 三？\n【进度】"), "ask"))
        self.assertIn("目标", lint_zh(draft.replace("目标：", "意图："), "draft"))

    def test_links_and_rules(self):
        for path in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "benchmarks").glob("*.md")]:
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                if "://" not in link:
                    self.assertTrue((path.parent / link.split("#")[0]).exists(), (path, link))
        rules = (ROOT / "docs/checklist.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^\| (U\d+) ", rules, re.M), [f"U{i}" for i in range(1, 13)])
