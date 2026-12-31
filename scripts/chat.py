"""Single-call Skill bridge. No model client, API key, server or project files."""
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import tempfile
from contextlib import closing

if __package__:
    from .assist import Assistant
else:
    from assist import Assistant

ACCEPT = re.compile(r"(?:定稿|确认|确认定稿|可以|就这样|没问题|同意|确认这版|确认这个版本)(?: *v([0-9]+))?[。！!]?")
FORMAT = 1

# Ignore only complete requests for coaching, never a clause naming a real task.
INTRO = re.compile(
    r"(?:(?:我有个想法(?:一直)?(?:讲|说)不清|我想把这件事理清楚)[，,])?"
    r"(?:(?:能否|能不能|能|请)?(?:帮我|陪我)(?:把问题问清楚|把问题说清楚|理一理|梳理一下|"
    r"(?:整理|梳理)成一个问题)(?:[，,](?:最后)?(?:整理|梳理)成一个问题)?)(?:吗|么)?[。！？?!\n，,：:]"
)


def subject(text):
    """The event retains the original. Only split at an explicit new goal."""
    opening = INTRO.match(text)
    if opening:
        rest = text[opening.end():].lstrip()
        if re.match(r"(?:我想|想要|希望|打算|计划|准备|我要|我需要|我的目标是).+", rest):
            return rest
    return text


def answer(text, issue):
    """Only accept evidence from the user's reply, never model-selected indexes."""
    word = text.strip().rstrip("。！!").strip()
    match = re.fullmatch(r"(?:选|改)?第?([1-9][0-9]*|[一二三四五六七八九])(?:个|项|条)?", word)
    if match:
        n = match[1]
        value = int(n) if n.isdigit() else "一二三四五六七八九".index(n) + 1
        return value if value <= len(issue.options) else None
    if len(word) < 2 or word in ("改成", "改到", "换成", "可以", "定稿", "确认"):
        return None
    matches = [i for i, opt in enumerate(issue.options, 1) if word in opt.title]
    return matches[0] if len(matches) == 1 else None


class Dialog:
    def __init__(self):
        self.coach = Assistant(None)
        self.issues = ()
        self.picks = []
        self.parts = ()
        self.result = {}

    def show(self, text, changes=()):
        if self.coach.shown:
            self.result = dict(kind="draft", version=self.coach.book.version,
                               reply=text, changes=changes)
        else:
            self.result = dict(kind="ask", reply=text)

    def advance(self):
        if len(self.picks) < len(self.issues):
            issue = self.issues[len(self.picks)]
            lines = [f"“{issue.source}”要怎么处理？", ""]
            lines.extend(f"{n}. {opt.title}" for n, opt in enumerate(issue.options, 1))
            lines.extend(["", "可以回编号或原词，也可以说“撤回”。"])
            self.result = dict(kind="choice", reply="\n".join(lines))
            return
        changes, draft = self.coach.apply(self.picks)
        self.issues, self.picks = (), []
        self.show(draft, changes)

    def step(self, event):
        if set(event) == {"labels"}:
            codes = event["labels"]
            if not self.parts or not isinstance(codes, str) or not re.fullmatch("[A-F]+", codes):
                raise ValueError("只按分句顺序提交 A 到 F 的字母。")
            self.issues = self.coach.suggest(list(codes))
            self.parts = ()
            self.advance()
            return
        if set(event) != {"text"} or not isinstance(event["text"], str) or not event["text"].strip():
            raise ValueError("请单独传入用户原话。")
        text = event["text"].strip()
        if text == "退出":
            self.result = dict(kind="exit", reply="已结束。")
        elif text == "撤回" and self.coach.pending:
            self.parts, self.issues, self.picks = (), (), []
            self.show(self.coach.discard())
        elif self.parts:
            raise ValueError("先完成上一条原话的分类。")
        elif self.issues:
            decision = answer(text, self.issues[len(self.picks)])
            if decision is not None:
                self.picks.append(decision)
            self.advance()
        elif ACCEPT.fullmatch(text):
            version = ACCEPT.fullmatch(text)[1]
            if not self.coach.shown or (version and int(version) != self.coach.book.version):
                raise ValueError("没有这个可确认的草稿。")
            final = self.coach.finish(self.coach.book.version)
            if final.splitlines()[1:6] != self.result["reply"].splitlines()[1:6]:
                raise ValueError("草稿已变化，不能定稿。")
            self.result = dict(kind="final", reply=final)
        else:
            try:
                self.coach.receive(subject(text) if not self.coach.serial else text)
            except ValueError:
                # Persist the invalidation, even if no new draft can be built.
                self.result = dict(kind="ask", reply="这条没能分清，请用句号分开再说一次。")
                return
            self.parts = self.coach.pending[1]
            self.result = dict(kind="classify", parts=list(self.parts))


def run(payload):
    if not isinstance(payload, dict):
        raise ValueError("需要一个 JSON 对象。")
    event = payload.copy()
    ticket = event.pop("ticket", None)
    root = Path(tempfile.gettempdir())
    if ticket is None:
        if set(event) != {"text"} or not isinstance(event["text"], str) or not event["text"].strip():
            raise ValueError("首次调用需要用户原话。")
        if ACCEPT.fullmatch(event["text"].strip()):
            raise ValueError("还没有可以确认的草稿。")
        key = secrets.token_hex(16)
        folder = root / ("socratic-" + key)
        folder.mkdir(mode=0o700)
        rev = 0
    else:
        if not isinstance(ticket, str) or not re.fullmatch("[0-9a-f]{32}:[1-9][0-9]*", ticket):
            raise ValueError("对话编号无效。")
        key, number = ticket.split(":")
        rev = int(number)
        folder = root / ("socratic-" + key)
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError("记录已清除或不可用。")
        if os.name == "posix" and (folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077):
            raise ValueError("记录目录权限不正确。")
    db = folder / "chat.db"
    if db.is_symlink() or (rev and not db.is_file()):
        raise ValueError("对话记录不可用。")
    with closing(sqlite3.connect(db.as_uri() + ("?mode=rw" if rev else "?mode=rwc"), uri=True)) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if not rev:
                conn.execute("CREATE TABLE turns(event TEXT, result TEXT, format INTEGER)")
            rows = conn.execute("SELECT event,result,format FROM turns ORDER BY rowid").fetchall()
            if len(rows) != rev:
                raise ValueError("请使用这次对话最新返回的编号。")
            dialog = Dialog()
            for raw, previous, fmt in rows:
                if fmt != FORMAT:
                    raise ValueError("记录版本不匹配。")
                dialog.step(json.loads(raw))
                if json.dumps(dialog.result, ensure_ascii=False) != previous:
                    raise ValueError("重放结果有变化，已停止。")
            dialog.step(event)
            result = dialog.result
            finished = result["kind"] in ("exit", "final")
            if finished:
                conn.execute("DELETE FROM turns")
            else:
                conn.execute("INSERT INTO turns VALUES (?,?,?)",
                             (json.dumps(event, ensure_ascii=False), json.dumps(result, ensure_ascii=False), FORMAT))
    if finished:
        db.unlink()
        folder.rmdir()
        return result
    return dict(result, ticket=f"{key}:{rev+1}")


if __name__ == "__main__":
    try:
        print(json.dumps(run(json.load(sys.stdin)), ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(json.dumps({"kind": "error", "reason": str(exc)}, ensure_ascii=False))
        sys.exit(1)
