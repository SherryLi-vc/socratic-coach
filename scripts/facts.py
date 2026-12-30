"""Local, explicit fact editing. Nothing here infers intent or calls a model."""
from dataclasses import dataclass, replace
import re
from typing import Optional, Tuple

if __package__:
    from .coach import Draft, Session, line
else:
    from coach import Draft, Session, line


@dataclass(frozen=True)
class Fact:
    key: str
    value: str
    turn: int
    sentence: int
    offset: int
    prior: Optional["Fact"] = None
    replaced: str = ""
    recheck: bool = False

    @property
    def display(self):
        return f"此前「{self.value}」，改动后待核实" if self.recheck else self.value


@dataclass(frozen=True)
class Revision:
    source: str
    parts: Tuple[str, ...]
    choices: Tuple[str, ...]
    recheck: Tuple[str, ...]
    facts: Tuple[Fact, ...]


def sentences(text):
    """Only Chinese periods and newlines separate entries. Keep decimals intact."""
    parts = tuple(s.strip() for s in re.split("[。\n]", text) if s.strip())
    if not parts:
        raise ValueError("请写下原话。")
    for s in parts:
        line(s)
    return parts


def split_marked(marked):
    parts = tuple(s.strip(" ，") for s in sentences(marked.replace("|", "。")))
    if not all(parts):
        raise ValueError("分段不能为空。")
    return parts


def edit(facts, parts, choices, turn):
    """One explicit choice per sentence. '+' adds, '=' replaces, '-' withdraws."""
    if len(parts) != len(choices):
        raise ValueError("每句话都要选一种处理方式。")
    active = {f.key: f for f in facts}
    touched = set()
    for number, (value, choice) in enumerate(zip(parts, choices), 1):
        if choice == "略":
            continue
        if not isinstance(choice, str):
            raise ValueError("每个选择必须是文字。")
        control, marker, prefix = choice.partition("@")
        offset = len(prefix)
        if marker:
            # A reviewed prefix must end at a clause boundary. Never slice by count.
            boundary = prefix.endswith(("，", ","))
            if control[1:] == "目标":
                boundary |= prefix in ("想", "我想", "我要", "我需要") or prefix.endswith(("，想", ",想"))
            if control.startswith("-") or not boundary or not value.startswith(prefix):
                raise ValueError("只能略去原句开头到逗号为止的文字，目标还可略去“想”“我想”“我要”“我需要”。")
            value = line(value[offset:])
        needle = ""
        if control.startswith("~"):
            control, _, needle = control.partition(":")
            line(needle)
        if not re.fullmatch(
                r"[+=~-](目标|难处|尝试|条件[\w-]+|背景[\w-]+)", control):
            raise ValueError("请指定操作和条目名，例如 +条件时间。")
        op, key = control[0], control[1:]
        if key in touched:
            raise ValueError("同一条目有两处修改，请先确定哪句有效。")
        touched.add(key)
        if op == "+" and key in active:
            raise ValueError(f"已有“{key}”，修改请用 = 或换个名称新增。")
        if op != "+" and key not in active:
            raise ValueError(f"没有“{key}”，请核对名称。")
        if op == "-":
            del active[key]
        elif op == "~":
            prior = active[key]
            first = prior.value.find(needle)
            if first < 0 or first != prior.value.rfind(needle):
                raise ValueError("被改的片段必须在原条目里恰好出现一次。")
            amended = prior.value.replace(needle, value, 1)
            active[key] = Fact(key, amended, turn, number, offset, prior, needle, prior.recheck)
        else:
            active[key] = Fact(key, value, turn, number, offset)
    return tuple(active.values())


def compose(facts):
    """Copy every active fact except attempt history into the handoff question."""
    by_key = {f.key: f.display for f in facts}
    if "目标" not in by_key or "难处" not in by_key:
        raise ValueError("还需要目标和难处，不能定稿。")
    context = [f.display for f in facts if f.key.startswith(("条件", "背景"))]
    goal, obstacle = by_key["目标"], by_key["难处"]
    question = "；".join(context + [obstacle]) + "。怎样才能" + goal + "？"
    return Draft("；".join(context) or "未说明", goal, by_key.get("尝试", "未说明"),
                 obstacle, question)


