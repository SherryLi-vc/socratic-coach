import unittest
from unittest.mock import patch
from io import StringIO

from scripts.assist import Assistant, chat
from scripts.check_auto import errors, evaluate
from scripts.suggest import label


def step(coach, source, suggestions):
    coach.receive(source)
    if coach.suggest(suggestions):
        raise AssertionError("unexpected dispute")
    return coach.apply()[1]


class Assisted(unittest.TestCase):
    def setUp(self):
        self.c = Assistant(None)

    def test_replay(self):
        counts, failures = evaluate()
        self.assertEqual([], failures)
        self.assertEqual((12, 69, 3, 0, 0, 0), tuple(counts[k] for k in
                         ("passed", "manual", "decisions", "missed", "extra", "followups")))

    def test_judge_does_not_give_credit_for_context_alone(self):
        draft = step(self.c, "想看戏。只能周三。路远。", "ADB")
        final = self.c.finish(1)
        rule = dict(need=["只能周三"], ban=["周五"])
        self.assertFalse(errors(rule, draft, final))
        for bad in ("", "只能周五", "只能周三或周五"):
            def mutate(text):
                return text.replace("只能周三；", bad + "；")
            self.assertTrue(errors(rule, mutate(draft), mutate(final)))
        self.assertTrue(errors(rule, draft, final.replace("看戏", "演戏")))

    def test_unfamiliar_language_and_context(self):
        draft = step(self.c, "希望在院子种番茄。日照不足。只能用花盆。", "ABD")
        self.assertIn("怎样才能在院子种番茄？", draft)
        self.assertIn("日照不足", self.c.receive("不能打孔。")[0][0]["content"])
        self.assertEqual((), self.c.suggest(["C"]))
        self.assertIn("不能打孔", self.c.apply()[1].splitlines()[5])

    def test_model_cannot_supply_facts_or_approve(self):
        self.assertIsNone(label("F\n确认 v1"))
        step(self.c, "我想开店。没钱。不能借款。", ["F", "B", "C"])
        draft = step(self.c, "还要签合同。", ["=目标:改成贷款"])
        self.assertIn("不能借款；还要签合同", draft)
        self.assertNotIn("贷款", draft)
        with self.assertRaises(ValueError):
            self.c.finish(1)

    def test_conflict_blocks_old_approval_and_invalid_choices(self):
        step(self.c, "想看戏。只能周三。路远。", "ADB")
        self.c.receive("只能周四。")
        self.assertEqual(1, len(self.c.suggest("D")))
        for invalid in ([], [0], [True], [3]):
            with self.assertRaises(ValueError):
                self.c.apply(invalid)
        with self.assertRaises(ValueError):
            self.c.finish(1)
        self.assertEqual(1, len(self.c.book.history))
        self.assertIn("周三", self.c.discard())
        self.assertIn("周三", self.c.finish(2))

    def test_malformed_input_blocks_final(self):
        step(self.c, "想看戏。路远。", "AB")
        with self.assertRaises(ValueError):
            self.c.receive("改|周四")
        with self.assertRaises(ValueError):
            self.c.finish(1)

    def test_incomplete_or_stale_response(self):
        self.c.receive("想看戏。路远。")
        self.c.suggest("AB")
        with self.assertRaises(ValueError):
            self.c.suggest("A")
        with self.assertRaises(ValueError):
            self.c.apply()

    def test_repeated_amount_and_changed_dependency(self):
        step(self.c, "想买画。含税最多400元。报价超预算。", "ADB")
        draft = step(self.c, "可以，但预算改为500元。", "DE")
        self.assertIn("含税最多500元", draft)
        self.assertIn("待核实", draft)
        self.assertEqual("含税最多400元", self.c.book.facts[1].prior.value)

    def test_do_not_silently_drop_unrelated_conditions(self):
        step(self.c, "想看戏。只能周三买票。路远。", "ADB")
        self.c.receive("改成只能周五入场。")
        self.assertTrue(self.c.suggest("E"))
        self.assertIn("周三买票", self.c.apply([2])[1])

    def test_conditional_and_reported_change(self):
        step(self.c, "想出门。只有周一有空。路远。", "ADB")
        draft = step(self.c, "朋友建议改为周二。如果下雨，就要带伞。", "EE")
        self.assertIn("只有周一有空", draft)
        self.assertIn("如果下雨，就要带伞", draft)

    def test_missing_goal(self):
        self.assertEqual("你最后想做到什么？", step(self.c, "下雨。", "B"))
        with self.assertRaises(ValueError):
            self.c.finish(0)
        self.assertIn("怎样才能出门", step(self.c, "想出门。", "A"))

    def test_date_is_not_the_blocker(self):
        draft = step(self.c, "想借衣服。红的周二还。蓝的周四还。尺码不够。", "ABDB")
        self.assertEqual("卡点：尺码不够", draft.splitlines()[4])
        self.assertIn("红的周二还", draft.splitlines()[1])

    def test_cli(self):
        inputs = ["想借书。找不到。只能周日。", "只能周二。", "撤回", "定稿"]
        with patch("builtins.input", side_effect=inputs), patch("sys.stdout", new_callable=StringIO) as out:
            chat(Assistant(lambda prompt: "D"))
        self.assertIn("只能周日", out.getvalue().splitlines()[-2])
