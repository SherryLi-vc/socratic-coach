import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from scripts.check_changes import run
from scripts.facts import Notebook, main, sentences


class ChangeTests(unittest.TestCase):
    def setUp(self):
        self.book = Notebook()
        self.book.receive("a", "想包车。至少八人。没司机。不能走高速。")
        self.book.review("a", ["+目标@想", "+条件人数", "+难处", "+条件路线"])
        self.first = self.book.preview("p1")

    def test_only_replace_named_fact(self):
        b = self.book
        b.receive("b", "更正，至少九人。其他不变。")
        b.review("b", ["=条件人数@更正，", "略"])
        updated = b.preview("p2")
        self.assertIn("至少九人", updated)
        self.assertNotIn("八人", updated)
        self.assertIn("不能走高速", updated.splitlines()[5])
        self.assertEqual(b.history[0].facts[1].value, "至少八人")
        for i in (0, 2, 3):
            self.assertIs(b.history[0].facts[i], b.facts[i])
        current = b.facts[1]
        source = b.history[current.turn - 1].source
        self.assertEqual(sentences(source)[current.sentence - 1][current.offset:], current.value)
        with self.assertRaises(ValueError):
            b.confirm("old", "确认 v1")
        final = b.confirm("ok", "确认 v2")
        self.assertEqual(updated.splitlines()[1:6], final.splitlines()[1:6])
        self.assertIsNone(b.confirm("ok", "确认 v2"))
        with self.assertRaises(ValueError):
            b.receive("after", "额外补充")

    def test_all_or_nothing(self):
        b = self.book
        b.receive("b", "至少九人。只能白天走。")
        for invalid in (["=条件人数"], ["=条件人数", "=条件时段"],
                        ["=条件人数", "=条件人数"], ["+条件人数", "略"],
                        ["-条件不存在", "略"], ["=条件人数", "确认 v1"]):
            with self.assertRaises(ValueError):
                b.review("b", invalid)
            self.assertEqual(len(b.history), 1)
            self.assertEqual(b.facts[1].value, "至少八人")
            with self.assertRaises(ValueError):
                b.confirm("premature", "确认 v1")
        with self.assertRaises(ValueError):
            b.preview("too-soon")
        b.review("b", ["=条件人数", "+条件时段"])
        self.assertIn("只能白天走", b.preview("p2"))

    def test_cannot_cut_subject_or_negation_by_offset(self):
        b = self.book
        b.receive("b", "空位改为至少四个。不能外借。")
        for choices in (["+条件空位@4", "+条件借用"],
                        ["+条件空位@空位改为", "+条件借用"],
                        ["+条件空位", "+条件借用@不能"]):
            with self.assertRaises(ValueError):
                b.review("b", choices)

    def test_withdraw_and_restore(self):
        b = self.book
        b.receive("b", "取消路线限制。")
        b.review("b", ["-条件路线"])
        self.assertNotIn("高速", b.preview("p2"))
        b.receive("c", "不能走高速。")
        b.review("c", ["+条件路线"])
        third = b.preview("p3")
        self.assertEqual(third.splitlines()[1:6], self.first.splitlines()[1:6])
        with self.assertRaises(ValueError):
            b.confirm("old", "确认 v1")
        self.assertIn("v3", b.confirm("ok", "确认 v3"))

    def test_no_silent_replay_or_mixed_confirm(self):
        b = self.book
        for command in ["确认 v1，不过要改时间", "确认", "好", "确认 v12"]:
            with self.assertRaises(ValueError):
                b.confirm("c", command)
        self.assertFalse(b.receive("a", b.history[0].source))
        with self.assertRaises(ValueError):
            b.receive("a", "内容变了")
        b.receive("new", "改时间。")
        with self.assertRaises(ValueError):
            b.review("a", ["略"])
        with self.assertRaises(ValueError):
            b.receive("other", "下一轮。")

    def test_unfinished_and_decimal(self):
        b = Notebook()
        b.receive("a", "重量最多2.5公斤。想寄包裹。")
        b.review("a", ["+条件重量", "+目标@想"])
        with self.assertRaises(ValueError):
            b.preview("a1")
        b.receive("b", "没有包装。")
        b.review("b", ["+难处"])
        text = b.preview("b1")
        self.assertIn("2.5公斤", text)
        self.assertIn("已尝试：未说明", text)

    def test_terminal(self):
        commands = ["想做风筝。没有竹子。只能用纸。", "+目标@想", "+难处", "+条件材料",
                    "现在只能用布。", "=条件材料", "", "确认 v1", "确认 v2"]
        out = io.StringIO()
        with patch("builtins.input", side_effect=commands), redirect_stdout(out):
            main()
        self.assertEqual(out.getvalue().count("【梳理】"), 1)
        self.assertIn("【梳理】 v2", out.getvalue())
        self.assertNotIn("只能用纸", out.getvalue().split("【梳理】")[-1])