class Notebook:
    """One serialized session per person and task. No disk or network access."""

    def __init__(self):
        self._history = ()
        self._pending = None
        self._session = Session()
        self._events = {}

    @property
    def history(self):
        return self._history

    @property
    def facts(self):
        return self.history[-1].facts if self.history else ()

    @property
    def version(self):
        return self._session.version

    def _check(self, event, action):
        line(event)
        if event in self._events:
            if self._events[event] != action:
                raise ValueError("同一个事件编号不能表示两件事。")
            return False
        if self._session.phase == "final":
            raise ValueError("本轮已结束，请另开一轮。")
        return True

    def amend(self, event, source):
        """Explicitly begin a follow-up, preserving the completed session."""
        if self._session.phase != "final" or event in self._events:
            raise ValueError("只有已定稿的任务才能另开修订。")
        child = Notebook()
        child._history = self._history
        child._events = self._events.copy()
        child._session = Session(version=self.version)
        child.receive(event, source)
        return child

    def receive(self, event, source):
        """Invalidate the preview before attempting to interpret a new user turn."""
        sentences(source)
        if not self._check(event, ("receive", source)):
            return False
        if self._pending is not None:
            raise ValueError("先处理上一轮尚未核对的原话。")
        self._session = self._session.step(event, "invalidate")
        self._pending = (event, source)
        self._events[event] = ("receive", source)
        return True

    def review(self, event, choices, *, marked=None, recheck=()):
        """Host supplies user-reviewed controls, never model-generated approvals."""
        if self._pending is None or event != self._pending[0]:
            raise ValueError("请核对当前消息。")
        source = self._pending[1]
        if isinstance(choices, str):
            raise ValueError("请逐句提供选择。")
        choices = tuple(choices)
        parts = sentences(source)
        if marked is not None:
            if not isinstance(marked, str) or marked.replace("|", "") != source:
                raise ValueError("分段只能添加竖线，不能改动原话。")
            parts = split_marked(marked)
        result = edit(self.facts, parts, choices, len(self.history) + 1)
        if isinstance(recheck, str):
            raise ValueError("请列出待核实条目。")
        recheck = tuple(recheck)
        unchanged = {f.key for f in result if f in self.facts and f.key != "目标"}
        if set(recheck) - unchanged:
            raise ValueError("只能标记沿用的旧事实或限制，请检查条目名。")
        result = tuple(replace(f, recheck=True) if f.key in recheck else f for f in result)
        self._history += (Revision(source, parts, choices, recheck, result),)
        self._pending = None

    def preview(self, event):
        if self._pending is not None or self._session.phase != "collect":
            raise ValueError("请先完成本轮修改。")
        if not self._check(event, ("preview",)):
            raise ValueError("请使用新的展示编号。")
        candidate = self._session.step(event, "show", draft=compose(self.facts))
        text = candidate.render()
        self._events[event] = ("preview",)
        self._session = candidate
        return text

    def confirm(self, event, command):
        """Separate UI control. A correction or approximate yes is never approval."""
        if not self._check(event, ("confirm", command)):
            return None
        if self._pending is not None or command != f"确认 v{self.version}":
            raise ValueError("请核对当前版本。修改后需要重新确认。")
        self._session = self._session.step(event, "confirm", version=self.version)
        self._events[event] = ("confirm", command)
        return self._session.render()


def main():
    book = Notebook()
    print("每句话只写一件事，用句号隔开。例：想借书。图书馆周一闭馆。只有周一有空。")
    print("新增用 +目标、+难处、+尝试、+条件时间 或 +背景地点。修改用 =，撤销用 -。")
    print("例如“想借书”用 +目标@想。输入“只有周二有空”后用 =条件时间 替换原时间。")
    print("一句有几件事时可用 | 分开。只换目标里的“每周”可用 ~目标:每周。")
    print("不需要保留的句子输入 略。输入 退出 可停止。内容只留在当前进程。")
    turn = 0
    while True:
        source = input("原话或确认指令 > ").strip()
        if source == "退出":
            return
        if not source:
            continue
        turn += 1
        event = str(turn)
        if re.fullmatch(r"确认 v[0-9]+", source):
            try:
                print(book.confirm(event, source))
                return
            except ValueError as error:
                print(error)
                continue
        try:
            marked = source if "|" in source else None
            parts = split_marked(source) if marked else sentences(source)
            book.receive(event, source.replace("|", ""))
        except ValueError as error:
            print(error)
            continue
        while True:
            controls = []
            for part in parts:
                value = input(f"「{part}」怎么处理？ ").strip()
                if value == "退出":
                    return
                controls.append(value)
            recheck = []
            if book.facts:
                recheck = input("哪些旧条目要重新核实？用空格分开，无需核实请回车 > ").split()
                if recheck == ["退出"]:
                    return
            try:
                book.review(event, controls, marked=marked, recheck=recheck)
                break
            except ValueError as error:
                print(error)
        for fact in book.facts:
            print(f"{fact.key}（第{fact.turn}轮第{fact.sentence}句） {fact.display}")
        try:
            print(book.preview("preview-" + event))
            print(f"同意请单独输入 确认 v{book.version}，也可以直接说要改的地方。")
        except ValueError as error:
            print(error)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("已停止，没有定稿。")
