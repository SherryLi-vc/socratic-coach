import tempfile
import unittest
from collections import Counter
from pathlib import Path
from scripts import benchmark as b


class Calibration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "review"
        b.prepare(self.path, 42)
        self.key = b.load(self.path / "key.json")
        self.sheet = b.load(self.path / "answers.json")

    def answers(self, label=None):
        return {q: {"label": label or self.key[q]["expected"], "reason": "fixture"}
                for q in self.sheet}

    def test_deck(self):
        self.assertEqual(len(self.key), 198)
        self.assertEqual(len(self.sheet), 144)
        self.assertEqual(Counter(k["expected"] for k in self.key.values()),
                         {"pass": 68, "fail": 68, "unknown": 8, None: 54})
        prompts = b.load(self.path / "questions.json")
        self.assertEqual(set(self.key), {p["id"] for p in prompts})
        for p in prompts:
            self.assertEqual(set(p) - {"fixture", "candidate"}, {"source", "id"})
        with self.assertRaises(FileExistsError):
            b.prepare(self.path, 42)

    def test_coverage(self):
        ids = {r["id"] for r in b.rows("behavior")}
        self.assertEqual(ids, {f"U{i}{j}" for i in range(1, 13) for j in "abcd"} |
                         {f"B{i}" for i in range(1, 7)})
        for kind, count in (("meaning", 30), ("evidence", 8)):
            self.assertEqual(len({r["id"] for r in b.rows(kind)}), count)
        for r in b.rows("meaning"):
            self.assertEqual(len({r[col] for col in ("near_ok", "far_ok", "near_bad", "far_bad")}), 4)

    def test_key_roundtrip(self):
        report = b.score(self.key, self.answers())
        self.assertEqual(report["all_labels_correct_by_group"], {"meaning": "30/30", "evidence": "8/8"})
        self.assertEqual(report["review_ids"], [])

    def test_constant_judges(self):
        yes, no, unsure = [b.score(self.key, self.answers(label)) for label in b.LABELS]
        self.assertEqual(yes["false_accept"], "68/68")
        self.assertEqual(no["false_reject"], "68/68")
        self.assertEqual(yes["unsupported_decision"], "8/8")
        self.assertEqual(unsure["determinate_correct"], "0/136")
        self.assertEqual(b.score(self.key, self.sheet)["missing"], 144)

    def test_flipped_answer(self):
        answers = self.answers()
        q = next(q for q in answers if self.key[q]["kind"] == "meaning" and answers[q]["label"] == "fail")
        answers[q]["label"] = "pass"
        report = b.score(self.key, answers)
        self.assertEqual(report["false_accept"], "1/68")
        self.assertEqual(report["all_labels_correct_by_group"]["meaning"], "29/30")
        self.assertEqual(report["review_ids"], [q])

    def test_invalid_submission(self):
        q = next(iter(self.sheet))
        for bad in ({"oops": {}}, {q: {"label": "pass"}}, {q: {"label": "yes"}}):
            with self.assertRaises(ValueError):
                b.score(self.key, bad)
        with self.assertRaises(ValueError):
            b.unique([("a", 1), ("a", 2)])