class HandoffTests(unittest.TestCase):
    def test_independent_requirements(self):
        # Predicates about the visible result, independent of keys, offsets and order.
        checks = [
            (["只有周一", "轮椅", "预约已满", "观鸟"], ["周日", "周六"]),
            (["合唱团", "至少20人", "晚上不能扰民", "场地太小"], ["18人", "22人"]),
            (["相册", "只能给舅舅看", "不准下载原图", "转发"], ["外婆"]),
            (["唱片", "搬到新家", "两箱", "防潮", "碎裂"], ["陆运"]),
            (["邻居猜是缺光", "还没证实", "黄叶", "不能拔出", "加重"], ["缺水"]),
            (["每节课", "讲义", "每篇不超过两页", "不能删练习题", "例子太多"], ["音频", "回声", "分钟"]),
            (["读书会", "仅下雨时允许", "也可以留在露台", "空位", "至少四个", "座位有限"], ["三个"]),
            (["爷爷", "菜单", "最好", "反光", "不能改变菜品顺序"], ["必须放大"]),
            (["剧本", "只读第二幕", "背景音太吵", "不能盖过对白"], ["第四幕"]),
            (["市集", "每天最多90元", "空位难找", "遮雨"], ["入口", "低于"]),
            (["两只猫", "早晚都要分开", "大猫", "不能关笼子"], ["小猫", "只在早上"]),
            (["口述史", "真名", "必须匿名", "不能公开原声", "家人也不能拿到原声"], ["希望匿名"]),
        ]
        results = run()
        self.assertEqual(len(results), len(checks))
        for i, ((previews, final), (required, obsolete)) in enumerate(zip(results, checks), 1):
            with self.subTest(dialogue=i):
                self.assertEqual(len(previews), 3)
                self.assertEqual(previews[-1].splitlines()[1:6], final.splitlines()[1:6])
                self.assertIn("【梳理】 v3", final)
                question = final.splitlines()[5]
                for phrase in required:
                    self.assertIn(phrase, question)
                for phrase in obsolete:
                    self.assertNotIn(phrase, final)
        self.assertIn("姐姐试的，我没试过", results[7][1].splitlines()[3])


class ConfirmedEdits(unittest.TestCase):
    def test_new_round_keeps_confirmed_constraints(self):
        b = Notebook()
        b.receive("1", "上舞蹈课。只在夜间。教室太远。不能开车。")
        b.review("1", ["+目标", "+条件时间", "+难处", "+条件出行"])
        b.preview("2")
        original = b.confirm("3", "确认 v1")
        followup = b.amend("4", "只能白天。")
        followup.review("4", ["=条件时间"])
        with self.assertRaises(ValueError):
            followup.confirm("5", "确认 v1")
        followup.preview("6")
        new = followup.confirm("7", "确认 v2")
        self.assertIn("夜间", original)
        self.assertNotIn("夜间", new)
        self.assertIn("不能开车", new.splitlines()[5])
        self.assertEqual(b.version, 1)
        self.assertEqual(b.facts[1].value, "只在夜间")

    def test_long_sequence(self):
        import random
        rng = random.Random(725)
        for _ in range(20):
            b = Notebook()
            b.receive("start", "选课。名额有限。")
            b.review("start", ["+目标", "+难处"])
            reference = {}
            for turn in range(50):
                key = f"条件{rng.randrange(6)}"
                value = f"保留第{turn}项"
                if key not in reference:
                    op = "+"
                    reference[key] = value
                elif rng.choice([True, False]):
                    op = "-"
                    del reference[key]
                else:
                    op = "="
                    reference[key] = value
                b.receive(str(turn), value)
                b.review(str(turn), [op + key])
                text = b.preview("p" + str(turn))
                question = text.splitlines()[5]
                self.assertEqual({f.key: f.value for f in b.facts[2:]}, reference)
                self.assertEqual(question.count("保留第"), len(reference))
                for phrase in reference.values():
                    self.assertIn(phrase, question)

    def test_open_dependency_is_sticky_until_new_evidence(self):
        b = Notebook()
        b.receive("a", "租车。报价超了。最多五百。")
        b.review("a", ["+目标", "+难处", "+条件价格"])
        b.receive("b", "最多一千。")
        with self.assertRaises(ValueError):
            b.review("b", ["=条件价格"], recheck=["条件金额"])
        b.review("b", ["=条件价格"], recheck=["难处"])
        self.assertIn("改动后待核实", b.preview("p"))
        b.receive("c", "不能坐两人车。")
        b.review("c", ["+条件座位"])
        self.assertIn("待核实", b.preview("p2"))
        b.receive("d", "报价还是太高。")
        b.review("d", ["=难处"])
        self.assertNotIn("待核实", b.preview("p3"))
