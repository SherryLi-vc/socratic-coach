import json
import shlex
import unittest

from scripts.chat import Dialog, subject
from scripts.check_cli import fixture, verify


def transcript(text, reply, kind, ticket=None):
    def command(data, out):
        shell = ("python3 -B '/a path/.agents/skills/socratic-coach/scripts/chat.py' <<'COACH_INPUT'\n" +
                 json.dumps(data, ensure_ascii=False) + "\nCOACH_INPUT")
        return dict(type="item.completed",
                    item=dict(type="command_execution", command="/bin/zsh -lc " + shlex.quote(shell),
                              aggregated_output=json.dumps(out), exit_code=0))
    rows = [dict(type="thread.started", thread_id="one")]
    if ticket:
        rows.append(command(dict(text=text, ticket=ticket), dict(kind=kind, reply=reply)))
    else:
        rows.append(command(dict(text=text), dict(kind="classify", ticket="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa:1")))
        rows.append(command(dict(labels="ABD", ticket="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa:1"),
                            dict(kind=kind, reply=reply, ticket="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa:2")))
    return rows + [dict(type="item.completed", item=dict(type="agent_message", text=reply)),
                   dict(type="turn.completed")]


class Cli(unittest.TestCase):
    def test_replay_live_labels(self):
        rules, cases, labels = map(fixture, ["checks", "messages", "labels"])
        self.assertEqual(set(labels), {k for k, rule in rules.items() if not rule.get("skip")})
        for key, codes in labels.items():
            with self.subTest(key=key):
                rule, d, before = rules[key], Dialog(), None
                for n, msg in enumerate(cases[key], 1):
                    d.step(dict(text=msg.removeprefix("$socratic-coach ")))
                    if d.result["kind"] == "classify":
                        d.step(dict(labels=codes.pop(0)))
                    kind = "choice" if rule.get("choice") == n else "draft"
                    if n == len(cases[key]):
                        kind = "final"
                    self.assertEqual(kind, d.result["kind"])
                    if kind == "choice":
                        continue
                    body = d.result["reply"].splitlines()[1:6]
                    self.assertEqual(body[1], "目标：" + rule["goal"])
                    self.assertEqual(body[3], "卡点：" + rule["block"])
                    if kind == "final":
                        self.assertEqual(before, body)
                        for term in rule["need"] + [rule["goal"], rule["block"]]:
                            self.assertIn(term, body[-1])
                        for term in rule.get("ban", []):
                            self.assertNotIn(term, d.result["reply"])
                        self.assertIn(rule.get("attempt", "未说明"), body[2])
                    before = body
                self.assertEqual([], codes)

    def test_introduction_is_not_the_goal(self):
        for key in "acef":
            topic = Dialog()
            topic.step(dict(text=fixture("messages")[key][0]))
            self.assertNotIn("帮我", topic.parts[0])
            topic.step(dict(labels="AB" + "D" * (len(topic.parts)-2)))
            self.assertEqual("目标：" + fixture("checks")[key]["goal"],
                             topic.result["reply"].splitlines()[2])

    def test_preserve_real_goals_and_constraints(self):
        for text in ["我想帮我爸把问题问清楚。时间不够。", "帮我理一理账单。我要核实金额。",
                     "请帮我梳理一下。只有周六能去。我要看展。", "我想把这件事理清楚。"]:
            self.assertEqual(text, subject(text))
        self.assertEqual("计划开花店。", subject("请帮我梳理一下：计划开花店。"))

    def setUp(self):
        self.messages = ["我想买花。车太小。只能周四。", "定稿"]
        self.rule = dict(goal="买花", block="车太小", need=["只能周四"])
        dialog = Dialog()
        dialog.step(dict(text=self.messages[0]))
        dialog.step(dict(labels="ABD"))
        self.rows = [transcript(self.messages[0], dialog.result["reply"], "draft")]
        dialog.step(dict(text="定稿"))
        self.rows.append(transcript("定稿", dialog.result["reply"], "final", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa:2"))

    def score(self):
        return verify(self.messages, self.rule, self.rows)

    def test_separate_display_and_raw(self):
        self.assertFalse(self.score()["issues"])
        item = self.rows[0][-2]["item"]
        item["text"] = item["text"].replace("\n", "  \n")
        self.assertEqual(self.score()["shown"], 2)
        self.assertEqual(self.score()["literal"], 1)
        self.messages[0] += " "
        self.assertIn("1 原话有变化", self.score()["issues"])

    def test_reject_missing_program_despite_fluent_reply(self):
        del self.rows[1][1]
        self.assertIn("2 未调用程序", self.score()["issues"])

    def test_detect_switched_session_and_rewrite(self):
        self.rows[-1][0]["thread_id"] = "other"
        self.rows[-1][-2]["item"]["text"] = self.rows[-1][-2]["item"]["text"].replace("只能", "最好")
        self.assertIn("2 会话不一致", self.score()["issues"])
        self.assertIn("2 定稿改写", self.score()["issues"])

    def test_program_and_model_can_both_be_wrong(self):
        self.rule["goal"] = "给亲人买花"
        self.assertIn("2 目标或难处偏移", self.score()["issues"])

    def test_reject_wrong_ticket_even_with_correct_reply(self):
        call = self.rows[-1][1]["item"]
        call["command"] = call["command"].replace(":2", ":8")
        self.assertIn("2 对话编号未延续", self.score()["issues"])

    def test_no_auto_accept_after_changing_day(self):
        d = Dialog()
        d.step(dict(text=fixture("messages")["a"][0]))
        d.step(dict(labels="ABDD"))
        d.step(dict(text="可以，但日期改到周五。不能住地下室。"))
        d.step(dict(labels="DED"))
        self.assertEqual("draft", d.result["kind"])
        self.assertIn("只能周五入住", d.result["reply"])
        self.assertNotIn("周三", d.result["reply"])

    def test_choice_includes_recovery(self):
        d = Dialog()
        d.step(dict(text=fixture("messages")["f"][0]))
        d.step(dict(labels="ABDD"))
        d.step(dict(text="改到周五。"))
        d.step(dict(labels="E"))
        self.assertEqual("choice", d.result["kind"])
        self.assertIn("撤回", d.result["reply"])
        self.assertIn("合唱周一练", d.result["reply"])
        self.assertIn("舞蹈周三练", d.result["reply"])

    def test_failed_call_and_false_positive(self):
        self.rows[0][1]["item"]["exit_code"] = 1
        self.assertIn("1 无法核实调用", self.score()["issues"])
        self.assertIn("1 不应触发", verify(self.messages, {"skip": True}, self.rows)["issues"])
