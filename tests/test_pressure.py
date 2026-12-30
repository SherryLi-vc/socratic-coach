"""Independent structural probes. These do not establish semantic fidelity."""
import json
import re
import unittest
from pathlib import Path
from scripts.coach import lint_zh

ROOT = Path(__file__).resolve().parents[1]


def example(n):
    text = next((ROOT / "docs/examples").glob(f"0{n}-*.md")).read_text(encoding="utf-8")
    return re.findall(r"```text\n(.*?)```", text, re.S)


def probes():
    ask, draft = example(1)
    final = example(3)[0]
    good = [
        (ask, "ask"), (draft, "draft"), (final, "final"),
        (draft.replace("目标：", "目标： "), "draft"),
        (ask.replace("【观察】", "【观察】用户原话是「手段 Y」。"), "ask"),
        (draft.replace("试过系统备忘录", "曾使用系统备忘录"), "draft"),
        (ask.replace("【进度】", "【进度】  "), "ask"),
    ]
    bad = [
        (draft.replace("目标：", "目标：\n"), "draft"),
        (ask.replace("【引导】", ""), "ask"),
        (ask.replace("1. ", "3. "), "ask"),
        (ask.replace("【引导】", "【引导】\n1. 为什么？"), "ask"),
        (final.replace("【梳理】", "【梳理】假标题"), "final"),
        (final + "【进度】还要两轮\n", "final"),
        (draft.replace("背景：", "【Goal】\n背景："), "draft"),
    ]
    return good, bad


class Pressure(unittest.TestCase):
    def test_public_controls(self):
        good, bad = probes()
        for reply, kind in good:
            with self.subTest(reply=reply):
                self.assertEqual(lint_zh(reply, kind), [])
        for reply, kind in bad:
            with self.subTest(reply=reply):
                self.assertTrue(lint_zh(reply, kind))

    def test_conversations(self):
        cases = json.loads((ROOT / "benchmarks/dialogues.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cases), 8)
        self.assertEqual(sum(map(len, cases)), 25)

    def test_repeated_fields_and_bad_exit(self):
        final = example(3)[0]
        for bad in (final + "目标：新增目标", final + "还想继续吗？",
                    final.replace("【梳理】 v1", "【梳理】 v0")):
            self.assertTrue(lint_zh(bad, "final"))


class Replay(unittest.TestCase):
    def test_reject_empty_fields_and_stale_version(self):
        from scripts.coach import Draft
        draft = example(1)[1]
        self.assertEqual(Draft.from_preview(draft, 1).goal, "需要时能找回三个月前记下的灵感。")
        for text, version in ((draft, 2), (draft, True), (draft + "【本轮结束】", 1),
                              (re.sub("目标：.*", "目标：…", draft), 1),
                              (re.sub("卡点：.*", "卡点：...？", draft), 1)):
            with self.assertRaises(ValueError):
                Draft.from_preview(text, version)

    def test_incomplete_run_is_not_a_pass(self):
        from scripts.replay import measure, DIALOGUES
        cases = json.loads(DIALOGUES.read_text(encoding="utf-8"))
        rows = [(i, msg, "【本轮结束】") for i, case in enumerate(cases, 1) for msg in case]
        with self.assertRaises(ValueError):
            measure(rows[:-1])
        result = measure(rows)
        self.assertEqual(result["counts"]["early_close"], 8)
        self.assertEqual(result["counts"]["same_body"], 0)

    def test_eight_confirmed_bodies_survive(self):
        from scripts.coach import Draft, Session
        from scripts.replay import DIALOGUES, measure
        cases = json.loads(DIALOGUES.read_text(encoding="utf-8"))
        rows = []
        for i, case in enumerate(cases, 1):
            state = Session()
            for j, msg in enumerate(case):
                if j == len(case) - 1:
                    state = state.step(str(j), "confirm", version=state.version)
                elif i == 6 and j < 2:
                    rows.append((i, msg, "请问目的是什么？"))
                    continue
                else:
                    # Synthetic reviewed fields test transport only.
                    state = state.step(str(j), "show", draft=Draft(case[0], msg, "未说明", "待核", "怎样处理？"))
                rows.append((i, msg, state.render()))
        counts = measure(rows)["counts"]
        self.assertEqual(counts["same_body"], 8)
        self.assertEqual(counts["reviewable_version"], 8)
        self.assertEqual(counts["early_close"], 0)


class PhraseChecks(unittest.TestCase):
    def test_change_and_synonyms(self):
        from scripts.coach import QuestionChecks
        c = QuestionChecks((("800元", "八百元"), ("含税", "税费算在内")), ("500元", "五百元"))
        self.assertEqual(c.review("税费算在内，八百元能订会议室吗？"),
                         {"missing": [], "superseded": []})
        self.assertEqual(c.review("含税最多500元怎么订？"),
                         {"missing": [0], "superseded": [0]})

    def test_flags_are_not_proof(self):
        from scripts.coach import QuestionChecks
        c = QuestionChecks((("只给组长", "仅发给组长"),))
        self.assertEqual(c.review("只交到组长手里，怎样避免误发？")["missing"], [0])
        self.assertEqual(c.review("不必只给组长，可以群发吗？")["missing"], [])
        with self.assertRaises(ValueError):
            QuestionChecks(("组长",))

    def test_missed_meaning_changes_have_review_controls(self):
        from scripts.coach import QuestionChecks
        # Explicit human-supplied constraints for the five observed false accepts.
        examples = [
            (("客户拒绝", "客户不同意"), "不愿推迟的是团队，客户尚未发声", "客户不同意延期，团队未表态"),
            (("保留字幕", "不丢失字幕"), "压缩视频", "缩小视频文件且不丢失字幕"),
            (("之后", "随后"), "开窗使噪音变小", "先打开窗户，随后声音变轻"),
            (("延后可以接受", "晚点也行"), "星期五是不可延后的死线", "周五最好，晚点也行"),
            (("可能", "猜测"), "网络慢导致同步失败", "同步失败可能与网速慢有关"),
        ]
        for alternatives, changed, same in examples:
            checks = QuestionChecks((alternatives,))
            self.assertEqual(checks.review(changed)["missing"], [0], changed)
            self.assertFalse(checks.review(same)["missing"])

    def test_faithful_copy_still_needs_review(self):
        from scripts.coach import Session, QuestionChecks, review_candidate
        current = Session()
        preview = example(1)[1]
        draft, warnings = review_candidate(current, preview, QuestionChecks((("三年前",),)))
        self.assertEqual(warnings["missing"], [0])
        self.assertEqual(current.phase, "collect")
