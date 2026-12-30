"""Replay the eight original conversations with explicit, source-preserving edits."""
import json
from pathlib import Path
import unittest
from scripts.facts import Notebook

CASES = json.loads((Path(__file__).resolve().parents[1] / "benchmarks/dialogues.json").read_text(encoding="utf-8"))
# Insert separators into the original turn. No replacement text comes from the key.
CONTROLS = [
    [(["，"], ["+目标@想", "+难处", "+尝试"]),
     (["是", "三年前"], ["略", "~目标:三个月前", "略"])],
    [(["500元，", "超了，"], ["+目标@我要", "+条件费用", "+难处", "+尝试"]),
     (["改为", "800元"], ["略", "~条件费用:500元", "略"])],
    [(["总数，", "核对，"], ["+目标@我需要", "+条件上传", "+尝试", "+难处"]),
     ([], ["+条件邮寄@再补充一点，"])],
    [(["失败，", "慢，"], ["+背景建议", "+目标@想", "+背景怀疑", "+尝试"]),
     ([], ["+难处", "略"])],
    [(["邮件，"], ["+目标@想", "+尝试", "+难处"]),
     (["改成", "一次，"], ["略", "~目标:每周", "略"])],
    [([], ["略"]), ([], ["略"]),
     (["照片，"], ["+目标@我想", "+难处", "+尝试"])],
    [(["票，", "出发，"], ["+目标", "+条件日期", "+难处"]),
     (["改到", "周三"], ["略", "~条件日期:周二", "略"])],
    [(["交稿，", "提醒，"], ["+目标@我想", "+尝试", "+难处", "+条件期限"]),
     ([], ["+条件催稿@补一句，"])],
]


def legacy():
    for i, (messages, choices) in enumerate(zip(CASES, CONTROLS), 1):
        b = Notebook()
        for n, (cuts, controls) in enumerate(choices):
            raw = messages[n]
            marked = raw
            for cut in cuts:
                marked = marked.replace(cut, cut + "|", 1)
            b.receive(str(n), raw)
            b.review(str(n), controls, marked=marked, recheck=["难处"] if (i, n) == (2, 1) else [])
            if any(f.key == "难处" for f in b.facts):
                b.preview("display" + str(n))
        if messages[-1] != "确认当前四段和问句，请原样定稿。":
            raise ValueError("no confirmation event")
        yield b.confirm("accept", f"确认 v{b.version}")


class Legacy(unittest.TestCase):
    def test_original_eight(self):
        required = [
            ["三年前那张车票", "按日期找不到"], ["含税总价最多800元", "会议室", "改动后待核实"],
            ["异地", "不能上传", "不能邮寄"], ["网络只是猜测", "订单同步失败"],
            ["每月一次", "只交给组长"], ["去年那张照片", "按日期搜不到"],
            ["两张成人票", "周三上午"], ["周五最好", "晚一点也行", "不要公开催稿"],
        ]
        forbidden = ["三个月前", "500元", None, None, "每周", None, "周二", None]
        results = list(legacy())
        self.assertEqual(len(results), 8)
        for i, text in enumerate(results):
            for word in required[i]:
                self.assertIn(word, text.splitlines()[5])
            if forbidden[i]:
                self.assertNotIn(forbidden[i], text)

    def test_no_invented_span_or_ambiguous_target(self):
        b = Notebook()
        b.receive("a", "把甲的信交给甲。无人签收。")
        b.review("a", ["+目标", "+难处"])
        b.receive("b", "换成交给小李。")
        for command in ("~目标:甲", "~目标:乙"):
            with self.assertRaises(ValueError):
                b.review("b", ["略", command], marked="换成|交给小李。")
        with self.assertRaises(ValueError):
            b.review("b", ["略", "~目标:交给甲"], marked="换成|其他人。")
        b.review("b", ["略", "~目标:交给甲"], marked="换成|交给小李。")
        fact = b.facts[0]
        self.assertEqual(fact.value, "把甲的信交给小李")
        self.assertEqual(fact.prior.value, "把甲的信交给甲")
        self.assertEqual(fact.replaced, "交给甲")
