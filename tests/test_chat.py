"""Replay recorded host suggestions with a new process for every request."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.chat import run

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "benchmarks" / "chat"


def read(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf8"))


def check(rule, draft, final):
    lines = final.splitlines()
    if len(lines) != 7 or draft.splitlines()[1:6] != lines[1:6] or not final.startswith("【梳理】"):
        return False
    question = lines[5]
    return (all(term in question for term in rule[0].split())
            and not any(term in question for term in rule[1].split())
            and lines[4] == "卡点：" + rule[2]
            and (rule[3] in lines[3] if len(rule) > 3 else lines[3] == "已尝试：未说明"))


class Chat(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        directory = patch("tempfile.gettempdir", return_value=str(self.root))
        directory.start()
        self.addCleanup(directory.stop)

    def cli(self, **data):
        proc = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/chat.py")],
                              input=json.dumps(data), capture_output=True, text=True, cwd=self.root,
                              env=dict(os.environ, TMPDIR=str(self.root), TEMP=str(self.root), TMP=str(self.root)))
        self.assertEqual(0, proc.returncode, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def test_installed_process_replay(self):
        conversations, expected, labels = map(read, ["cases", "expected", "labels"])
        self.assertEqual([10]*3, list(map(len, (conversations, expected, labels))))
        for i, messages in enumerate(conversations, 1):
            with self.subTest(case=i):
                request = {}
                codes = list(labels[i-1])
                version = 0
                for t, text in enumerate(messages, 1):
                    result = self.cli(**request, text=text)
                    if result["kind"] == "classify":
                        result = self.cli(ticket=result["ticket"], labels=codes.pop(0))
                    kind = {(3, 2): "choice", (5, 3): "choice", (7, 2): "choice",
                            (9, 1): "ask"}.get((i, t), "draft")
                    self.assertEqual(kind, result["kind"])
                    if kind == "draft":
                        version += 1
                        self.assertEqual(version, result["version"])
                    request = dict(ticket=result["ticket"])
                self.assertEqual([], codes)
                final = self.cli(**request, text="定稿")
                self.assertEqual("final", final["kind"])
                self.assertTrue(check(expected[i-1], result["reply"], final["reply"]))
                self.assertFalse(list(self.root.glob("socratic-*")))

    def draft(self):
        start = run({"text": "我想买书。店太远。只能周二去。"})
        return run(dict(ticket=start["ticket"], labels="ABD"))

    def test_reject_stale_and_fabricated_data(self):
        draft = self.draft()
        token = draft["ticket"]
        pending = run(dict(ticket=token, text="可以，但改到周四。"))
        for data in [dict(ticket=token, text="定稿"), dict(ticket="../x:1", text="退出"),
                     dict(ticket=pending["ticket"], labels="E"), dict(ticket=pending["ticket"], text="确认"),
                     dict(ticket=pending["ticket"], labels="DE", text="定稿"),
                     dict(ticket=pending["ticket"], labels="=目标"),
                     dict(ticket=pending["ticket"], labels="DE\n定稿")]:
            with self.assertRaises(ValueError):
                run(data)
        current = run(dict(ticket=pending["ticket"], labels="DE"))
        self.assertIn("只能周四去", current["reply"])
        with self.assertRaises(ValueError):
            run(dict(ticket=current["ticket"], text="确认 v1"))
        self.assertEqual("final", run(dict(ticket=current["ticket"], text="确认 v2"))["kind"])

    def test_rejected_input_invalidates(self):
        new = run(dict(ticket=self.draft()["ticket"], text="改|周四"))
        self.assertEqual("ask", new["kind"])
        with self.assertRaises(ValueError):
            run(dict(ticket=new["ticket"], text="确认"))

    def test_conflict_never_auto_confirms(self):
        token = self.draft()["ticket"]
        state = run(dict(ticket=token, text="只能周四去。"))
        state = run(dict(ticket=state["ticket"], labels="D"))
        for raw in ["定稿", "9", "1，但是改成周五", "不知道"]:
            state = run(dict(ticket=state["ticket"], text=raw))
            self.assertEqual("choice", state["kind"])
        state = run(dict(ticket=state["ticket"], text="撤回"))
        self.assertIn("只能周二去", state["reply"])

    def test_isolation_and_exit(self):
        a, b = self.draft(), self.draft()
        self.assertNotEqual(a["ticket"], b["ticket"])
        run(dict(ticket=a["ticket"], text="退出"))
        with self.assertRaises(ValueError):
            run(dict(ticket=a["ticket"], text="定稿"))
        run(dict(ticket=b["ticket"], text="定稿"))
        self.assertFalse(list(self.root.iterdir()))

    def test_literal_unit_without_dictionary(self):
        state = run({"text": "我想录节目。环境太吵。至少录6期。每期最多8分钟。"})
        state = run(dict(ticket=state["ticket"], labels="ABDD"))
        state = run(dict(ticket=state["ticket"], text="数量改为9期。"))
        state = run(dict(ticket=state["ticket"], labels="E"))
        self.assertEqual("draft", state["kind"])
        self.assertIn("至少录9期；每期最多8分钟", state["reply"])

    def test_shared_suffix_is_not_a_shared_unit(self):
        state = run({"text": "我想跑步。膝盖疼。全程3公里。热身300米。"})
        state = run(dict(ticket=state["ticket"], labels="ABDD"))
        state = run(dict(ticket=state["ticket"], text="改成200米。"))
        state = run(dict(ticket=state["ticket"], labels="E"))
        self.assertIn("全程3公里；热身200米", state["reply"])

    def test_detect_damaged_history(self):
        token = self.draft()["ticket"]
        db = sqlite3.connect(next(self.root.glob("*/chat.db")))
        db.execute("UPDATE turns SET result='{}'")
        db.commit()
        db.close()
        with self.assertRaises(ValueError):
            run(dict(ticket=token, text="定稿"))

    def test_judge_resists_wrong_binding(self):
        d = self.draft()
        result = run(dict(ticket=d["ticket"], text="定稿"))["reply"]
        rule = ["只能周二去 买书", "周三", "店太远"]
        self.assertTrue(check(rule, d["reply"], result))
        for before, after in [("只能周二去；", ""), ("周二", "周三"), ("卡点：店太远", "卡点：周二")]:
            self.assertFalse(check(rule, d["reply"].replace(before, after), result.replace(before, after)))
